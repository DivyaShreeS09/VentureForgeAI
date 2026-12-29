"""The imported map extract: import, coverage, and preference over the public services."""

import httpx
import pytest
from app.geo import categories, ingest, local, overture
from app.geo.client import (
    LOCAL_SOURCE,
    GeoError,
    PlaceQuery,
    geocode,
    places_around,
)
from app.models.geo import GeoDataset, GeoName, GeoPlace
from sqlalchemy import func, select

# A square around Chennai, in Geofabrik's .poly format.
POLY = """none
1
   8.000000E+01   1.280000E+01
   8.050000E+01   1.280000E+01
   8.050000E+01   1.330000E+01
   8.000000E+01   1.330000E+01
END
END
"""

# Two places of one name, a cafe, a closed way (a school), a multipolygon park and noise.
OSM = """<?xml version="1.0" encoding="UTF-8"?>
<osm version="0.6" generator="test">
 <node id="1" lat="13.0067" lon="80.2570"><tag k="place" v="suburb"/><tag k="name" v="Adyar"/></node>
 <node id="2" lat="13.0827" lon="80.2707"><tag k="place" v="city"/><tag k="name" v="Chennai"/></node>
 <node id="3" lat="13.0418" lon="80.2341"><tag k="place" v="suburb"/><tag k="name" v="T. Nagar"/></node>
 <node id="4" lat="13.0070" lon="80.2575"><tag k="amenity" v="cafe"/><tag k="name" v="Test Cafe"/>
   <tag k="phone" v="000"/><tag k="addr:postcode" v="600020"/></node>
 <node id="5" lat="13.0075" lon="80.2580"><tag k="amenity" v="bench"/></node>
 <node id="6" lat="13.0080" lon="80.2560"/><node id="7" lat="13.0090" lon="80.2560"/>
 <node id="8" lat="13.0090" lon="80.2570"/><node id="9" lat="13.0080" lon="80.2570"/>
 <way id="20"><nd ref="6"/><nd ref="7"/><nd ref="8"/><nd ref="9"/><nd ref="6"/>
   <tag k="amenity" v="school"/><tag k="name" v="Test School"/></way>
 <way id="21"><nd ref="6"/><nd ref="7"/><nd ref="8"/><nd ref="9"/><nd ref="6"/></way>
 <relation id="30"><member type="way" ref="21" role="outer"/>
   <tag k="type" v="multipolygon"/><tag k="leisure" v="park"/></relation>
</osm>
"""


@pytest.fixture
def imported(db_session, tmp_path):
    path = tmp_path / "mini.osm"
    path.write_text(OSM, encoding="utf-8")
    ingest.import_extract(db_session, path, POLY, "test://mini", report=lambda _: None)
    return path


def test_import_keeps_wanted_places_names_and_pincodes(db_session, imported):
    rows = db_session.execute(select(GeoPlace.osm_ref, GeoPlace.category)).all()
    assert sorted(rows) == [
        ("node/4", "cafe"),
        ("relation/30", "park"),
        ("way/20", "school"),
    ]
    cafe = db_session.scalars(
        select(GeoPlace).where(GeoPlace.osm_ref == "node/4")
    ).one()
    assert cafe.tags == {"name": "Test Cafe", "addr:postcode": "600020"}
    codes = db_session.scalars(select(GeoName).where(GeoName.kind == "postcode")).all()
    assert [(c.name, c.addresses) for c in codes] == [("600020", 1)]


def test_search_is_answered_locally_without_any_request(db_session, imported, use_map):
    seen = use_map()
    found = geocode(db_session, PlaceQuery(text="Adyar, Chennai, India"))
    assert found.offline and found.source == LOCAL_SOURCE
    assert found.candidates[0].name == "Adyar"
    assert (
        geocode(db_session, PlaceQuery(text="t nagar")).candidates[0].kind == "suburb"
    )
    assert geocode(db_session, PlaceQuery(postal_code="600020")).offline
    nearby = places_around(db_session, 13.0067, 80.257, 800, ["cafe", "school", "park"])
    assert nearby.offline
    assert [e.id for e in nearby.elements] == ["node/4", "relation/30", "way/20"]
    far = places_around(db_session, 13.2, 80.2, 800, ["cafe"])
    assert far.elements == [] and far.offline  # nothing mapped is an answer
    assert seen == []


@pytest.mark.parametrize(
    "lat,lon,radius",
    [(18.52, 73.85, 800), (12.801, 80.25, 1500)],
    ids=["outside", "circle crosses the boundary"],
)
def test_outside_coverage_asks_the_public_service(
    db_session, imported, use_map, lat, lon, radius
):
    seen = use_map(overpass={"elements": []})
    assert not places_around(db_session, lat, lon, radius, ["cafe"]).offline
    assert [name for name, _ in seen] == ["overpass"]


def test_a_namesake_elsewhere_is_not_answered_from_the_extract(
    db_session, imported, use_map
):
    seen = use_map(nominatim=[])
    assert not geocode(db_session, PlaceQuery(text="Adyar, Mumbai")).offline
    assert [name for name, _ in seen] == ["nominatim"]


def test_reimport_replaces_and_an_unfinished_import_is_ignored(
    db_session, imported, tmp_path
):
    again = ingest.import_extract(
        db_session, imported, POLY, "test://mini", report=lambda _: None
    )
    assert local.active_dataset(db_session).id == again.id

    def stop(*_):
        raise KeyboardInterrupt

    changed = tmp_path / "new.osm"
    changed.write_text(OSM.replace("Test Cafe", "Renamed"), encoding="utf-8")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(ingest._Writer, "finish", stop)
        with pytest.raises(KeyboardInterrupt):
            ingest.import_extract(
                db_session, changed, POLY, "test://mini", report=lambda _: None
            )
    assert local.active_dataset(db_session).id == again.id  # still the old data
    newer = ingest.import_extract(
        db_session, changed, POLY, "test://mini", report=lambda _: None
    )
    assert db_session.scalar(select(func.count()).select_from(GeoDataset)) == 1
    assert db_session.scalar(select(func.count()).select_from(GeoPlace)) == 3
    assert local.active_dataset(db_session).id == newer.id


def test_download_resumes_and_checks_the_file(tmp_path, monkeypatch):
    body = b"x" * 3000
    digest = __import__("hashlib").md5(body).hexdigest()
    ranges = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith(".md5"):
            return httpx.Response(200, text=f"{digest}  file")
        if url.endswith(".poly"):
            return httpx.Response(200, text=POLY)
        if request.method == "HEAD":
            return httpx.Response(200, headers={"content-length": str(len(body))})
        ranges.append(request.headers.get("range"))
        start = int(ranges[-1][6:-1]) if ranges[-1] else 0
        return httpx.Response(206 if start else 200, content=body[start:])

    real = httpx.Client
    monkeypatch.setattr(
        ingest.httpx,
        "Client",
        lambda **_: real(transport=httpx.MockTransport(handler)),
    )
    (tmp_path / "zone-latest.osm.part").write_bytes(body[:1000])
    (tmp_path / "zone-latest.osm.pbf").write_bytes(b"old")
    path, _, boundary = ingest.download("zone", tmp_path, report=lambda _: None)
    assert path.read_bytes() == body and ranges == ["bytes=1000-"]
    assert len(ingest.parse_boundary(boundary)) == 1


def test_initials_in_names_compare_equal():
    from app.geo.local import name_key

    assert name_key("K K Nagar") == name_key("K.K. Nagar") == name_key("KK Nagar")
    assert name_key("R S Puram") == name_key("RS Puram")


def test_offline_an_unknown_name_is_explained(db_session, imported, use_map):
    def unreachable(request):
        raise httpx.ConnectError("no network", request=request)

    use_map(nominatim=unreachable)
    with pytest.raises(GeoError) as raised:
        geocode(db_session, PlaceQuery(text="Besant Nagar"))
    assert raised.value.kind == "offline"
    assert "not in the map data on this computer" in raised.value.message


# --- business listings from Overture Maps ------------------------------------------------------


def _listing(ref, name, kind, lat, lon, street="1 Test Road", sure=0.9, city="Chennai"):
    return (ref, name, None, kind, ["food_and_drink", kind], sure, lat, lon) + (
        street,
        city,
        "600020",
        None,
        "meta",
    )


def test_listings_are_searched_with_the_map_and_a_business_in_both_counts_once(
    db_session, imported, use_map, monkeypatch
):
    rows = [
        _listing("a", "Test Cafe's", "cafe", 13.0071, 80.2576),
        _listing("b", "Corner Bakery", "bakery", 13.0072, 80.2572, "3\\U002F4 Lane"),
        _listing("c", "Unlisted kind", "embassy", 13.0072, 80.2572),
    ]
    monkeypatch.setattr(overture, "read_places", lambda files, box: iter(rows))
    dataset = overture.import_places(
        db_session, lambda _: None, files="test", release="2026-12-16.0"
    )
    assert dataset.status == "active" and dataset.provider == local.OVERTURE
    assert local.active_dataset(db_session).provider == local.OPENSTREETMAP

    seen = use_map()
    found = places_around(db_session, 13.0067, 80.257, 800, ["cafe", "bakery"])
    names = {e.tags["name"]: e for e in found.elements}
    assert set(names) == {"Test Cafe", "Corner Bakery"} and seen == []
    assert names["Corner Bakery"].tags["addr:street"] == "3/4 Lane"
    assert names["Test Cafe"].id == "node/4"
    assert "Overture" in found.attribution and "OpenStreetMap" in found.attribution


def test_listings_beyond_the_map_extract_are_used_with_and_without_the_map_service(
    db_session, imported, use_map, monkeypatch
):
    # Inside the rectangle the listings were downloaded for, outside the extract's boundary.
    rows = [_listing("m", "Dadar Bakery", "bakery", 12.95, 80.2)]
    monkeypatch.setattr(overture, "read_places", lambda files, box: iter(rows))
    overture.import_places(db_session, lambda _: None, files="t", release="1.0")
    dataset = local.active_dataset(db_session)
    dataset.boundary = [[False, [[80, 13], [80.5, 13], [80.5, 13.3], [80, 13.3]]]]
    db_session.commit()

    osm = {"type": "node", "id": 7, "lat": 12.951, "lon": 80.2}
    osm["tags"] = {"amenity": "cafe", "name": "Corner Cafe"}
    use_map(overpass={"elements": [osm]})
    found = places_around(db_session, 12.95, 80.2, 800, ["cafe", "bakery"])
    assert [e.name for e in found.elements] == ["Dadar Bakery", "Corner Cafe"]
    assert "Overture" in found.source and not found.listings_only

    use_map(overpass=lambda _: httpx.Response(504))
    found = places_around(db_session, 12.95, 80.2, 900, ["cafe", "bakery"])
    assert [e.name for e in found.elements] == ["Dadar Bakery"]
    assert found.listings_only
    with pytest.raises(GeoError):  # nothing stored there either
        places_around(db_session, 12.85, 80.4, 300, ["cafe"])


def test_two_shops_of_one_name_far_apart_stay_two():
    def shop(ref, lat):
        return {
            "id": ref,
            "lat": lat,
            "lon": 80.25,
            "distance": 1,
            "categories": ["bakery"],
            "tags": {"name": "Adyar Bakery"},
        }

    near = [shop("node/1", 13.0), shop("overture/2", 13.001)]
    assert [p["id"] for p in local.merge_same(near)] == ["node/1"]
    far = [shop("node/1", 13.0), shop("overture/2", 13.01)]
    assert len(local.merge_same(far)) == 2


def test_a_trade_is_read_from_a_shops_name_but_not_from_any_name():
    named = categories.classify_by_name
    shop = {"shop": "yes", "name": "Sri Ganga Sweets & Bakery"}
    assert named(shop, []) == ["bakery", "confectionery"]
    assert named({"amenity": "school", "name": "Baker School"}, []) == []
    assert named({"shop": "yes", "name": "Bakerman Tools"}, []) == []


@pytest.mark.parametrize(
    "said,kind",
    [
        ("bakeries near Ballard Street, Chennai", "bakery"),
        ("cake shops around here", "bakery"),
        ("sweet shops in Mylapore", "confectionery"),
        ("pharmacies nearby", "pharmacy"),
    ],
)
def test_plurals_and_everyday_words_name_the_kind_of_place(said, kind):
    assert categories.suggest_roles(said)["competitors"] == [kind]


def _listed(ref: str, name: str, lat: float) -> dict:
    return {
        "id": ref,
        "lat": lat,
        "lon": 76.98,
        "tags": {"name": name},
        "categories": [],
    }


def test_accents_and_an_extra_word_at_the_same_door_are_one_business():
    pairs = [
        ("Cafe Coffee Day", "Café Coffee Day"),
        ("Velan Tea Desk", "Velan Kaappi Tea Desk"),
    ]
    for one, other in pairs:
        both = [_listed("node/1", one, 11.0), _listed("overture/1", other, 11.0002)]
        assert [p["id"] for p in local.merge_same(both)] == ["node/1"]
    apart = [
        _listed("node/1", "Chai Kings", 11.0),
        _listed("overture/1", "Chai United", 11.0),
    ]
    assert len(local.merge_same(apart)) == 2


def test_a_tea_company_is_not_a_cafe():
    hidden = categories.not_a_shop
    assert hidden("overture/1", "cafe", "Joonktollee Tea and Industries Ltd.")
    assert hidden("overture/1", "cafe", "Kilkotagiri Tea Estate")
    assert not hidden("overture/1", "cafe", "Estate Coffee House")
    assert not hidden(
        "node/1", "cafe", "The Tea Estate"
    )  # a person mapped it as a cafe
    assert not hidden("overture/1", "wholesale", "Ganga Traders")

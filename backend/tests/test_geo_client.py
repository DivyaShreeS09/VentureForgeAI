"""The map client against scripted services: queries, caching, limits and every failure."""

import httpx
import pytest
from app.core.config import settings
from app.geo import categories
from app.geo import client as geo
from app.geo.client import GeoError, PlaceQuery
from app.models.workspace import SourceCacheEntry
from sqlalchemy import select
from test_support import osm_element, overpass_reply

CHENNAI = [
    {
        "lat": "13.0067",
        "lon": "80.2570",
        "display_name": "Adyar, Chennai, Tamil Nadu, India",
        "type": "suburb",
        "osm_type": "node",
        "osm_id": 42,
        "boundingbox": ["12.99", "13.02", "80.24", "80.27"],
    }
]


def cafe(ident=1, lat=13.0070, lon=80.2575, **tags):
    return osm_element(
        "node", ident, lat, lon, amenity="cafe", name="Filter Kaapi", **tags
    )


# --- place search -----------------------------------------------------------------------------


def test_a_place_is_found_and_the_request_is_built_from_the_parts(db_session, use_map):
    seen = use_map(nominatim=CHENNAI)
    result = geo.geocode(
        db_session, PlaceQuery(locality="Adyar", city="Chennai", country="India")
    )
    assert result.candidates[0].name.startswith("Adyar, Chennai")
    assert (result.candidates[0].lat, result.candidates[0].lon) == (13.0067, 80.257)
    assert result.candidates[0].osm_url == "https://www.openstreetmap.org/node/42"
    assert result.attribution.startswith("© OpenStreetMap")
    assert seen.of("nominatim")[0]["q"] == "Adyar, Chennai, India"
    assert seen.of("nominatim")[0]["limit"] == "5"


def test_a_postcode_alone_uses_a_structured_search(db_session, use_map):
    seen = use_map(nominatim=CHENNAI)
    geo.geocode(db_session, PlaceQuery(postal_code="600020", country="India"))
    params = seen.of("nominatim")[0]
    assert params["postalcode"] == "600020" and params["country"] == "India"
    assert "q" not in params


def test_an_empty_search_is_refused_without_contacting_anyone(db_session, use_map):
    seen = use_map(nominatim=CHENNAI)
    with pytest.raises(GeoError) as caught:
        geo.geocode(db_session, PlaceQuery(city="  "))
    assert caught.value.kind == "bad_request" and not seen


def test_the_same_search_is_answered_from_the_cache(db_session, use_map):
    seen = use_map(nominatim=CHENNAI)
    first = geo.geocode(db_session, PlaceQuery(city="Chennai"))
    second = geo.geocode(db_session, PlaceQuery(city="Chennai"))
    assert len(seen) == 1
    assert not first.from_cache and second.from_cache and not second.stale
    assert second.retrieved_at == first.retrieved_at.replace(tzinfo=None) or (
        second.retrieved_at.replace(tzinfo=None)
        == first.retrieved_at.replace(tzinfo=None)
    )


def test_unusable_rows_are_skipped_not_invented(db_session, use_map):
    use_map(nominatim=[{"display_name": "no coordinates"}, CHENNAI[0]])
    assert len(geo.geocode(db_session, PlaceQuery(city="x")).candidates) == 1
    use_map(nominatim=[])
    assert geo.geocode(db_session, PlaceQuery(city="nowhere at all")).candidates == []


def test_an_expired_cache_entry_is_used_when_the_service_is_down_and_marked_stale(
    db_session, use_map
):
    use_map(nominatim=CHENNAI)
    geo.geocode(db_session, PlaceQuery(city="Chennai"))
    entry = db_session.scalars(select(SourceCacheEntry)).one()
    entry.expires_at = entry.fetched_at  # long out of date
    db_session.commit()

    def down(request):
        raise httpx.ConnectError("no network")

    use_map(nominatim=down)
    result = geo.geocode(db_session, PlaceQuery(city="Chennai"))
    assert result.stale and result.from_cache and result.candidates


@pytest.mark.parametrize(
    "script,kind",
    [
        (lambda r: httpx.Response(429), "rate_limited"),
        (lambda r: httpx.Response(503), "provider_error"),
        (lambda r: httpx.Response(200, text="<html>not json</html>"), "provider_error"),
        (lambda r: httpx.Response(200, json={"error": "x"}), "provider_error"),
        (lambda r: (_ for _ in ()).throw(httpx.ConnectError("x")), "offline"),
        (lambda r: (_ for _ in ()).throw(httpx.ReadTimeout("x")), "offline"),
    ],
)
def test_search_failures_have_a_clear_kind_and_nothing_is_cached(
    db_session, use_map, script, kind
):
    use_map(nominatim=script)
    with pytest.raises(GeoError) as caught:
        geo.geocode(db_session, PlaceQuery(city="Chennai"))
    assert caught.value.kind == kind and caught.value.message
    assert not db_session.scalars(select(SourceCacheEntry)).all()


def test_switched_off_lookups_use_saved_results_only(db_session, use_map, monkeypatch):
    use_map(nominatim=CHENNAI)
    geo.geocode(db_session, PlaceQuery(city="Chennai"))
    monkeypatch.setattr(settings, "geo_enabled", False)
    assert geo.geocode(db_session, PlaceQuery(city="Chennai")).from_cache
    with pytest.raises(GeoError) as caught:
        geo.geocode(db_session, PlaceQuery(city="Mumbai"))
    assert caught.value.kind == "disabled"


# --- places around a point ----------------------------------------------------------------------


def test_the_query_contains_only_whitelisted_tags_and_a_bounded_radius():
    query = geo.build_query(13.0067, 80.257, 1500, ["cafe", "bar_pub"])
    assert '["amenity"="cafe"](around:1500,13.00670,80.25700)' in query
    assert '["amenity"="bar"]' in query and '["amenity"="pub"]' in query
    assert "out center tags 400;" in query and "[timeout:25]" in query
    assert query.count("nwr[") == 3


def test_places_come_back_with_distances_inputs_categories_and_freshness(
    db_session, use_map
):
    seen = use_map(
        overpass=overpass_reply(
            cafe(1), cafe(2, 13.0100, 80.2600, phone="+91 99999 99999")
        )
    )
    result = geo.places_around(db_session, 13.0067, 80.257, 1500, ["cafe"])
    assert [e.id for e in result.elements] == ["node/1", "node/2"]
    assert (
        result.elements[0].categories == ["cafe"]
        and result.elements[0].name == "Filter Kaapi"
    )
    assert result.data_as_of == "2026-12-10T08:00:00Z" and not result.truncated
    assert result.elements[0].osm_url == "https://www.openstreetmap.org/node/1"
    assert "around:1500" in seen.of("overpass")[0]


def test_phone_numbers_and_mapper_details_are_dropped_and_never_saved(
    db_session, use_map
):
    element = cafe(1, phone="+91 98400 00000", **{"contact:email": "a@b.example"})
    element["user"] = "some_mapper"
    use_map(overpass=overpass_reply(element))
    result = geo.places_around(db_session, 13.0067, 80.257, 1500, ["cafe"])
    assert "phone" not in result.elements[0].tags
    saved = str(db_session.scalars(select(SourceCacheEntry)).one().payload)
    for secret in ("98400", "a@b.example", "some_mapper"):
        assert secret not in saved


def test_ways_and_areas_use_their_centre_and_elements_without_a_known_category_are_ignored(
    db_session, use_map
):
    area = osm_element("way", 9, 13.011, 80.262, landuse="residential")
    stray = osm_element("node", 3, 13.0, 80.2, shop="unknown_kind")
    use_map(overpass=overpass_reply(area, stray))
    result = geo.places_around(db_session, 13.0067, 80.257, 1500, ["residential"])
    assert [(e.id, e.categories) for e in result.elements] == [
        ("way/9", ["residential"])
    ]
    assert (result.elements[0].lat, result.elements[0].lon) == (13.011, 80.262)


def test_a_full_answer_is_flagged_as_possibly_truncated(
    db_session, use_map, monkeypatch
):
    monkeypatch.setattr(settings, "geo_max_elements", 10)
    use_map(overpass=overpass_reply(*[cafe(i) for i in range(10)]))
    assert geo.places_around(db_session, 13.0, 80.2, 1000, ["cafe"]).truncated


def test_the_same_question_is_not_asked_twice_but_a_different_one_is(
    db_session, use_map
):
    seen = use_map(overpass=overpass_reply(cafe(1)))
    geo.places_around(db_session, 13.0067, 80.257, 1500, ["cafe"])
    again = geo.places_around(db_session, 13.0067, 80.257, 1500, ["cafe"])
    assert again.from_cache and len(seen.of("overpass")) == 1
    geo.places_around(db_session, 13.0067, 80.257, 1500, ["bakery"])
    geo.places_around(db_session, 13.0067, 80.257, 2000, ["cafe"])
    assert len(seen.of("overpass")) == 3


def test_the_radius_is_clamped_to_what_the_installation_allows(db_session, use_map):
    seen = use_map(overpass=overpass_reply())
    result = geo.places_around(db_session, 13.0, 80.2, 90_000, ["cafe"])
    assert result.radius_m == settings.geo_max_radius_m
    assert f"around:{settings.geo_max_radius_m}" in seen.of("overpass")[0]
    assert geo.places_around(db_session, 13.0, 80.2, 5, ["cafe"]).radius_m == 100


@pytest.mark.parametrize(
    "lat,lon,ids",
    [
        (91, 0, ["cafe"]),
        (0, 181, ["cafe"]),
        (float("nan"), 0, ["cafe"]),
        (13.0, 80.2, []),
        (13.0, 80.2, ["cafe", 'x"];drop']),
    ],
)
def test_invalid_locations_and_categories_never_reach_the_service(
    db_session, use_map, lat, lon, ids
):
    seen = use_map(overpass=overpass_reply())
    with pytest.raises(GeoError) as caught:
        geo.places_around(db_session, lat, lon, 1000, ids)
    assert caught.value.kind == "bad_request" and not seen


def test_a_busy_first_mirror_falls_back_to_the_next(db_session, use_map, monkeypatch):
    monkeypatch.setattr(
        settings,
        "geo_overpass_urls",
        "https://one.example/api, https://two.example/api",
    )
    hosts = []

    def script(request):
        hosts.append(request.url.host)
        if request.url.host == "one.example":
            return httpx.Response(429)
        return httpx.Response(200, json=overpass_reply(cafe(1)))

    use_map(overpass=script)
    result = geo.places_around(db_session, 13.0, 80.2, 1000, ["cafe"])
    assert hosts == ["one.example", "two.example"] and len(result.elements) == 1


def test_a_mirror_that_just_failed_is_skipped_for_a_while(
    db_session, use_map, monkeypatch
):
    monkeypatch.setattr(
        settings,
        "geo_overpass_urls",
        "https://one.example/api, https://two.example/api",
    )
    hosts = []

    def script(request):
        hosts.append(request.url.host)
        if request.url.host == "one.example":
            return httpx.Response(502)
        return httpx.Response(200, json=overpass_reply(cafe(1)))

    use_map(overpass=script)
    geo.places_around(db_session, 13.0, 80.2, 1000, ["cafe"])
    geo.places_around(db_session, 13.0, 80.2, 1500, ["cafe"])
    # the second search never bothered the mirror that had just failed
    assert hosts == ["one.example", "two.example", "two.example"]
    monkeypatch.setattr(settings, "geo_mirror_cooldown_seconds", 0)
    geo._mirror_down_until.clear()
    geo.places_around(db_session, 13.0, 80.2, 2000, ["cafe"])
    geo.places_around(db_session, 13.0, 80.2, 2500, ["cafe"])
    assert hosts[3:] == ["one.example", "two.example", "one.example", "two.example"]


def test_when_every_mirror_is_cooling_down_they_are_all_tried_again(
    db_session, use_map, monkeypatch
):
    monkeypatch.setattr(settings, "geo_overpass_urls", "https://one.example/api")
    use_map(overpass=lambda r: httpx.Response(502))
    for radius in (1000, 1500):
        try:
            geo.places_around(db_session, 13.0, 80.2, radius, ["cafe"])
        except GeoError as exc:
            assert exc.kind == "provider_error"
    use_map(overpass=overpass_reply(cafe(1)))
    assert geo.places_around(db_session, 13.0, 80.2, 1700, ["cafe"]).elements


def test_an_overloaded_service_that_reports_a_runtime_error_is_a_failure(
    db_session, use_map
):
    use_map(overpass={"elements": [], "remark": "runtime error: Query timed out in x"})
    with pytest.raises(GeoError) as caught:
        geo.places_around(db_session, 13.0, 80.2, 1000, ["cafe"])
    assert caught.value.kind == "provider_error"
    assert not db_session.scalars(select(SourceCacheEntry)).all()


def test_when_every_mirror_fails_the_error_says_why_and_old_data_is_served_stale(
    db_session, use_map
):
    use_map(overpass=overpass_reply(cafe(1)))
    geo.places_around(db_session, 13.0, 80.2, 1000, ["cafe"])
    entry = db_session.scalars(select(SourceCacheEntry)).one()
    entry.expires_at = entry.fetched_at
    db_session.commit()

    use_map(overpass=lambda r: httpx.Response(504))
    stale = geo.places_around(db_session, 13.0, 80.2, 1000, ["cafe"])
    assert stale.stale and stale.from_cache and len(stale.elements) == 1

    db_session.delete(entry)
    db_session.commit()
    with pytest.raises(GeoError) as caught:
        geo.places_around(db_session, 13.0, 80.2, 1000, ["cafe"])
    assert caught.value.kind == "provider_error"


def test_an_unreachable_network_is_reported_as_offline(db_session, use_map):
    def down(request):
        raise httpx.ConnectError("unreachable")

    use_map(overpass=down)
    with pytest.raises(GeoError) as caught:
        geo.places_around(db_session, 13.0, 80.2, 1000, ["cafe"])
    assert caught.value.kind == "offline"


def test_requests_identify_the_application_and_follow_the_provider_rate_limit(
    monkeypatch,
):
    """The real client factory is checked (not the scripted one)."""
    from app.services import source_cache

    monkeypatch.undo()  # the autouse guard replaced new_http; use the real one here
    http = source_cache.new_http()
    assert http.headers["User-Agent"].startswith("VentureForgeAI/")
    assert "@" not in http.headers["User-Agent"]  # no personal contact details
    assert settings.geo_nominatim_interval_seconds >= 1.0
    http.close()


def test_every_category_id_is_known_and_classifies_its_own_tags():
    for cid, (_, pairs) in categories.CATEGORIES.items():
        for key, value in pairs:
            assert cid in categories.classify({key: value})


def test_suggestions_from_a_description_come_only_from_fixed_keywords():
    roles = categories.suggest_roles("A coffee shop and bakery near a college")
    assert roles["competitors"] == ["cafe", "bakery"]
    assert "college" in roles["demand"] and "bus_stop" in roles["access"]
    centre = categories.suggest_roles("A coaching and tuition centre for exam prep")
    assert centre["competitors"] == ["tutoring"]
    digital = categories.suggest_roles("An AI tutor app for exam preparation")
    assert all(v == [] for v in digital.values())  # not a place-based business
    unknown = categories.suggest_roles("Interplanetary freight brokerage")
    assert all(v == [] for v in unknown.values())


def test_a_busy_map_service_is_replaced_by_place_search(db_session, use_map):
    """From an audit: the search ended at "at capacity" with nothing else to try."""
    row = {
        "osm_type": "node", "osm_id": 9, "lat": "13.0005", "lon": "80.2005",
        "category": "amenity", "type": "cafe", "name": "Kaapi House",
        "extratags": {"opening_hours": "Mo-Su 07:00-22:00", "phone": "123"},
    }  # fmt: skip
    far = {**row, "osm_id": 10, "lat": "13.0089", "lon": "80.2089"}  # corner of the box
    seen = use_map(nominatim=[row, far], overpass=lambda r: httpx.Response(504))
    found = geo.places_around(db_session, 13.0, 80.2, 1000, ["cafe"])
    assert [e.name for e in found.elements] == ["Kaapi House"]
    assert found.by_place_search and found.truncated and not found.not_searched
    assert "phone" not in found.elements[0].tags
    asked = len(seen.of("nominatim"))
    geo.places_around(db_session, 13.0, 80.2, 1000, ["cafe"])
    assert len(seen.of("nominatim")) == asked  # answered from the cache


def test_the_second_choice_says_which_kinds_it_did_not_look_for(db_session, use_map):
    row = {"osm_type": "node", "osm_id": 9, "lat": "13.0", "lon": "80.2",
           "category": "amenity", "type": "cafe", "name": "Kaapi House"}  # fmt: skip
    use_map(nominatim=[row], overpass=lambda r: httpx.Response(504))
    kinds = ["cafe", *(c for c in categories.CATEGORIES if c != "cafe")]
    found = geo.places_around(db_session, 13.0, 80.2, 1000, kinds)
    assert "cafe" not in found.not_searched and found.not_searched


def test_an_empty_second_choice_is_not_reported_as_an_empty_area(db_session, use_map):
    use_map(nominatim=[], overpass=lambda r: httpx.Response(504))
    with pytest.raises(GeoError) as caught:
        geo.places_around(db_session, 13.0, 80.2, 1000, ["cafe"])
    assert "capacity" in caught.value.message

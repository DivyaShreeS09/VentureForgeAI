"""Location search end to end over HTTP, with a scripted map service."""

import httpx
import pytest
from app.analysis import location_evidence as evidence
from app.core.config import settings
from app.geo.client import Element
from app.models.workspace import SourceCacheEntry, VentureDocument
from app.services import rate_limit
from sqlalchemy import select
from test_support import at, city, nominatim, share, venture

SIGNALS = {"competitors": ["cafe"], "demand": ["college"], "access": ["bus_stop"]}

SEARCH = {
    "areas": [
        {"label": "Adyar", "query": {"locality": "Adyar", "city": "Chennai"}},
        {"label": "T Nagar", "query": {"locality": "T Nagar", "city": "Chennai"}},
    ],
    "radius_m": 1500,
    "signals": SIGNALS,
}


def url(sid, tail):
    return f"/api/v1/startups/{sid}/location/{tail}"


def test_two_areas_are_found_profiled_and_compared(client, use_map):
    seen = use_map(nominatim=nominatim, overpass=city)
    sid = venture(client)
    result = client.post(url(sid, "search"), json=SEARCH).json()
    areas = {a["label"]: a for a in result["areas"]}
    assert areas["Adyar"]["profile"]["roles"]["competitors"]["count"] == 1
    assert areas["T Nagar"]["profile"]["roles"]["competitors"]["count"] == 3
    assert areas["Adyar"]["profile"]["roles"]["demand"]["count"] == 3
    assert areas["Adyar"]["resolved"]["matched"].startswith("Adyar, Chennai")
    # Adyar: demand 3/3 - competitors 1/3 + access 1/3 x 0.5 = 1 - 0.333 + 0.167 = 0.833
    # T Nagar: demand 1/3 - competitors 3/3 + access 3/3 x 0.5 = 0.333 - 1 + 0.5 = -0.167
    scores = {a["label"]: a["score"] for a in result["comparison"]["areas"]}
    assert scores == {"Adyar": 0.833, "T Nagar": -0.167}
    assert result["comparison"]["areas"][0]["label"] == "Adyar"
    assert len(seen.of("nominatim")) == 2 and len(seen.of("overpass")) == 2
    assert result["attribution"].startswith("© OpenStreetMap")
    assert any(
        "not" in text.lower() and "footfall" in text for text in result["limitations"]
    )
    overpass_source = next(
        s for s in result["sources"] if s["provider"].startswith("Overpass")
    )
    assert overpass_source["data_as_of"] == "2026-12-10T08:00:00Z"
    assert areas["Adyar"]["competitors"][0]["name"] == "Kaapi Corner"
    assert areas["Adyar"]["competitors"][0]["price_note"] is None


def test_coordinates_can_be_used_without_any_place_search(client, use_map):
    seen = use_map(overpass=city)
    sid = venture(client)
    body = {**SEARCH, "areas": [{"label": "Pin", "lat": 13.0067, "lon": 80.257}]}
    result = client.post(url(sid, "search"), json=body).json()
    assert (
        not seen.of("nominatim")
        and result["areas"][0]["resolved"]["method"] == "coordinates entered"
    )
    assert result["comparison"]["areas"][0]["rank"] is None  # one area: nothing to rank


def test_an_unknown_place_is_reported_next_to_the_areas_that_were_found(
    client, use_map
):
    use_map(nominatim=nominatim, overpass=city)
    sid = venture(client)
    body = {
        **SEARCH,
        "areas": [
            SEARCH["areas"][0],
            {"label": "Atlantis", "query": {"city": "Atlantis"}},
        ],
    }
    result = client.post(url(sid, "search"), json=body).json()
    assert [a["label"] for a in result["areas"]] == ["Adyar"]
    assert result["errors"] == [
        {
            "area": "Atlantis",
            "kind": "not_found",
            "message": "No place matching 'Atlantis' was found on the map.",
        }
    ]


def test_when_the_map_cannot_be_reached_the_answer_says_so(client, use_map):
    def down(request):
        raise httpx.ConnectError("offline")

    use_map(nominatim=down, overpass=down)
    sid = venture(client)
    response = client.post(url(sid, "search"), json=SEARCH)
    assert response.status_code == 503
    assert response.json()["detail"]["kind"] == "offline"


def test_a_busy_provider_is_a_429_and_a_broken_one_a_502(client, use_map):
    use_map(nominatim=nominatim, overpass=lambda r: httpx.Response(429))
    sid = venture(client)
    assert client.post(url(sid, "search"), json=SEARCH).status_code == 429
    use_map(nominatim=nominatim, overpass=lambda r: httpx.Response(500))
    assert client.post(url(sid, "search"), json=SEARCH).status_code == 502


def test_repeating_a_search_uses_the_cache_and_an_outage_then_serves_stale_data(
    client, use_map, db_session
):
    seen = use_map(nominatim=nominatim, overpass=city)
    sid = venture(client)
    client.post(url(sid, "search"), json=SEARCH)
    again = client.post(url(sid, "search"), json=SEARCH).json()
    assert len(seen.of("overpass")) == 2  # no new requests
    assert all(s["from_cache"] for s in again["sources"])

    for entry in db_session.scalars(select(SourceCacheEntry)):
        entry.expires_at = entry.fetched_at
    db_session.commit()

    def down(request):
        raise httpx.ConnectError("offline")

    use_map(nominatim=down, overpass=down)
    stale = client.post(url(sid, "search"), json=SEARCH).json()
    assert all(s["stale"] for s in stale["sources"])
    warnings = " ".join(w for a in stale["areas"] for w in a["profile"]["warnings"])
    assert "saved copy" in warnings and "may be out of date" in warnings


def test_switching_lookups_off_works_from_saved_results_only(
    client, use_map, monkeypatch
):
    use_map(nominatim=nominatim, overpass=city)
    sid = venture(client)
    client.post(url(sid, "search"), json=SEARCH)
    monkeypatch.setattr(settings, "geo_enabled", False)
    assert client.post(url(sid, "search"), json=SEARCH).status_code == 200
    other = {**SEARCH, "radius_m": 900}
    response = client.post(url(sid, "search"), json=other)
    assert (
        response.status_code == 503 and response.json()["detail"]["kind"] == "disabled"
    )


def test_bad_requests_are_refused_before_any_lookup(client, use_map):
    seen = use_map(nominatim=nominatim, overpass=city)
    sid = venture(client)
    bad = [
        {**SEARCH, "signals": {"competitors": ["nightclub"]}},
        {**SEARCH, "signals": {}},
        {**SEARCH, "areas": []},
        {**SEARCH, "areas": SEARCH["areas"] * 3},
        {**SEARCH, "areas": [{"label": "x", "lat": 13.0}]},
        {**SEARCH, "areas": [{"label": "x"}]},
        {**SEARCH, "radius_m": 99999},
        {**SEARCH, "weights": {"competitors": 10}},
        {**SEARCH, "weights": {"vibes": 1}},
        {**SEARCH, "competitor_notes": {"not-an-id": "x"}},
    ]
    for body in bad:
        assert client.post(url(sid, "search"), json=body).status_code == 422, body
    assert not seen


def test_weights_change_the_comparison(client, use_map):
    use_map(nominatim=nominatim, overpass=city)
    sid = venture(client)
    body = {**SEARCH, "weights": {"competitors": 0, "demand": 0, "access": 1}}
    result = client.post(url(sid, "search"), json=body).json()
    assert result["comparison"]["areas"][0]["label"] == "T Nagar"  # most bus stops


def test_saving_a_search_stores_a_snapshot_and_versions_and_flags_age(
    client, use_map, db_session
):
    import datetime as dt

    use_map(nominatim=nominatim, overpass=city)
    sid = venture(client)
    first = client.put(url(sid, "searches/Chennai shortlist"), json=SEARCH).json()
    assert first["version"] == 1 and first["outdated"] is False
    assert first["snapshot"]["areas"][0]["profile"]["freshness"]["retrieved_at"]
    second = client.put(
        url(sid, "searches/Chennai shortlist"), json=SEARCH, headers=at(1)
    ).json()
    assert second["version"] == 2 and len(second["versions"]) == 2
    assert [s["name"] for s in client.get(url(sid, "searches")).json()] == [
        "Chennai shortlist"
    ]

    for doc in db_session.scalars(select(VentureDocument)):
        doc.created_at = doc.created_at - dt.timedelta(days=20)
    db_session.commit()
    old = client.get(url(sid, "searches/Chennai shortlist")).json()
    assert old["outdated"] is True and old["age_days"] >= 20


def test_price_notes_are_the_persons_own_and_appear_only_after_they_are_saved(
    client, use_map
):
    use_map(nominatim=nominatim, overpass=city)
    sid = venture(client)
    client.put(url(sid, "searches/s"), json=SEARCH)
    view = client.put(
        url(sid, "searches/s/notes"), json={"node/1": "about 120 per cup"}
    ).json()
    row = view["snapshot"]["areas"][0]["competitors"][0]
    assert row["id"] == "node/1"
    assert row["price_note"] == {
        "text": "about 120 per cup",
        "source": "entered by you",
    }
    assert view["version"] == 2
    assert (
        client.put(url(sid, "searches/s/notes"), json={"bogus": "x"}).status_code == 422
    )
    cleared = client.put(url(sid, "searches/s/notes"), json={}).json()
    assert cleared["snapshot"]["areas"][0]["competitors"][0]["price_note"] is None


def test_a_saved_search_can_be_deleted(client, use_map):
    use_map(nominatim=nominatim, overpass=city)
    sid = venture(client)
    client.put(url(sid, "searches/s"), json=SEARCH)
    assert client.delete(url(sid, "searches/s")).status_code == 204
    assert client.get(url(sid, "searches/s")).status_code == 404
    assert client.delete(url(sid, "searches/s")).status_code == 404


def test_searches_belong_to_their_own_venture(client, use_map):
    use_map(nominatim=nominatim, overpass=city)
    first, second = venture(client), venture(client)
    client.put(url(first, "searches/s"), json=SEARCH)
    assert client.get(url(second, "searches")).json() == []
    assert client.get(url(second, "searches/s")).status_code == 404


def test_viewers_read_saved_searches_but_cannot_search_or_save(
    make_user_client, use_map
):
    owner = make_user_client("owner@example.com")
    viewer = make_user_client("viewer@example.com")
    use_map(nominatim=nominatim, overpass=city)
    sid = venture(owner)
    owner.put(url(sid, "searches/s"), json=SEARCH)
    share(owner, sid, "viewer@example.com", "viewer")
    assert viewer.get(url(sid, "searches/s")).status_code == 200
    assert viewer.get(url(sid, "searches")).status_code == 200
    assert viewer.post(url(sid, "search"), json=SEARCH).status_code == 403
    assert viewer.put(url(sid, "searches/s"), json=SEARCH).status_code == 403
    assert viewer.put(url(sid, "searches/s/notes"), json={}).status_code == 403
    assert viewer.delete(url(sid, "searches/s")).status_code == 403


def test_strangers_and_anonymous_users_see_nothing(
    make_user_client, anonymous_client, use_map
):
    owner = make_user_client("owner@example.com")
    stranger = make_user_client("stranger@example.com")
    use_map(nominatim=nominatim, overpass=city)
    sid = venture(owner)
    owner.put(url(sid, "searches/s"), json=SEARCH)
    calls = (
        lambda c: c.get(url(sid, "searches")),
        lambda c: c.get(url(sid, "searches/s")),
        lambda c: c.post(url(sid, "search"), json=SEARCH),
        lambda c: c.put(url(sid, "searches/s"), json=SEARCH),
        lambda c: c.delete(url(sid, "searches/s")),
        lambda c: c.post(url(sid, "suggest"), json={"description": "cafe"}),
    )
    for call in calls:
        assert call(stranger).status_code == 404
        assert call(anonymous_client).status_code == 401
    assert anonymous_client.get(url(sid, "categories")).status_code == 401


def test_each_user_has_a_limit_on_map_searches(client, use_map, monkeypatch):
    monkeypatch.setitem(rate_limit.RULES, "geo", (2, 300))
    use_map(nominatim=nominatim, overpass=city)
    sid = venture(client)
    assert client.post(url(sid, "search"), json=SEARCH).status_code == 200
    assert client.post(url(sid, "search"), json=SEARCH).status_code == 200
    assert client.post(url(sid, "search"), json=SEARCH).status_code == 429


def test_categories_and_suggestions_come_from_fixed_lists(client):
    sid = venture(client)
    listed = client.get(url(sid, "categories")).json()
    assert {"id": "cafe", "label": "Cafe"} in listed["categories"]
    assert listed["roles"] == [
        "competitors",
        "substitutes",
        "complements",
        "demand",
        "access",
        "suppliers",
    ]
    suggestion = client.post(
        url(sid, "suggest"), json={"description": "a bakery near a college"}
    ).json()
    assert suggestion["signals"]["competitors"] == ["bakery"]
    cafe = client.post(url(sid, "suggest"), json={"description": "a cafe"}).json()
    # Indirect competitors never repeat a kind already used for something else.
    assert "tea_shop" in cafe["signals"]["substitutes"]
    assert "bakery" not in cafe["signals"]["substitutes"]
    assert "bakery" in cafe["signals"]["suppliers"]
    nothing = client.post(
        url(sid, "suggest"), json={"description": "interplanetary freight"}
    ).json()
    assert all(v == [] for v in nothing["signals"].values())


def test_saved_searches_are_exported_and_leave_with_the_venture(
    client, use_map, db_session
):
    use_map(nominatim=nominatim, overpass=city)
    sid = venture(client)
    client.put(url(sid, "searches/s"), json=SEARCH)
    exported = client.get(f"/api/v1/startups/{sid}/export").json()["documents"]
    assert exported[0]["kind"] == "location_search" and exported[0]["key"] == "s"
    client.delete(f"/api/v1/startups/{sid}")
    assert not db_session.scalars(select(VentureDocument)).all()


def test_preferences_are_reported_beside_the_evidence_and_never_scored(client, use_map):
    use_map(nominatim=nominatim, overpass=city)
    sid = venture(client)
    plain = client.post(url(sid, "search"), json=SEARCH).json()
    wanted = {
        "travel_from": "Adyar",
        "max_travel_km": 2,
        "max_transport_m": 100,
        "accessibility": ["wheelchair"],
    }
    result = client.post(
        url(sid, "search"), json={**SEARCH, "preferences": wanted}
    ).json()
    assert result["comparison"] == plain["comparison"]
    areas = {a["label"]: a["preferences"] for a in result["areas"]}
    assert [c["status"] for c in areas["Adyar"]] == ["met", "met", "unknown"]
    assert areas["T Nagar"][0]["status"] == "not_met"
    assert "straight line" in areas["T Nagar"][0]["evidence"]
    access = areas["Adyar"][2]["evidence"]
    assert access.startswith("None of the") and "Visit to check" in access


def test_an_unknown_travel_start_is_an_error_not_a_silent_pass(client, use_map):
    use_map(nominatim=nominatim, overpass=city)
    sid = venture(client)
    body = {**SEARCH, "preferences": {"travel_from": "Nowhere", "max_travel_km": 2}}
    assert client.post(url(sid, "search"), json=body).status_code == 404


def test_accessibility_tags_are_counted_but_never_make_an_area_accessible():
    def place(**tags):
        return Element(id="node/1", lat=0, lon=0, categories=["cafe"], tags=tags)

    places = [place(wheelchair=v) for v in ("yes", "limited", "no")] + [place()]
    check = evidence.accessibility_check(places, "wheelchair")
    assert check["status"] == "unknown"
    assert (
        "1 record wheelchair access, 1 limited, 1 none, and 1 say nothing"
        in (check["evidence"])
    )
    area = evidence.Area(label="A", lat=0, lon=0)
    missing = evidence.transport_check(area, places, 300, 1500)
    assert missing["status"] == "unknown" and "may be unmapped" in missing["evidence"]


def suggested(client, description, discovery, text=None):
    sid = client.post(
        "/api/v1/startups",
        json={
            "name": "V",
            "description": description,
            "market_evidence": {"discovery": discovery},
        },
    ).json()["id"]
    body = {} if text is None else {"description": text}
    return client.post(url(sid, "suggest"), json=body).json()


SHOP = {"venture_type": "physical_business", "operating": ["premises"]}
APP = {"venture_type": "digital_product", "operating": ["online"]}


@pytest.mark.parametrize(
    "description,discovery,competitors,demand",
    [
        (
            "A neighbourhood bakery selling millet bread",
            {**SHOP, "customers": ["consumers"]},
            ["bakery"],
            ["college", "office", "residential"],
        ),
        (
            "Robotics workshops held in schools",
            {
                "venture_type": "service",
                "operating": ["mobile"],
                "customers": ["education"],
            },
            [],
            ["school", "college"],
        ),
        (
            "Appointment software for dental clinics",
            {**APP, "customers": ["businesses"]},
            [],
            ["clinic", "dentist", "office", "commercial"],
        ),
        (
            "Reusable packaging for bakeries",
            {
                "venture_type": "physical_product",
                "operating": ["manufacturing"],
                "customers": ["businesses"],
            },
            [],
            ["bakery", "office", "commercial"],
        ),
        ("A budgeting app", {**APP, "customers": ["consumers"]}, [], []),
    ],
)
def test_kinds_of_place_come_from_the_idea_and_the_answers(
    client, description, discovery, competitors, demand
):
    found = suggested(client, description, discovery)
    assert found["description"] == description  # never "a physical business"
    assert found["signals"]["competitors"] == competitors
    assert found["signals"]["demand"] == demand
    makes = "manufacturing" in discovery["operating"]
    assert ("industrial" in found["signals"]["suppliers"]) is makes


def test_an_edited_description_is_used_as_written(client):
    found = suggested(client, "A bakery in Adyar", SHOP, "A pharmacy")
    assert found["description"] == "A pharmacy"
    assert found["signals"]["competitors"] == ["pharmacy"]


def test_nothing_is_invented_for_an_idea_that_names_no_kind(client):
    found = suggested(client, "Interplanetary freight brokerage", SHOP)
    assert not any(found["signals"].values())

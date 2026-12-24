"""Distances, per-area profiles and the weighted comparison, checked by hand."""

from app.analysis import location_evidence as le
from app.analysis.location_evidence import Area, Signals
from app.geo.client import Element

FRESH = {
    "retrieved_at": "2026-12-10T08:00:00Z",
    "data_as_of": None,
    "truncated": False,
    "stale": False,
}
HERE = Area(label="Here", lat=13.0, lon=80.0)
# 0.0045 degrees of latitude is about 500 m.
NORTH_500 = 13.0045


def place(n, lat, kinds, name="x", **tags):
    return Element(
        id=f"node/{n}", lat=lat, lon=80.0, name=name, categories=kinds, tags=tags
    )


def test_distance_matches_known_geometry():
    assert le.distance_m(13, 80, 13, 80) == 0
    assert le.distance_m(13, 80, 14, 80) == 111195  # one degree of latitude
    assert le.distance_m(0, 0, 0, 1) == 111195  # one degree of longitude on the equator
    assert le.distance_m(13, 80, 13.0045, 80) == 500


SIGNALS = Signals(
    competitors=["cafe"], demand=["college", "office"], access=["bus_stop"]
)


def test_a_profile_counts_by_role_inside_the_radius_only():
    places = [
        place(1, NORTH_500, ["cafe"], "Near cafe"),
        place(2, 13.02, ["cafe"], "Far cafe"),  # about 2.2 km away
        place(3, 13.001, ["college"], "College"),
        place(4, 13.002, ["office"], "Office"),
        place(5, 13.003, ["bus_stop"], "Stop"),
    ]
    result = le.profile(HERE, places, 1000, SIGNALS, FRESH)
    roles = result["roles"]
    assert roles["competitors"]["count"] == 1
    assert roles["competitors"]["nearest"] == {"name": "Near cafe", "distance_m": 500}
    assert roles["demand"]["count"] == 2
    assert roles["demand"]["by_category"] == {"College or university": 1, "Office": 1}
    assert roles["access"]["count"] == 1
    assert "suppliers" not in roles  # not part of this venture's signals
    assert result["coverage"]["places_found"] == 4


def test_density_is_count_per_square_kilometre_of_the_search_circle():
    places = [place(1, 13.001, ["cafe"]), place(2, 13.002, ["cafe"])]
    result = le.profile(HERE, places, 1000, SIGNALS, FRESH)
    assert result["roles"]["competitors"]["per_km2"] == 0.6  # 2 / (pi x 1 km^2)


def test_a_place_in_two_roles_is_counted_in_each():
    both = Signals(competitors=["cafe"], complements=["bakery"])
    places = [place(1, 13.001, ["cafe", "bakery"])]
    roles = le.profile(HERE, places, 1000, both, FRESH)["roles"]
    assert roles["competitors"]["count"] == 1 and roles["complements"]["count"] == 1


def test_no_mapped_competitors_is_flagged_as_unverified_not_as_a_gap():
    places = [place(i, 13.001 * 1, ["college"]) for i in range(1, 8)]
    result = le.profile(HERE, places, 1000, SIGNALS, FRESH)
    text = " ".join(result["warnings"])
    assert "No competitors are listed here" in text
    assert "not evidence that there are none" in text and "check on the ground" in text
    assert "opportunity" not in text.lower()


def test_sparse_truncated_and_stale_results_each_carry_a_warning():
    result = le.profile(
        HERE,
        [place(1, 13.001, ["cafe"])],
        1000,
        SIGNALS,
        {**FRESH, "truncated": True, "stale": True},
    )
    text = " ".join(result["warnings"])
    assert "Very few places" in text and "lower bounds" in text and "saved copy" in text


def test_unnamed_places_are_reported_as_a_coverage_weakness():
    places = [
        place(i, 13.001, ["cafe"], name="" if i < 5 else "Named") for i in range(1, 9)
    ]
    result = le.profile(HERE, places, 1000, SIGNALS, FRESH)
    assert result["coverage"]["named_share"] == 0.5
    places = [place(i, 13.001, ["cafe"], name="") for i in range(1, 9)]
    assert "Fewer than half" in " ".join(
        le.profile(HERE, places, 1000, SIGNALS, FRESH)["warnings"]
    )


def two_areas():
    a_places = (
        [place(i, 13.001, ["college"]) for i in range(4)]
        + [place(10 + i, 13.001, ["cafe"]) for i in range(2)]
        + [place(20 + i, 13.001, ["bus_stop"]) for i in range(2)]
    )
    b_places = [place(30 + i, 13.001, ["office"]) for i in range(2)] + [
        place(40 + i, 13.001, ["bus_stop"]) for i in range(4)
    ]
    a = le.profile(Area(label="A", lat=13.0, lon=80.0), a_places, 1000, SIGNALS, FRESH)
    b = le.profile(Area(label="B", lat=13.0, lon=80.0), b_places, 1000, SIGNALS, FRESH)
    return a, b


def test_the_comparison_is_the_weighted_sum_of_shares_of_the_highest_count():
    a, b = two_areas()
    result = le.compare([a, b])
    scores = {r["label"]: r for r in result["areas"]}
    # A: demand 4/4 x +1, competitors 2/2 x -1, access 2/4 x +0.5   = 1 - 1 + 0.25 = 0.25
    # B: demand 2/4 x +1, competitors 0/2 x -1, access 4/4 x +0.5   = 0.5 + 0 + 0.5 = 1.0
    assert scores["A"]["score"] == 0.25 and scores["B"]["score"] == 1.0
    assert [r["label"] for r in result["areas"]] == ["B", "A"]
    assert [r["rank"] for r in result["areas"]] == [1, 2]
    demand_a = next(f for f in scores["A"]["factors"] if f["role"] == "demand")
    assert (
        demand_a["count"] == 4
        and demand_a["share_of_highest"] == 1
        and demand_a["contribution"] == 1
    )
    assert "not a forecast" in result["method"]
    assert "do not measure footfall" in result["note"]


def test_changing_a_weight_changes_the_ranking_and_zero_removes_the_factor():
    a, b = two_areas()
    # Ignoring competitors: A = 1 + 0.25 = 1.25, B = 0.5 + 0.5 = 1.0
    result = le.compare([a, b], {"competitors": 0})
    assert [r["label"] for r in result["areas"]] == ["A", "B"]
    assert result["areas"][0]["score"] == 1.25
    assert all(f["role"] != "competitors" for f in result["areas"][0]["factors"])
    # Treating competitors as a good sign (a cluster that draws customers)
    assert le.compare([a, b], {"competitors": 1})["areas"][0]["label"] == "A"


def test_the_explanation_names_the_counts_behind_the_score():
    a, b = two_areas()
    explanations = {r["label"]: r["explanation"] for r in le.compare([a, b])["areas"]}
    assert "scores up for 4 mapped customer sources" in explanations["A"]
    assert "scores down for 2 mapped competitors" in explanations["A"]
    assert "scores down" not in explanations["B"]


def test_one_area_is_profiled_but_not_ranked():
    a, _ = two_areas()
    result = le.compare([a])
    assert result["areas"][0]["rank"] is None


def test_an_empty_map_gives_zero_scores_not_a_flattering_one():
    empty = [
        le.profile(Area(label=n, lat=13, lon=80), [], 1000, SIGNALS, FRESH)
        for n in "AB"
    ]
    result = le.compare(empty)
    assert [r["score"] for r in result["areas"]] == [0, 0]
    assert "nothing mapped" in result["areas"][0]["explanation"]


def test_competitors_are_listed_nearest_first_and_prices_come_only_from_the_person():
    places = [
        place(
            1,
            13.009,
            ["cafe"],
            "Far",
            website="https://far.example",
            **{"addr:street": "Lake Rd", "addr:suburb": "Adyar"},
        ),
        place(2, NORTH_500, ["cafe"], "Near", opening_hours="Mo-Su 08:00-22:00"),
        place(3, 13.001, ["cafe"], ""),
        place(4, 13.001, ["college"], "Not a competitor"),
    ]
    rows = le.competitor_list(
        places, (13.0, 80.0), SIGNALS, notes={"node/2": "about 120 per cup"}
    )
    assert [r["id"] for r in rows] == ["node/3", "node/2", "node/1"]
    assert rows[0]["name"] == "(unnamed cafe)" and not rows[0]["named"]
    assert rows[1]["price_note"] == {
        "text": "about 120 per cup",
        "source": "entered by you",
    }
    assert rows[0]["price_note"] is None and rows[2]["price_note"] is None
    assert rows[1]["opening_hours"] == "Mo-Su 08:00-22:00"
    assert (
        rows[2]["address"] == "Lake Rd, Adyar"
        and rows[2]["website"] == "https://far.example"
    )
    assert rows[1]["osm_url"] == "https://www.openstreetmap.org/node/2"
    assert rows[1]["distance_m"] == 500
    assert not any("price" in k and k != "price_note" for k in rows[0])


def test_the_same_inputs_always_give_the_same_comparison():
    a, b = two_areas()
    assert le.compare([a, b]) == le.compare([a, b])


def test_observations_state_counts_without_a_verdict():
    a, b = two_areas()
    notes = le.observations([a, b])
    assert notes == [
        "A: 4 mapped customer sources and 2 mapped competitors within 1000 m."
    ]

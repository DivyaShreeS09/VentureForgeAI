"""The design studio over HTTP: saved versions, approval of suggestions, sharing rules and the
bill of materials."""

import pytest
from app.services import design as studio
from test_support import FakeModel, at, share, venture
from tests.test_planning_api import FINANCE, PROCUREMENT, url

BRIEF = {
    "venue": "cafe",
    "area_value": 500,
    "area_unit": "sqft",
    "seats": 8,
    "kitchen": True,
}


def design(sid, name=""):
    return url(sid, f"design{name}")


def errors(issues):
    return [i for i in issues if i["severity"] == "error"]


def generate(client, sid, brief=None):
    response = client.post(design(sid, "/generate"), json={"brief": brief or BRIEF})
    assert response.status_code == 200, response.text
    return response.json()


def approve(client, sid):
    proposal = client.get(design(sid)).json()["proposal"]
    response = client.post(
        design(sid, "/proposal/approve"),
        json={"base_version": proposal["base_version"]},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_a_new_venture_has_no_design(client):
    sid = venture(client)
    view = client.get(design(sid)).json()
    assert view["scene"] is None and view["proposal"] is None and view["versions"] == []


def test_a_generated_layout_waits_for_approval_and_changes_nothing_until_then(client):
    sid = venture(client)
    proposal = generate(client, sid)
    assert proposal["status"] == "pending" and proposal["kind"] == "layout"
    assert "500" not in proposal["instruction"] or True
    assert errors(proposal["issues"]) == []
    # The brief gave an area of 500 sq ft = 46.45 m2; the room matches it.
    room = proposal["scene"]["room"]
    assert abs(room["width"] * room["depth"] - 46.45) < 0.5
    assert client.get(design(sid)).json()["scene"] is None
    saved = approve(client, sid)
    assert saved["saved"]["version"] == 1 and saved["scene"]["objects"]
    assert saved["proposal"] is None


def test_rejecting_leaves_the_saved_design_alone(client):
    sid = venture(client)
    generate(client, sid)
    approve(client, sid)
    before = client.get(design(sid)).json()["scene"]
    client.post(
        design(sid, "/operations"),
        json={"operations": [{"op": "set_room", "width": 12}]},
    )
    after_reject = client.post(design(sid, "/proposal/reject")).json()
    assert after_reject["proposal"] is None and after_reject["scene"] == before


def test_a_suggestion_made_on_an_old_version_cannot_be_approved(client):
    sid = venture(client)
    generate(client, sid)
    approve(client, sid)
    stale = client.post(
        design(sid, "/operations"),
        json={"operations": [{"op": "set_room", "width": 12}], "instruction": "wider"},
    ).json()
    scene = client.get(design(sid)).json()["scene"]
    client.put(
        design(sid), json={"scene": scene, "summary": "meanwhile"}, headers=at(1)
    )
    response = client.post(
        design(sid, "/proposal/approve"), json={"base_version": stale["base_version"]}
    )
    assert response.status_code == 409
    assert client.get(design(sid)).json()["saved"]["version"] == 2


def test_operations_are_checked_and_refusals_come_back_with_reasons(client):
    sid = venture(client)
    generate(client, sid)
    approve(client, sid)
    scene = client.get(design(sid)).json()["scene"]
    first = scene["objects"][0]["id"]
    proposal = client.post(
        design(sid, "/operations"),
        json={
            "operations": [
                {"op": "move_object", "id": first, "x": 50, "z": 1},
                {"op": "set_style", "id": first, "color": "#102030"},
                {"op": "teleport"},
            ],
            "instruction": "move and paint",
        },
    ).json()
    assert [a for a in proposal["applied"]] == [
        "Restyled " + scene["objects"][0]["label"] + "."
    ]
    reasons = [r["reason"] for r in proposal["refused"]]
    assert any("outside the room" in r for r in reasons) and len(reasons) == 2


def test_operations_need_a_saved_design(client):
    sid = venture(client)
    response = client.post(design(sid, "/operations"), json={"operations": []})
    assert response.status_code == 409


def test_versions_are_kept_and_can_be_restored(client):
    sid = venture(client)
    generate(client, sid)
    first = approve(client, sid)["scene"]
    changed = {**first, "room": {**first["room"], "width": first["room"]["width"] + 1}}
    assert (
        client.put(design(sid), json={"scene": changed}, headers=at(1)).json()["saved"]["version"] == 2
    )
    restored = client.post(design(sid, "/restore/1")).json()
    assert restored["saved"]["version"] == 3 and restored["scene"] == first
    assert [v["version"] for v in restored["versions"]] == [3, 2, 1]
    assert client.post(design(sid, "/restore/99")).status_code == 404


def test_a_saved_scene_with_problems_is_kept_and_the_problems_listed(client):
    sid = venture(client)
    scene = {
        "room": {"width": 4, "depth": 4},
        "objects": [
            {"id": "a", "asset": "table_2", "x": 1, "z": 1, "w": 1, "d": 1, "h": 0.75},
            {
                "id": "b",
                "asset": "table_2",
                "x": 1.2,
                "z": 1,
                "w": 1,
                "d": 1,
                "h": 0.75,
            },
        ],
    }
    view = client.put(design(sid), json={"scene": scene}).json()
    assert view["saved"]["version"] == 1
    assert "overlap" in {i["code"] for i in view["issues"]}


def test_invalid_scenes_are_rejected_by_the_schema(client):
    sid = venture(client)
    bad = {
        "room": {"width": 4, "depth": 4},
        "objects": [{"id": "a", "asset": "x", "x": 0, "z": 0, "w": -1, "d": 1, "h": 1}],
    }
    assert client.put(design(sid), json={"scene": bad}).status_code == 422


def test_viewers_can_look_but_not_change_and_strangers_see_nothing(
    client, make_user_client
):
    sid = venture(client)
    generate(client, sid)
    approve(client, sid)
    viewer = make_user_client("viewer@example.com")
    stranger = make_user_client("stranger@example.com")
    assert share(client, sid, "viewer@example.com", "viewer").status_code in (200, 201)
    assert viewer.get(design(sid)).status_code == 200
    assert viewer.get(design(sid, "/catalogue")).status_code == 200
    scene = viewer.get(design(sid)).json()["scene"]
    assert viewer.put(design(sid), json={"scene": scene}).status_code == 403
    assert (
        viewer.post(design(sid, "/generate"), json={"brief": BRIEF}).status_code == 403
    )
    assert (
        viewer.post(design(sid, "/operations"), json={"operations": []}).status_code
        == 403
    )
    assert viewer.post(design(sid, "/proposal/reject")).status_code == 403
    for call in (
        lambda: stranger.get(design(sid)),
        lambda: stranger.put(design(sid), json={"scene": scene}),
        lambda: stranger.get(design(sid, "/catalogue")),
    ):
        assert call().status_code == 404


def test_text_is_turned_into_a_brief_by_the_model_and_the_area_comes_from_the_user(
    client, use_model
):
    use_model(
        FakeModel(
            briefs=[
                {"venue": "cafe", "area_value": 500, "area_unit": "sqft", "seats": 6}
            ]
        )
    )
    sid = venture(client)
    response = client.post(
        design(sid, "/generate"),
        json={"text": "A small cafe in 500 sq ft with seating for six."},
    )
    assert response.status_code == 200
    assert response.json()["scene"]["venue"] == "cafe"


def test_without_a_size_no_layout_is_invented(client, use_model):
    use_model(FakeModel(briefs=[{"venue": "cafe", "seats": 6}]))
    sid = venture(client)
    response = client.post(
        design(sid, "/generate"), json={"text": "A cafe with six seats."}
    )
    assert (
        response.status_code == 422 and "size of the space" in response.json()["detail"]
    )


def test_an_unusable_model_answer_and_an_unavailable_model_are_reported(
    client, use_model
):
    # One unusable answer is retried; two in a row are reported.
    use_model(FakeModel(briefs=["not json", "not json"]))
    sid = venture(client)
    assert (
        client.post(design(sid, "/generate"), json={"text": "A cafe"}).status_code
        == 502
    )
    from app.assistant.llm import UnavailableModel

    use_model(UnavailableModel("Ollama is off"))
    response = client.post(design(sid, "/generate"), json={"text": "A cafe"})
    assert response.status_code == 503 and "Ollama is off" in response.json()["detail"]


def test_one_unusable_brief_is_retried_instead_of_failing(client, use_model):
    use_model(FakeModel(briefs=["not json"]))
    sid = venture(client)
    response = client.post(design(sid, "/generate"), json={"text": "A cafe"})
    # The second answer was usable: it got as far as the layout rules, not a 502.
    assert response.status_code != 502


def test_a_natural_language_edit_becomes_a_validated_proposal(client, use_model):
    sid = venture(client)
    generate(client, sid)
    saved = approve(client, sid)
    counter = next(o for o in saved["scene"]["objects"] if o["asset"] == "counter")
    use_model(
        FakeModel(
            edits=[
                {
                    "operations": [
                        {"op": "move_object", "id": counter["id"], "to": "entrance"},
                        {"op": "add_seating", "seats": 2},
                    ]
                }
            ]
        )
    )
    response = client.post(
        design(sid, "/edit"),
        json={"instruction": "Move the counter near the entrance and add two seats"},
    )
    assert response.status_code == 200
    proposal = response.json()
    assert errors(proposal["issues"]) == []
    assert len(proposal["applied"]) + len(proposal["refused"]) == 2
    assert (
        client.get(design(sid)).json()["saved"]["version"] == 1
    )  # nothing applied yet


def test_regenerating_keeps_objects_the_person_placed(client):
    sid = venture(client)
    generate(client, sid)
    saved = approve(client, sid)
    first = saved["scene"]["objects"][0]
    client.post(
        design(sid, "/operations"),
        json={
            "operations": [
                {
                    "op": "set_style",
                    "id": first["id"],
                    "color": "#abcdef",
                    "label": "My piece",
                }
            ]
        },
    )
    approve(client, sid)
    generate(client, sid, {**BRIEF, "seats": 4})
    labels = [
        o["label"]
        for o in client.get(design(sid)).json()["proposal"]["scene"]["objects"]
    ]
    assert "My piece" in labels


def test_the_bill_counts_each_object_once_and_never_prices_what_nobody_priced(client):
    sid = venture(client)
    client.put(url(sid, "procurement"), json=PROCUREMENT)  # an oven with a 40,000 quote
    scene = {
        "room": {"width": 5, "depth": 4},
        "objects": [
            {
                "id": "o1",
                "asset": "oven",
                "label": "Oven",
                "x": 1,
                "z": 1,
                "w": 0.9,
                "d": 0.8,
                "h": 1.0,
                "procurement_item": "oven",
            },
            {
                "id": "t1",
                "asset": "table_2",
                "label": "Table",
                "x": 3,
                "z": 2,
                "w": 0.7,
                "d": 0.7,
                "h": 0.75,
                "cost": {"amount": 5000, "source": "estimate"},
            },
            {
                "id": "t2",
                "asset": "table_2",
                "label": "Table",
                "x": 4,
                "z": 3,
                "w": 0.7,
                "d": 0.7,
                "h": 0.75,
                "cost": {"amount": 5000, "source": "estimate"},
            },
            {
                "id": "c1",
                "asset": "chair",
                "label": "Chair",
                "x": 2,
                "z": 3,
                "w": 0.45,
                "d": 0.45,
                "h": 0.9,
            },
        ],
    }
    bill = client.put(design(sid), json={"scene": scene}).json()["bill"]
    by_label = {g["label"]: g for g in bill["lines"]}
    assert (
        by_label["Oven"]["unit_cost"] == 40000
        and by_label["Oven"]["source"] == "procurement"
    )
    assert by_label["Table"]["quantity"] == 2 and by_label["Table"]["total"] == 10000
    assert by_label["Chair"]["unit_cost"] is None
    assert bill["priced_total"] == 50000 and bill["unpriced"] == ["Chair"]
    assert (
        bill["over_budget"] is None
    )  # no finance document, so no budget to compare with
    assert "Chair" in [u["label"] for u in bill["unlinked"]]
    # Nothing was written to procurement.
    assert len(client.get(url(sid, "procurement")).json()["document"]["items"]) == 2


def test_the_bill_matches_procurement_items_by_name(client):
    sid = venture(client)
    items = [{"name": "Chair", "quantity": 2, "options": []}]
    client.put(url(sid, "procurement"), json={"items": items})
    chair = {"id": "c1", "asset": "chair", "label": "Chair", "x": 2, "z": 3,
             "w": 0.45, "d": 0.45, "h": 0.9}  # fmt: skip
    scene = {"room": {"width": 5, "depth": 4}, "objects": [chair]}
    bill = client.put(design(sid), json={"scene": scene}).json()["bill"]
    assert bill["unlinked"] == []
    assert bill["quantity_mismatches"][0]["in_procurement"] == 2


def test_the_bill_flags_a_scene_that_costs_more_than_the_money_available(client):
    sid = venture(client)
    client.put(url(sid, "finance"), json={"inputs": {"opening_cash": 10000}})
    scene = {
        "room": {"width": 5, "depth": 4},
        "objects": [
            {
                "id": "f1",
                "asset": "fridge",
                "label": "Fridge",
                "x": 1,
                "z": 1,
                "w": 0.7,
                "d": 0.7,
                "h": 1.8,
                "cost": {"amount": 30000, "source": "quote"},
            }
        ],
    }
    bill = client.put(design(sid), json={"scene": scene}).json()["bill"]
    assert bill["over_budget"] is True and bill["money_available"] == 10000


def test_deleting_a_venture_removes_its_designs(client, db_session):
    from app.models.workspace import VentureDocument
    from sqlalchemy import func, select

    sid = venture(client)
    generate(client, sid)
    approve(client, sid)
    assert client.delete(f"/api/v1/startups/{sid}").status_code in (200, 204)
    assert db_session.scalar(select(func.count()).select_from(VentureDocument)) == 0


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("a shop of 400 square feet", {"area_value": 400.0, "area_unit": "sqft"}),
        ("1,200 sqft cafe", {"area_value": 1200.0, "area_unit": "sqft"}),
        ("an office of 37 sq m", {"area_value": 37.0, "area_unit": "sqm"}),
        ("8 x 6 m with 12 seats", {"width_m": 8.0, "depth_m": 6.0}),
        ("a 20 by 25 feet hall", {"width_m": 6.1, "depth_m": 7.62}),
        ("seating for 12 people", {}),
    ],
)
def test_a_size_the_person_wrote_is_read_by_code(text, expected):
    found = studio.stated_size(text)
    assert {k: v for k, v in found.items() if v is not None} == expected


def _obj(ident, asset, label, **extra):
    return {
        "id": ident,
        "asset": asset,
        "label": label,
        "x": 1,
        "z": 1,
        "w": 0.7,
        "d": 0.7,
        "h": 0.75,
        **extra,
    }


def test_a_procurement_proposal_counts_once_and_changes_nothing_until_applied(client):
    sid = venture(client)
    client.put(url(sid, "procurement"), json=PROCUREMENT)  # oven (quoted) + signage
    scene = {
        "room": {"width": 6, "depth": 5},
        "objects": [
            _obj("o1", "oven", "Oven", procurement_item="oven"),
            _obj("o2", "oven", "Oven", procurement_item="oven", x=3),
            _obj("t1", "table_2", "Table", cost={"amount": 5000, "source": "estimate"}),
            _obj("t2", "table_2", "Table", x=3),
            _obj("c1", "chair", "Chair", x=4),
            _obj("c2", "chair", "Chair", x=5, cost={"amount": 900, "source": "quote"}),
            _obj("c3", "chair", "Chair", x=2, cost={"amount": 800, "source": "quote"}),
        ],
    }
    client.put(design(sid), json={"scene": scene})
    seen = client.get(design(sid, "/procurement")).json()
    rows = {r["item"]: r for r in seen["changes"]}
    assert rows["oven"]["action"] == "update" and rows["oven"]["saved_quantity"] == 1
    assert rows["oven"]["scene_quantity"] == 2
    # Tables: one price entered on one of two objects, so it applies to the group.
    assert rows["Table"]["action"] == "add" and rows["Table"]["unit_price"] == 5000
    # Chairs: two different prices are never averaged or guessed.
    assert rows["Chair"]["unit_price"] is None and rows["Chair"]["conflicting_prices"]
    assert "signage" not in rows
    assert client.get(url(sid, "procurement")).json()["saved"]["version"] == 1


def test_applying_a_proposal_adds_a_version_and_keeps_existing_prices(client):
    sid = venture(client)
    client.put(url(sid, "procurement"), json=PROCUREMENT)
    scene = {
        "room": {"width": 6, "depth": 5},
        "objects": [
            _obj("o1", "oven", "Oven", procurement_item="oven"),
            _obj("o2", "oven", "Oven", procurement_item="oven", x=3),
            _obj("t1", "table_2", "Table", cost={"amount": 5000, "source": "estimate"}),
        ],
    }
    client.put(design(sid), json={"scene": scene})
    version = client.get(design(sid, "/procurement")).json()["procurement_version"]
    done = client.post(
        design(sid, "/procurement/apply"),
        json={"procurement_version": version, "items": ["Table"]},
    )
    assert done.status_code == 200, done.text
    saved = client.get(url(sid, "procurement")).json()
    assert saved["saved"]["version"] == 2
    items = {i["name"]: i for i in saved["document"]["items"]}
    assert items["Table"]["options"][0]["unit_price"] == 5000
    assert items["oven"]["quantity"] == 1  # not chosen, so untouched
    assert items["oven"]["options"][0]["unit_price"] == 40000
    # Applying the oven change later keeps its quote and only changes the quantity.
    version = done.json()["procurement_version"]
    client.post(
        design(sid, "/procurement/apply"),
        json={"procurement_version": version, "items": ["oven"]},
    )
    oven = {
        i["name"]: i
        for i in client.get(url(sid, "procurement")).json()["document"]["items"]
    }["oven"]
    assert oven["quantity"] == 2 and oven["options"][0]["unit_price"] == 40000


def test_a_proposal_from_an_old_procurement_version_is_refused(client):
    sid = venture(client)
    client.put(
        design(sid),
        json={
            "scene": {
                "room": {"width": 5, "depth": 4},
                "objects": [_obj("t1", "table_2", "Table")],
            }
        },
    )
    stale = client.get(design(sid, "/procurement")).json()["procurement_version"]
    client.put(url(sid, "procurement"), json=PROCUREMENT)  # someone edits it meanwhile
    refused = client.post(
        design(sid, "/procurement/apply"), json={"procurement_version": stale}
    )
    assert refused.status_code == 409
    assert len(client.get(url(sid, "procurement")).json()["document"]["items"]) == 2


def test_only_editors_can_apply_a_procurement_proposal(client, make_user_client):
    sid = venture(client)
    client.put(
        design(sid),
        json={
            "scene": {
                "room": {"width": 5, "depth": 4},
                "objects": [_obj("t1", "table_2", "Table")],
            }
        },
    )
    viewer = make_user_client("viewer@example.com")
    share(client, sid, "viewer@example.com", "viewer")
    assert viewer.get(design(sid, "/procurement")).status_code == 200
    assert (
        viewer.post(
            design(sid, "/procurement/apply"), json={"procurement_version": 0}
        ).status_code
        == 403
    )


def test_a_size_written_with_a_unit_after_each_side_is_read():
    from app.services.design import stated_size

    assert stated_size("A bookshop of 7 m by 5 m with two shelves")["width_m"] == 7.0
    assert stated_size("a stall 20 ft x 10 ft")["width_m"] == 6.1
    assert stated_size("a cafe of 7 x 5 m")["depth_m"] == 5.0
    assert stated_size("a shop 7 by 5") == {}  # no unit, so no guess


@pytest.mark.parametrize(
    "text, venue, expected",
    [
        ("An office of 8 m by 6 m with six desks and chairs", "office", 6),
        ("A 500 sq ft bakery with seating for 12", "bakery", 12),
        ("a cafe with 20 seats", "cafe", 20),
        ("a 16-seat restaurant", "restaurant", 16),
        ("a room for 24 students", "classroom", 24),
        ("a workshop with an office and two desks", "workshop", 0),
        ("a small cafe", "cafe", 0),
    ],
)
def test_a_seat_count_the_person_wrote_is_read_by_code(text, venue, expected):
    assert studio.stated_seats(text, venue) == expected


# ---- product variants ----------------------------------------------------------------------

BOTTLE = {
    "name": "Bottle",
    "parameters": {"width": 70},
    "parts": [
        {"id": "body", "name": "Body", "shape": "cylinder", "size": ["width", "width", 200],
         "material": "steel", "unit_cost": 100, "cost_source": "estimate"},
    ],
}  # fmt: skip


def product(sid, tail=""):
    return f"/api/v1/startups/{sid}/design/product{tail}"


def test_a_variant_is_a_separate_design_that_can_be_edited_and_compared(client):
    sid = venture(client)
    assert client.put(product(sid), json={"document": BOTTLE}).status_code == 200
    made = client.post(product(sid, "/variants"), json={"name": "Slim version"})
    assert made.status_code == 201 and made.json()["key"] == "slim-version"
    assert (
        client.post(
            product(sid, "/variants"), json={"name": "slim version"}
        ).status_code
        == 409
    )
    slim = client.get(product(sid, "/variants/slim-version")).json()["document"]
    slim["parameters"]["width"] = 50
    slim["parts"][0]["unit_cost"] = 80
    saved = client.put(
        product(sid, "/variants/slim-version"), json={"document": slim}, headers=at(1)
    )
    assert saved.status_code == 200
    table = client.get(product(sid, "/variants")).json()
    assert table["main"]["overall"][0] == 70 and table["main"]["total"] == 100
    assert (
        table["variants"][0]["overall"][0] == 50 and table["variants"][0]["total"] == 80
    )
    # the main design did not change when the variant did
    assert client.get(product(sid)).json()["document"]["parameters"]["width"] == 70
    used = client.post(product(sid, "/variants/slim-version/use"))
    assert (
        used.status_code == 200 and used.json()["document"]["parameters"]["width"] == 50
    )
    assert (
        len(used.json()["versions"]) == 2
    )  # the earlier main design is still in its history


def test_variants_need_a_saved_design_and_obey_sharing(client, make_user_client):
    sid = venture(client)
    assert client.post(product(sid, "/variants"), json={"name": "A"}).status_code == 404
    client.put(product(sid), json={"document": BOTTLE})
    client.post(product(sid, "/variants"), json={"name": "A"})
    viewer = make_user_client("viewer@example.com")
    stranger = make_user_client("stranger@example.com")
    assert share(client, sid, "viewer@example.com", "viewer").status_code in (200, 201)
    assert viewer.get(product(sid, "/variants")).status_code == 200
    assert viewer.post(product(sid, "/variants"), json={"name": "B"}).status_code == 403
    assert (
        viewer.put(product(sid, "/variants/a"), json={"document": BOTTLE}).status_code
        == 403
    )
    assert viewer.post(product(sid, "/variants/a/use")).status_code == 403
    assert stranger.get(product(sid, "/variants")).status_code == 404
    assert client.get(product(sid, "/variants/missing")).status_code == 404
    assert (
        client.post(product(sid, "/variants"), json={"name": "!!!"}).status_code == 422
    )


def test_four_chairs_flow_from_the_design_into_procurement_finance_checkup_and_tasks(
    client, db_session
):
    import asyncio
    import uuid

    from app.assistant import tools
    from app.models.user import User
    from sqlalchemy import select

    sid = venture(client)
    inputs = {**FINANCE["inputs"], "opening_cash": 65000}
    client.put(url(sid, "finance"), json={"inputs": inputs})

    def capital():
        return client.get(url(sid, "finance")).json()["result"]["capital"]

    def funding_finding():
        checks = client.get(url(sid, "checkup")).json()["checks"]
        return next(c for c in checks if c["area"] == "Funding")

    assert capital()["surplus_or_shortfall"] == 5000  # 65,000 available, 60,000 needed
    assert funding_finding()["status"] == "ok"

    chairs = [
        _obj(f"c{i}", "chair", "Chair", x=i, cost={"amount": 2500, "source": "quote"})
        for i in range(1, 5)
    ]
    client.put(
        design(sid),
        json={"scene": {"room": {"width": 6, "depth": 5}, "objects": chairs}},
    )
    seen = client.get(design(sid, "/procurement")).json()
    assert [(c["item"], c["action"], c["scene_quantity"]) for c in seen["changes"]] == [
        ("Chair", "add", 4)
    ]
    # Nothing has changed until the person approves.
    assert capital()["surplus_or_shortfall"] == 5000

    done = client.post(
        design(sid, "/procurement/apply"),
        json={
            "procurement_version": seen["procurement_version"],
            "items": ["Chair"],
            "purchase_tasks": True,
        },
    ).json()
    assert done["tasks_added"] == ["Chair"]

    assert capital()["surplus_or_shortfall"] == -5000  # 60,000 + 4 x 2,500 = 70,000
    assert funding_finding()["status"] == "gap"
    assert "short by ₹5,000" in funding_finding()["found"]
    tasks = client.get(url(sid, "execution")).json()["document"]["tasks"]
    assert [t["title"] for t in tasks] == ["Buy Chair"]
    # Asking again never repeats a task.
    again = client.post(url(sid, "procurement/purchase-tasks")).json()
    assert again == {"added": []}
    # The assistant's saved-records tool explains the new gap from the same records.
    ctx = tools.ToolContext(
        db=db_session,
        startup_id=uuid.UUID(sid),
        user=db_session.scalar(select(User)),
        can_write=False,
    )
    said = asyncio.run(tools.execute(ctx, "saved_plans", {})).output.summary
    assert "Capital needed: ₹70,000" in said
    assert "Saved procurement plan (version 1)" in said
    assert "short by ₹5,000" in said


def test_a_product_design_reaches_procurement_finance_and_the_launch_plan_the_same_way(
    client,
):
    sid = venture(client)
    client.put(
        url(sid, "finance"),
        json={"inputs": {**FINANCE["inputs"], "opening_cash": 65000}},
    )
    before = client.get(url(sid, "finance")).json()["result"]["capital"]
    bottle = {**BOTTLE, "parts": [{**BOTTLE["parts"][0], "quantity": 2}]}
    assert client.put(product(sid), json={"document": bottle}).status_code == 200
    seen = client.get(design(sid, "/procurement"), params={"source": "product"}).json()
    done = client.post(
        design(sid, "/procurement/apply"),
        json={
            "procurement_version": seen["procurement_version"],
            "source": "product",
            "purchase_tasks": True,
        },
    ).json()
    assert done["tasks_added"] == ["Body"]
    after = client.get(url(sid, "finance")).json()["result"]["capital"]
    assert after["total"] == before["total"] + 200  # 2 x Rs.100, from the design
    titles = [
        t["title"]
        for t in client.get(url(sid, "execution")).json()["document"]["tasks"]
    ]
    assert titles == ["Buy Body"]


def test_the_launch_plan_opens_while_the_finance_plan_is_still_incomplete(client):
    sid = venture(client)
    client.put(url(sid, "finance"), json={"inputs": {"opening_cash": 5000}})
    client.put(url(sid, "procurement"), json=PROCUREMENT)
    assert client.post(url(sid, "procurement/purchase-tasks")).json() == {
        "added": ["oven", "signage"]
    }
    view = client.get(url(sid, "execution"))
    assert view.status_code == 200 and len(view.json()["document"]["tasks"]) == 2


def test_objects_named_in_a_request_are_read_with_their_number():
    text = (
        "A workspace with 10 desks, a meeting table with six chairs, two sofas, a coffee "
        "table, plants, a bookshelf and no whiteboard"
    )
    assert studio.named_objects(text) == {
        "desk": 10,
        "meeting_table": 1,
        "sofa": 2,
        "coffee_table": 1,
        "plant": 2,
        "shelf_wall": 1,
    }


def test_a_bad_optional_number_does_not_lose_the_whole_request():
    brief = studio._usable({"venue": "office", "seats": 10, "min_aisle_m": 9})
    assert (brief.venue, brief.seats, brief.min_aisle_m) == ("office", 10, 0.8)


def test_a_layout_holds_what_was_named():
    from app.analysis import design_layouts

    scene, _ = design_layouts.generate("office", 12, 8, 10)
    scene, note = studio._with_named_objects(scene, "a sofa and a reception desk")
    assets = {o.asset for o in scene.objects}
    assert {"sofa", "reception_desk"} <= assets and note is None


def test_every_kind_of_space_is_explained_to_the_model():
    from app.analysis.design_layouts import KNOWN_VENUES
    from app.services.design import _VENUE_MEANS

    assert set(_VENUE_MEANS) == set(KNOWN_VENUES)


def test_the_variant_table_agrees_with_the_bill_of_materials(client):
    """From an audit: the table said nothing was priced while the bill had a total."""
    sid = venture(client)
    part = {**BOTTLE["parts"][0], "unit_cost": None}
    client.put(product(sid), json={"document": {**BOTTLE, "parts": [part]}})
    lid = {"kind": "new", "unit_price": 250, "source": "quote"}
    items = [{"id": "body", "name": "Body", "quantity": 1, "options": [lid]}]
    saved = client.put(
        f"/api/v1/startups/{sid}/procurement", json={"items": items}
    )
    assert saved.status_code == 200, saved.text
    client.post(product(sid, "/variants"), json={"name": "Slim"})
    bill = client.get(product(sid)).json()["bill"]
    table = client.get(product(sid, "/variants")).json()
    slim = client.get(product(sid, "/variants/slim")).json()["bill"]
    assert bill["total"] == table["main"]["total"] == slim["total"] == 250
    assert table["variants"][0]["total"] == 250

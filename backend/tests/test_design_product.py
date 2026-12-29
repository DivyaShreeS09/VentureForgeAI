import json
import math
import pathlib

import pytest
from app.analysis import design_product as dp


def spec(name, shape="box", size=(100, 100, 10), to=None, side="top", **more):
    """One proposed part as the model writes it."""
    width, depth, height = size
    return {
        "name": name, "shape": shape, "width": width, "depth": depth, "height": height,
        "bottom_diameter": None, "axis": "upright", "material": "wood", "attached_to": to,
        "side": side, "placement": "center", "count": 1, "tilt_forward": 0,
        "tilt_sideways": 0, "joint": "screwed", **more,
    }  # fmt: skip


def brief(*parts, **more):
    return {
        "names_a_physical_object": True, "name": "Thing", "stated_width": None,
        "stated_depth": None, "stated_height": None, "parts": list(parts), "question": "",
        **more,
    }  # fmt: skip


def build(*parts, **more):
    return dp.starter(dp.Brief.model_validate(brief(*parts, **more)))


STOOL = (
    spec("Seat", "cylinder", (300, 300, 30)),
    spec("Leg", "cylinder", (30, 30, 420), "Seat", "bottom", placement="corners"),
)
LAMP = (
    spec("Base", "cylinder", (160, 160, 20)),
    spec("Stem", "cylinder", (15, 15, 300), "Base"),
    spec("Arm", "cylinder", (12, 12, 200), "Stem", tilt_sideways=60),
    spec("Shade", "cylinder", (60, 60, 110), "Arm", bottom_diameter=150),
)
CABINET = (
    spec("Body", size=(800, 400, 1800)),
    spec(
        "Door",
        size=(390, 18, 1750),
        to="Body",
        side="front",
        placement="left_and_right",
    ),
    spec("Handle", size=(12, 20, 150), to="Door", side="front"),
    spec(
        "Shelf",
        size=(760, 360, 18),
        to="Body",
        side="inside",
        placement="stack",
        count=3,
    ),
)


def stool():
    return build(*STOOL)


def test_expressions_use_parameters_and_nothing_else():
    assert dp.evaluate("width - 2 * wall", {"width": 100, "wall": 3}) == 94
    assert dp.evaluate(12, {}) == 12
    for bad in ("__import__('os')", "width ** 2", "unknown + 1", "1 / 0", "a.b"):
        with pytest.raises(ValueError):
            dp.evaluate(bad, {"width": 1})


def test_resizing_a_part_keeps_what_is_mated_to_it_in_contact():
    lamp = build(*LAMP)
    before = dp.absolute_positions(lamp)
    stem = next(p for p in lamp.parts if p.name == "Stem")
    taller = dp.apply_operations(
        lamp, [{"op": "update_part", "id": stem.id, "size": [15, 15, 400]}]
    ).document
    after = dp.absolute_positions(taller)
    shade = next(p.id for p in lamp.parts if p.name == "Shade")
    assert after[shade][1] - before[shade][1] == pytest.approx(100)
    assert not [i for i in dp.check(taller) if i.code == "loose"]


def test_a_parameter_resizes_every_part_that_uses_it():
    cabinet = build(*CABINET)
    assert cabinet.parameters == {"width": 800, "depth": 400, "height": 1800}
    out = dp.apply_operations(
        cabinet, [{"op": "set_parameter", "name": "width", "value": 600}]
    ).document
    assert dp.overall(out)[0] == 760  # the shelves keep their own width
    assert dp.sizes(out, out.parts[0])[0] == 600


def test_tilted_parts_meet_end_to_end():
    lamp = build(*LAMP)
    pos = dp.absolute_positions(lamp)
    # Stem top is at 10 + 300; half the 200 mm arm leans 60 degrees to the right.
    assert pos["part-3"] == pytest.approx([100 * 0.8660254, 310 + 50, 0], abs=1e-3)
    assert pos["part-4"] == pytest.approx(
        [200 * 0.8660254, 310 + 100 + 55, 0], abs=1e-3
    )


def test_patterns_repeat_and_children_follow_every_copy():
    names = [p.name for p in build(*CABINET).parts]
    assert names.count("Door") == 2 and names.count("Handle") == 2
    assert names.count("Shelf") == 3
    lines = {r["name"]: r for r in dp.bill(stool())["lines"]}
    assert lines["Leg"]["quantity"] == 4


def test_a_wheel_lies_on_its_axle():
    cart = build(
        spec("Body", size=(80, 180, 40)),
        spec("Wheel", "cylinder", (30, 30, 12), "Body", "left", axis="left_right"),
    )
    low, high = dp.bounds(cart)["part-2"][0]
    assert (low, high) == (-52, -40)
    assert dp.bounds(cart)["part-2"][1] == (-15, 15)


def test_stated_sizes_are_met_but_only_when_the_person_wrote_them():
    sizes = {"stated_height": 450.0, "stated_width": 999.0}
    asked = dp.Brief.model_validate(brief(*LAMP, **sizes))
    kept = dp.keep_stated_sizes(asked, "A desk lamp about 45 cm tall")
    assert (kept.stated_height, kept.stated_width) == (450, None)
    assert dp.overall(dp.starter(kept))[2] == pytest.approx(450, rel=0.02)


def test_the_word_none_for_the_main_body_means_no_parent():
    for word in ("none", "None", "n/a", " null "):
        product = build(spec("Base", to=word), spec("Leg", to="Base", side="bottom"))
        assert [p.parent for p in product.parts if p.name == "Base"] == [None]
        assert not any(i.code == "placement_assumed" for i in dp.check(product))


def test_a_base_that_rests_on_something_outside_the_product_is_still_the_base():
    # "attached to the table": nothing else in the product is called that, so it is the base.
    product = build(spec("Base", to="table"), spec("Body", to="Base"))
    assert [p.parent for p in product.parts if p.name == "Base"] == [None]
    assert not any(i.code == "placement_assumed" for i in dp.check(product))


def test_an_unclear_request_gets_a_question_not_a_substitute():
    with pytest.raises(ValueError, match="What is it for"):
        build(names_a_physical_object=False, question="What is it for?")
    with pytest.raises(ValueError, match="Say what the product is"):
        build()
    # A part whose parent does not exist is mated to the main body, never left floating.
    product = build(spec("Base"), spec("Arm", to="Pole"))
    arm = next(p for p in product.parts if p.name.startswith("Arm"))
    assert arm.parent is not None and arm.placement_assumed
    # It is never silent: the design says the choice was made by code, and the check clears
    # once a person picks the parent.
    assert any(i.code == "placement_assumed" for i in dp.check(product))
    moved = dp.apply_operations(
        product, [{"op": "reparent", "id": arm.id, "parent": arm.parent}]
    ).document
    assert not any(i.code == "placement_assumed" for i in dp.check(moved))
    # Without any part to mate to, there is nothing to build from.
    with pytest.raises(ValueError, match="Say what the product is"):
        build(names_a_physical_object=True, parts=[])


def test_a_part_that_touches_nothing_is_pointed_out():
    floating = {"op": "add_part", "name": "Moon", "at": [0, 900, 0], "size": [9, 9, 9]}
    out = dp.apply_operations(stool(), [floating]).document
    assert [i.message for i in dp.check(out) if i.code == "loose"] == [
        "Moon does not touch any other part."
    ]
    assert not [i for i in dp.check(stool()) if i.code in ("loose", "step_gap")]


def test_bill_never_guesses_a_price_and_separates_quotes_from_estimates():
    p = stool()
    out = dp.apply_operations(
        p,
        [
            {"op": "set_cost", "id": "part-2", "unit_cost": 50, "source": "quote"},
            {"op": "set_cost", "id": "part-1", "unit_cost": 200, "source": "estimate"},
        ],
    ).document
    b = dp.bill(out)
    assert b["total"] == 200 + 50 * 1 and b["missing"] == 1 and b["estimated"] == 1
    legs = sorted(
        (r for r in b["lines"] if r["name"] == "Leg"), key=lambda r: r["quantity"]
    )
    assert [(r["quantity"], r["total"]) for r in legs] == [(1, 50), (3, None)]


def test_bad_operations_are_refused_with_reasons():
    out = dp.apply_operations(
        stool(),
        [
            {"op": "update_part", "id": "part-1", "size": ["nonsense", 10, 10]},
            {"op": "reparent", "id": "part-2", "parent": "part-2"},
            {"op": "remove_part", "id": "ghost"},
            {"op": "exec", "code": "x"},
            {
                "op": "add_part",
                "name": "Brace",
                "parent": "part-1",
                "size": [10, 10, 100],
            },
        ],
    )
    assert len(out.refused) == 4 and out.applied == ["Added Brace."]


def test_removing_a_part_moves_its_children_up():
    out = dp.apply_operations(stool(), [{"op": "remove_part", "id": "part-1"}]).document
    assert all(p.parent is None for p in out.parts)


def test_typed_offsets_still_accumulate_down_the_hierarchy():
    parts = [
        dp.Part(id="a", name="A", at=[0, 10, 0]),
        dp.Part(id="b", name="B", parent="a", at=[0, 60, 5]),
    ]
    assert dp.absolute_positions(dp.Product(parts=parts))["b"] == [0, 70, 5]


def test_the_browser_draws_the_same_assemblies():
    """The frontend checks its own sums against this file; keep it in step."""
    cases = json.loads(
        (
            pathlib.Path(__file__).parents[2]
            / "frontend/tests/design/product-cases.json"
        ).read_text(encoding="utf-8")
    )
    for case in cases:
        product = dp.Product.model_validate(case["product"])
        found = dp.absolute_positions(product)
        for part_id, expected in case["positions"].items():
            assert found[part_id] == pytest.approx(expected, abs=1e-3)
        assert dp.overall(product) == pytest.approx(case["overall"], abs=1e-3)


def test_a_shade_drawn_as_a_cone_becomes_a_truncated_cylinder():
    product = build(
        spec("base", "cylinder", (160, 160, 20)),
        spec("lamp shade", "cone", (150, 150, 110), to="base"),
        spec("tip", "cone", (40, 40, 60), to="base"),
    )
    shade = next(p for p in product.parts if p.name == "lamp shade")
    tip = next(p for p in product.parts if p.name == "tip")
    assert shade.shape == "cylinder" and shade.size[0] < shade.size[1] == 150
    assert tip.shape == "cone"  # a pointed part stays pointed


def test_parts_named_onto_one_spot_are_given_their_own_places():
    """The model often puts every tier of a tower on top of the same post."""
    tiers = [spec(f"tier {n}", "tray", (300, 300, 90), "post") for n in range(3)]
    product = build(
        spec("base", "tray", (380, 380, 200)),
        spec("post", "cylinder", (60, 60, 900), "base"),
        spec("pump", "cylinder", (50, 50, 80), "base"),
        *tiers,
        spec("lamp", "ring", (300, 300, 25), "post", material="light"),
        stated_width=380,
        stated_height=1200,
    )
    at = {p.name: dp.absolute_positions(product)[p.id] for p in product.parts}
    heights = [at[f"tier {n}"][1] for n in range(3)]
    assert heights[0] + 90 < heights[1] and heights[1] + 90 < heights[2]
    assert at["lamp"][1] > heights[2] + 90
    assert at["pump"] != at["post"] and at["pump"][2] > 0
    assert dp.overall(product) == pytest.approx([380, 380, 1200], abs=2)
    assert {i.code for i in dp.check(product)} == {"no_cost"}


def test_parts_in_the_same_place_are_pointed_out():
    product = build(
        spec("board", size=(400, 400, 20)),
        spec("motor", size=(80, 80, 80), to="board"),
        spec("battery", size=(80, 80, 80), to="board"),
    )
    assert "overlap" not in {i.code for i in dp.check(product)}
    product.parts[2].slide = product.parts[1].slide
    assert "overlap" in {i.code for i in dp.check(product)}


def test_drawers_named_onto_one_face_go_one_above_another():
    drawers = [
        spec(f"drawer {n}", size=(580, 20, 240), to="body", side="front")
        for n in range(3)
    ]
    product = build(spec("body", size=(600, 400, 800)), *drawers)
    heights = [dp.absolute_positions(product)[p.id][1] for p in product.parts[1:]]
    assert heights[0] - heights[1] >= 240 and heights[1] - heights[2] >= 240
    assert "overlap" not in {i.code for i in dp.check(product)}


def test_stated_sizes_also_fit_a_product_with_parts_lying_down():
    product = build(
        spec("base", size=(300, 200, 40)),
        spec("roller", "cylinder", (50, 50, 280), "base", axis="left_right"),
        spec("centre_column", "cylinder", (40, 40, 500), "base", axis="front_back"),
        stated_width=600,
        stated_height=900,
    )
    assert product.parts[2].axis == "upright"
    assert dp.overall(product)[0] == pytest.approx(600, abs=2)
    assert dp.overall(product)[2] == pytest.approx(900, abs=2)


def test_pots_stand_around_the_post_that_runs_through_their_tray():
    product = build(
        spec("base", "tray", (380, 380, 200)),
        spec("post", "cylinder", (60, 60, 900), "base"),
        spec("tier", "tray", (340, 340, 110), "post", "inside", placement="stack", count=2),
        spec("pot", "tray", (200, 200, 140), "tier"),
        spec("herbs", "sphere", (180, 180, 120), "pot"),
    )  # fmt: skip
    pots = [p for p in product.parts if p.name == "pot"]
    herbs = [p for p in product.parts if p.name == "herbs"]
    assert len(pots) == 8 and len(herbs) == 8
    assert {h.parent for h in herbs} == {p.id for p in pots}
    at = dp.absolute_positions(product)
    post = next(p for p in product.parts if p.name == "post")
    for pot in pots:
        gap = abs(at[pot.id][0] - at[post.id][0]) + abs(at[pot.id][2] - at[post.id][2])
        assert gap > 60
    assert {i.code for i in dp.check(product)} == {"no_cost"}


def test_a_drawn_solar_bench_still_lacks_what_makes_it_work():
    product = dp.Product(
        name="Solar charging bench",
        parts=[
            dp.Part(id="p1", name="Seat"),
            dp.Part(id="p2", name="Lithium battery"),
        ],
        needs=[
            dp.Need(name="Battery", why="stores power"),
            dp.Need(name="USB outlets", why="charges phones"),
        ],
    )
    state = {n["name"]: n["state"] for n in dp.needs(product, ["Charge controllers"])}
    assert state["Battery"] == "modelled"  # said twice, listed once
    assert state["Charge controller"] == "on_list"
    assert state["Fuse or circuit protection"] == "missing"
    assert state["USB outlets"] == "missing"
    # Drawing a seat does not show that it carries anyone.
    assert state["Load strength"] == "to_test"


def test_a_plain_product_is_not_given_electrical_needs():
    names = {n["name"] for n in dp.needs(dp.Product(name="Water bottle"))}
    assert names == set()


def test_a_box_for_a_battery_is_not_a_battery():
    product = dp.Product(
        name="Solar lamp", parts=[dp.Part(id="p1", name="Battery box")]
    )
    states = {n["name"]: n["state"] for n in dp.needs(product)}
    assert states["Battery"] == "missing"


@pytest.mark.parametrize("wide", [None, 1200])
def test_one_roof_rests_on_all_its_posts_and_posts_stand_on_the_ground(wide):
    def part(name, size, to, side, placement):
        w, d, h = size
        return dp.AssemblyPart(
            name=name, shape="box", width=w, depth=d, height=h, bottom_diameter=None,
            axis="upright", material="steel", attached_to=to, side=side,
            placement=placement, count=1, tilt_forward=0, tilt_sideways=0, joint="fixed",
        )  # fmt: skip

    product = dp.starter(
        dp.Brief(
            names_a_physical_object=True, name="Shelter", question="",
            stated_width=wide, stated_depth=None, stated_height=None,
            parts=[
                part("bench base", (1800, 500, 450), None, "top", "center"),
                part("roof post", (60, 60, 2200), "bench base", "back", "corners"),
                part("solar roof", (1900, 900, 40), "roof post", "top", "center"),
            ],
        )
    )  # fmt: skip
    names = [p.name for p in product.parts]
    assert names.count("roof post") == 2 and names.count("solar roof") == 1
    boxes = {p.id: dp.bounds(product)[p.id] for p in product.parts}
    base, post, _, roof = (boxes[p.id] for p in product.parts)
    assert abs(base[1][0] - post[1][0]) < 1
    assert abs(sum(roof[0]) - sum(base[0])) < 2
    assert dp.overall(product)[0] == pytest.approx(wide or 1900, abs=2)
    assert not [i for i in dp.check(product) if i.code in ("overlap", "loose")]


def test_what_the_product_is_for_adds_needs_nobody_drew():
    bench = dp.Product(name="Solar bench")
    said = "Its solar roof charges a battery so people can charge a phone."
    plain = {n["name"] for n in dp.needs(bench)}
    full = {n["name"] for n in dp.needs(bench, purpose=said)}
    assert "Charging sockets" in full - plain


def test_a_test_is_done_not_bought():
    product = dp.Product(
        name="Bench",
        needs=[dp.Need(name="Load test", why="It holds", kind="component")],
    )
    state = {n["name"]: n["state"] for n in dp.needs(product)}
    assert state["Load test"] == "to_test"


@pytest.mark.parametrize("posts", [False, True])
def test_a_roof_over_a_seat_stands_on_posts_with_headroom(posts):
    def part(name, size, to, side, placement="center"):
        w, d, h = size
        return dp.AssemblyPart(
            name=name, shape="box", width=w, depth=d, height=h, bottom_diameter=None,
            axis="upright", material="steel", attached_to=to, side=side,
            placement=placement, count=1, tilt_forward=0, tilt_sideways=0, joint="fixed",
        )  # fmt: skip

    product = dp.starter(
        dp.Brief(
            names_a_physical_object=True, name="Bench", question="",
            stated_width=None, stated_depth=None, stated_height=None,
            parts=[
                part("bench base", (1800, 600, 450), None, "top"),
                part("seat", (1700, 500, 50), "bench base", "top"),
                *([part("roof support", (40, 40, 750), "bench base", "top", "corners")]
                  if posts else []),
                part("roof frame", (1800, 800, 20),
                     "roof support" if posts else "bench base", "top" if posts else "back"),
                part("solar panel", (1700, 800, 10), "roof frame", "top"),
            ],
        )
    )  # fmt: skip
    boxes = dp.bounds(product)
    named = {p.name: boxes[p.id] for p in product.parts}
    assert sum(p.name.lower() == "roof support" for p in product.parts) == 4
    assert named["roof frame"][1][0] - named["seat"][1][1] > 1400
    assert named["solar panel"][1][0] >= named["roof frame"][1][1] - 1
    assert not [i for i in dp.check(product) if i.code in ("overlap", "loose")]


@pytest.mark.parametrize(
    ("base", "held"), [("bench frame", "bottom"), ("bench base", "inside")]
)
def test_a_frame_stands_on_legs_with_the_battery_box_under_the_seat(base, held):
    def part(name, size, to, side, placement="center", tilt=0):
        w, d, h = size
        return dp.AssemblyPart(
            name=name, shape="box", width=w, depth=d, height=h, bottom_diameter=None,
            axis="upright", material="steel", attached_to=to, side=side,
            placement=placement, count=1, tilt_forward=tilt, tilt_sideways=0, joint="fixed",
        )  # fmt: skip

    product = dp.starter(
        dp.Brief(
            names_a_physical_object=True, name="Bench", question="",
            stated_width=None, stated_depth=None, stated_height=None,
            parts=[
                part(base, (1800, 500, 450), None, "top"),
                part("seat", (1800, 500, 40), base, "top"),
                part("battery box", (400, 300, 200), base, held),
                part("roof post", (60, 60, 2200), base, "back", "corners"),
                part("solar roof", (1700, 300, 30), "roof post", "top", tilt=10),
            ],
        )
    )  # fmt: skip
    boxes = dp.bounds(product)
    at = {p.name: boxes[p.id] for p in product.parts}
    floor = min(b[1][0] for b in boxes.values())
    legs = [boxes[p.id] for p in product.parts if p.name == "Leg"]
    assert len([p for p in product.parts if p.name == "solar roof"]) == 1
    assert [p.rotate for p in product.parts if p.name == "solar roof"] == [[0, 0, 0]]
    assert len(legs) == 4 and all(abs(b[1][0] - floor) < 1 for b in legs)
    assert at["battery box"][1][0] > floor + 100
    assert abs(at["roof post"][1][0] - floor) < 1
    assert abs(at["seat"][1][1] - floor - 490) < 1
    assert not [i for i in dp.check(product) if i.code in ("overlap", "loose")]


def test_a_rod_that_carries_something_is_not_a_wire():
    rod = dp.Part(id="part-1", name="armrest", shape="cylinder", size=[10, 10, 450])
    socket = dp.Part(
        id="part-2", name="outlet", shape="box", size=[47, 30, 50], parent="part-1"
    )
    twin = rod.model_copy(deep=True, update={"id": "part-3"})
    dp._thicken_rods(dp.Product(name="Bench", parts=[rod, socket, twin]))
    assert rod.size == twin.size == [18, 18, 450]


def test_a_price_on_the_purchase_list_prices_the_part_and_what_is_inside():
    seat = dp.Part(
        id="part-1", name="Seat", shape="box", size=[400, 400, 40], quantity=2
    )
    product = dp.Product(name="Stool", parts=[seat])
    prices = {"seat": {"price": 900, "source": "quote"}}
    inside = [{"name": "Battery", "quantity": 1, "price": 2600, "source": "estimate"}]
    shown = dp.priced(product, prices)
    assert "no_cost" in [i.code for i in dp.check(product)]
    assert "no_cost" not in [i.code for i in dp.check(shown)]
    assert dp.bill(shown, inside)["total"] == 2 * 900 + 2600
    assert product.parts[0].unit_cost is None  # the saved design is not changed


def test_a_clay_product_is_drawn_in_clay_and_its_needs_are_found():
    box = spec("Outer box", material="steel")
    foot = spec("Foot", to="Outer box", side="bottom", material="steel")
    asked = dp.Brief.model_validate(brief(box, foot))

    def drawn(text: str) -> set[str]:
        return {p.material for p in dp.keep_stated(asked, text).parts}

    assert drawn("A clay box that keeps vegetables cool") == {"ceramic"}
    assert drawn("A box, cheaper than a plastic or wooden one") == {"steel"}
    product = dp.starter(dp.keep_stated(asked, "A clay box"))
    product.needs = [
        dp.Need(name=n, why="It works", kind="component")
        for n in ("Feet", "Clay material", "Lid")
    ]
    state = {n["name"]: n["state"] for n in dp.needs(product)}
    assert (state["Feet"], state["Clay material"]) == ("modelled", "modelled")
    assert state["Lid"] == "missing"


def test_a_water_filter_is_told_to_have_its_water_tested():
    """From an audit: a rainwater filter's "what it needs to work" was empty."""
    names = {n["name"] for n in dp.needs(dp.Product(name="Rainwater filter"))}
    assert {"Water quality", "Leaks", "Food-safe materials"} <= names
    lamp = {n["name"] for n in dp.needs(dp.Product(name="Desk lamp"))}
    assert not lamp & {"Water quality", "Food-safe materials"}


def _filter(**stated):
    return build(
        spec("tank", "cylinder", (300, 300, 300)),
        spec("upper", "cylinder", (300, 300, 300), "tank"),
        spec("tap", size=(30, 60, 30), to="tank", side="front"),
        **stated,
    )


def test_a_tap_on_a_round_body_does_not_shrink_the_body():
    product = _filter(stated_width=300, stated_depth=300, stated_height=600)
    out = dp.sticking_out(product)
    assert {p.name for p in product.parts if p.id in out} == {"tap"}
    assert dp.overall(product, out) == pytest.approx([300, 300, 600], abs=2)
    tap = next(p for p in product.parts if p.name == "tap")
    width, depth, height = dp.overall(product)
    assert (width, height) == pytest.approx((300, 600), abs=2)
    assert depth == pytest.approx(300 + dp.sizes(product, tap)[1], abs=2)


def test_a_stated_depth_that_can_include_the_tap_does():
    assert dp.overall(_filter(stated_depth=300))[1] == pytest.approx(300, abs=2)


def test_arms_on_a_post_count_towards_the_stated_size():
    product = build(
        spec("post", "cylinder", (60, 60, 1500)),
        spec("arm", size=(400, 40, 40), to="post", side="left"),
        spec("other arm", size=(400, 40, 40), to="post", side="right"),
        stated_width=900,
        stated_height=1600,
    )
    assert dp.sticking_out(product) == set()
    assert dp.overall(product) == pytest.approx([900, 63, 1600], abs=25)


@pytest.mark.parametrize("shape", ["cylinder", "tray", "cone", "ring", "sphere"])
@pytest.mark.parametrize("axis", ["upright", "left_right", "front_back"])
def test_bounds_hold_a_turned_round_part_exactly(shape, axis):
    """Measured against points on the surface the browser draws."""
    w, d, h = (100, 80, 30) if shape != "sphere" else (100, 100, 100)
    part = dp.Part(
        id="a", name="a", shape=shape, size=[w, d, h], axis=axis, rotate=[20, 35, 50]
    )
    top, bottom = {"cone": (0.3 * w, w), "ring": (w, w)}.get(shape, (w, d))
    points = []
    for n in range(0, 360, 2):
        c, s = math.cos(math.radians(n)), math.sin(math.radians(n))
        if shape == "ring":
            for m in range(0, 360, 5):
                r = (w - h) / 2 + h / 2 * math.cos(math.radians(m))
                points.append([r * c, h / 2 * math.sin(math.radians(m)), r * s])
        elif shape == "sphere":
            for m in range(-90, 91, 2):
                r = w / 2 * math.cos(math.radians(m))
                points.append([r * c, w / 2 * math.sin(math.radians(m)), r * s])
        else:
            points.append([top / 2 * c, h / 2, top / 2 * s])
            points.append([bottom / 2 * c, -h / 2, bottom / 2 * s])
    if shape != "sphere" and axis == "left_right":
        points = [[y, -x, z] for x, y, z in points]
    elif shape != "sphere" and axis == "front_back":
        points = [[x, -z, y] for x, y, z in points]
    turned = [dp._turn(p, part.rotate) for p in points]
    box = dp.bounds(dp.Product(parts=[part]))["a"]
    for k in range(3):
        assert box[k][0] == pytest.approx(min(p[k] for p in turned), abs=0.2)
        assert box[k][1] == pytest.approx(max(p[k] for p in turned), abs=0.2)


def test_an_oblong_tray_is_not_drawn_round():
    """From an audit: a 600 × 400 mm shoe tray became a 400 mm disc."""
    product = build(spec("Shoe tray", "tray", (600, 400, 60)))
    assert dp.overall(product) == [600, 400, 60]
    round_ = build(spec("Serving tray", "tray", (400, 400, 60)))
    assert round_.parts[0].shape == "tray"

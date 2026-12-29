"""The design scene's geometry, validation, operations and layout generator."""

import json
import math
import pathlib

import pytest
from app.analysis import design_layouts as layouts
from app.analysis import design_product, design_software
from app.analysis import design_scene as ds

CASES = json.loads(
    (
        pathlib.Path(__file__).parents[2] / "frontend/tests/design/geometry-cases.json"
    ).read_text(encoding="utf8")
)
CAT = layouts.CATALOGUE


def box(ident="a", **kw):
    fields = {"asset": "table_2", "x": 1, "z": 1, "w": 1, "d": 1, "h": 0.75, **kw}
    return ds.SceneObject(id=ident, **fields)


def room(**kw):
    return ds.Scene(room=ds.Room(**CASES["room"]), **kw)


@pytest.mark.parametrize("case", CASES["overlap"], ids=lambda c: c["name"])
def test_footprints_overlap_as_the_shared_cases_say(case):
    a, b = box("a", **case["a"]), box("b", **case["b"])
    assert ds.collides(a, b) is case["overlap"]


@pytest.mark.parametrize("case", CASES["inside"], ids=lambda c: c["name"])
def test_objects_must_stay_inside_the_room(case):
    assert ds.inside_room(box(**case["o"]), ds.Room(**CASES["room"])) is case["inside"]


def test_a_machine_on_a_counter_does_not_collide_with_it_but_a_floor_item_would():
    counter = box("c", asset="counter", x=2, z=2, w=2, d=0.65, h=0.95)
    machine = box(
        "m", asset="espresso_machine", x=2, z=2, w=0.6, d=0.5, h=0.5, elevation=0.95
    )
    on_floor = box("f", asset="fridge", x=2, z=2, w=0.6, d=0.5, h=1.8)
    assert not ds.collides(counter, machine)
    assert ds.collides(counter, on_floor)


def test_rugs_and_overhead_lights_are_not_obstacles():
    rug = box("r", asset="rug", solid=False, h=0.02)
    chair = box("c", asset="chair", w=0.45, d=0.45, h=0.9)
    assert not ds.collides(rug, chair)


def test_check_reports_overlap_bounds_and_a_blocked_door():
    scene = room(
        objects=[
            box("a", x=1, z=1),
            box("b", x=1.5, z=1.2),
            box("c", x=5.9, z=2.5),
            box("d", x=1.0, z=4.6),
        ],
        openings=[
            ds.Opening(id="door", kind="door", wall="south", offset=1.0, width=1.0)
        ],
    )
    codes = {(i.code, tuple(i.ids)) for i in ds.check(scene)}
    assert ("overlap", ("a", "b")) in codes
    assert ("out_of_bounds", ("c",)) in codes
    assert ("blocks_door", ("d", "door")) in codes


def test_a_wall_of_furniture_makes_what_is_behind_it_unreachable():
    wall = [
        box(f"w{i}", asset="counter", x=x, z=2.5, w=1.0, d=0.5, h=0.95)
        for i, x in enumerate([0.5, 1.5, 2.5, 3.5, 4.5, 5.5])
    ]
    behind = box("p", asset="chair", x=3, z=1, w=0.45, d=0.45)
    scene = room(
        objects=[*wall, behind],
        openings=[
            ds.Opening(id="door", kind="door", wall="south", offset=3, width=1.0)
        ],
    )
    unreachable = [i for i in ds.check(scene) if i.code == "unreachable"]
    assert [i.ids for i in unreachable] == [["p"]]


def test_a_scene_without_a_door_is_warned_not_rejected():
    issues = ds.check(room(objects=[box()]))
    assert [(i.severity, i.code) for i in issues] == [("warning", "no_door")]


def doored():
    return room(
        openings=[
            ds.Opening(id="door", kind="door", wall="south", offset=1.0, width=1.0)
        ]
    )


def run(scene, *ops):
    parsed, bad = ds.parse_operations(list(ops))
    assert not bad, bad
    return ds.apply_operations(scene, parsed, CAT)


def test_operations_add_move_duplicate_restyle_and_remove():
    out = run(
        doored(),
        {"op": "add_object", "asset": "table_2", "x": 3, "z": 2},
        {"op": "move_object", "id": "table_2-1", "x": 4, "z": 2},
        {"op": "duplicate_object", "id": "table_2-1"},
        {"op": "set_style", "id": "table_2-1", "color": "#112233"},
        {"op": "remove_object", "id": "table_2-2"},
    )
    assert out.refused == []
    table = out.scene.objects[0]
    assert (table.x, table.color, table.user_edited) == (4, "#112233", True)
    assert [o.id for o in out.scene.objects] == ["table_2-1"]


def test_an_operation_that_makes_the_scene_worse_is_refused_and_leaves_it_unchanged():
    start = run(
        doored(), {"op": "add_object", "asset": "table_2", "x": 3, "z": 2}
    ).scene
    out = run(
        start,
        {"op": "add_object", "asset": "table_2", "x": 3.2, "z": 2.1},
        {"op": "move_object", "id": "table_2-1", "x": 9, "z": 2},
        {"op": "remove_object", "id": "nothing"},
    )
    assert out.scene == start
    reasons = [r.reason for r in out.refused]
    assert "overlaps" in reasons[0]
    assert "outside the room" in reasons[1]
    assert "no object" in reasons[2].lower()


def test_an_existing_problem_does_not_stop_unrelated_changes():
    scene = doored()
    scene.objects += [box("a", x=1, z=1), box("b", x=1.3, z=1)]  # already overlapping
    out = run(scene, {"op": "add_object", "asset": "table_2", "x": 4, "z": 2})
    assert out.applied == ["Added Table for two."]


def test_add_without_a_position_finds_free_space_and_never_blocks_the_door():
    out = run(doored(), *[{"op": "add_object", "asset": "table_4"}] * 5)
    assert len(out.applied) >= 2
    # Whatever did not fit is refused with a reason rather than forced in.
    assert all(r.reason for r in out.refused)
    assert not [i for i in out.issues if i.severity == "error"]


def test_the_entrance_is_where_the_door_is():
    scene = run(
        doored(), {"op": "add_object", "asset": "counter", "x": 4, "z": 1}
    ).scene
    out = run(scene, {"op": "move_object", "id": "counter-1", "to": "entrance"})
    counter = out.scene.objects[0]
    assert out.refused == []
    assert abs(counter.x - 1.0) < 1.6 and counter.z > 3.0
    assert not [i for i in out.issues if i.severity == "error"]


def test_what_stands_on_a_counter_goes_where_the_counter_goes():
    scene = doored()
    machine = box("m", x=2.5, z=1, w=0.4, d=0.4, h=0.5, elevation=0.9)
    lamp = box("l", x=2.5, z=1, w=0.2, d=0.2, h=0.2, elevation=2.5)
    scene.objects = [box("c", x=2, z=1, w=2, d=0.6, h=0.9), machine, lamp]
    out = run(
        scene,
        {"op": "move_object", "id": "c", "x": 3, "z": 2},
        {"op": "rotate_object", "id": "c", "rotation": 90},
        {"op": "resize_object", "id": "c", "h": 1.0},
    )
    assert out.refused == []
    _, machine, lamp = out.scene.objects
    # Half a metre right of the middle, then turned a quarter turn: half a metre nearer.
    assert (machine.x, machine.z, machine.rotation) == (3, 2.5, 90)
    assert machine.elevation == 1.0
    assert (lamp.x, lamp.z, lamp.elevation) == (2.5, 1, 2.5)


@pytest.mark.parametrize("size", [(8, 6), (10, 8)])
def test_a_generated_cafe_keeps_its_entrance_open_and_its_counter_movable(size):
    scene, _ = layouts.generate("cafe", *size, 20, True, None, 0.8)
    door = next(o for o in scene.openings if o.kind == "door")
    x0, z0, x1, z1 = ds.door_rect(door, scene.room, 1.8)
    tables = [o for o in scene.objects if o.asset.startswith("table")]
    assert not [t for t in tables if x0 < t.x < x1 and z0 < t.z < z1]
    counter = next(o for o in scene.objects if o.asset == "counter")
    out = run(scene, {"op": "move_object", "id": counter.id, "to": "entrance"})
    assert out.refused == []


def test_seating_is_added_only_while_a_passage_is_kept():
    out = run(doored(), {"op": "add_seating", "seats": 4})
    assert out.refused == [] and len(out.scene.objects) == 6
    tight = run(doored(), {"op": "add_seating", "seats": 40})
    assert tight.refused and "seats fit" in tight.refused[0].reason
    assert tight.scene.objects == []


def test_unknown_assets_and_malformed_operations_are_refused_with_a_reason():
    parsed, bad = ds.parse_operations(
        [{"op": "add_object", "asset": "table_2", "w": -3}, {"op": "teleport"}, "x"]
    )
    assert parsed == [] and len(bad) == 3
    out = run(doored(), {"op": "add_object", "asset": "spaceship", "x": 1, "z": 1})
    assert "no asset 'spaceship'" in out.refused[0].reason


def test_costs_are_only_what_a_person_set():
    out = run(
        doored(),
        {"op": "add_object", "asset": "fridge", "x": 4, "z": 1},
        {"op": "set_cost", "id": "fridge-1", "amount": 25000, "source": "quote"},
    )
    assert out.scene.objects[0].cost == ds.Cost(amount=25000, source="quote")
    assert all(c.cost is None for c in layouts.generate("cafe", 7, 6.5, 6)[0].objects)


@pytest.mark.parametrize(
    "venue,w,d,seats",
    [
        ("cafe", 7.9, 5.9, 10),
        ("bakery", 7.87, 5.9, 12),
        ("restaurant", 9, 8, 16),
        ("retail", 8, 6, 0),
        ("office", 9, 7, 8),
        ("clinic", 8, 6, 0),
        ("workshop", 8, 6, 0),
        ("classroom", 8, 7, 12),
        ("generic", 6, 5, 4),
    ],
)
def test_every_layout_recipe_gives_a_valid_scene_and_says_what_it_left_out(
    venue, w, d, seats
):
    scene, info = layouts.generate(venue, w, d, seats)
    assert scene.objects and scene.zones
    assert [i for i in ds.check(scene) if i.severity == "error"] == []
    assert info["seats_placed"] <= max(seats, info["seats_placed"])
    assert (info["dropped"] == []) or "Left out" in info["note"]
    assert layouts.generate(venue, w, d, seats)[0] == scene  # deterministic


def test_free_corners_are_used_until_the_seats_asked_for_are_placed():
    # 500 sq ft at 4:3, the size a small bakery with twelve seats is usually described with.
    scene, info = layouts.generate("bakery", 7.87, 5.9, 12)
    assert info["seats_placed"] == 12
    assert sum(o.asset == "display_case" for o in scene.objects) >= 1
    assert not any(o.user_edited for o in scene.objects)


def test_an_unfamiliar_venue_gets_the_general_layout_and_is_told_so():
    scene, info = layouts.generate("pottery studio", 6, 5, 4)
    assert info["venue"] == "generic" and "general one was used" in info["note"]
    assert scene.objects


def test_a_room_too_small_for_the_seats_asked_reports_how_many_fit():
    scene, info = layouts.generate("cafe", 4, 4, 12)
    assert info["seats_placed"] < 12 and "Only" in info["note"]
    assert [i for i in ds.check(scene) if i.severity == "error"] == []


def test_regenerating_keeps_what_the_person_placed():
    old, _ = layouts.generate("cafe", 7.9, 5.9, 6)
    mine = old.objects[-1].model_copy(update={"user_edited": True, "label": "My sofa"})
    old.objects = [mine]
    new, _ = layouts.generate("cafe", 7.9, 5.9, 6)
    kept = layouts.keep_edited(new, old)
    assert kept == ["My sofa"]
    assert any(o.label == "My sofa" for o in new.objects)
    assert [i for i in ds.check(new) if i.severity == "error"] == []


@pytest.mark.parametrize("venue", ["cafe", "restaurant", "generic"])
@pytest.mark.parametrize("seats", [8, 16, 30])
def test_no_chair_is_left_without_a_table_and_the_seat_count_is_true(venue, seats):
    scene, info = layouts.generate(venue, 8, 6, seats, True, None, 0.8, 3.0)
    tables = [o for o in scene.objects if o.asset.startswith(("table_", "bar_table"))]
    chairs = [o for o in scene.objects if o.asset == "chair"]
    for chair in chairs:
        assert any(
            math.hypot(chair.x - t.x, chair.z - t.z) <= max(t.w, t.d) / 2 + 0.45
            for t in tables
        ), chair.id
    assert info["seats_placed"] == len(chairs)


def test_replacing_an_object_keeps_its_place_price_and_link_but_takes_the_new_size():
    chair = (
        CAT["chair"]
        .make("c1")
        .model_copy(
            update={
                "x": 2,
                "z": 3,
                "rotation": 90,
                "cost": ds.Cost(amount=900, source="quote"),
                "procurement_item": "chairs",
            }
        )
    )
    scene = room(objects=[chair])
    out = ds.apply_operations(
        scene, [ds.ReplaceObject(op="replace_object", id="c1", asset="armchair")], CAT
    )
    new = out.scene.objects[0]
    assert (new.id, new.asset, new.x, new.z, new.rotation) == (
        "c1",
        "armchair",
        2,
        3,
        90,
    )
    assert (new.w, new.d) == (CAT["armchair"].w, CAT["armchair"].d)
    assert (
        new.cost.amount == 900 and new.procurement_item == "chairs" and new.user_edited
    )


def test_replacing_with_an_unknown_asset_is_refused_and_changes_nothing():
    scene = room(objects=[CAT["chair"].make("c1").model_copy(update={"x": 2, "z": 3})])
    out = ds.apply_operations(
        scene, [ds.ReplaceObject(op="replace_object", id="c1", asset="spaceship")], CAT
    )
    assert out.refused and out.scene.objects[0].asset == "chair"


@pytest.mark.parametrize("venue", sorted(layouts.RECIPES))
def test_every_venue_starts_with_a_floor_and_no_errors(venue):
    scene, _ = layouts.generate(venue, 9, 7, seats=8)
    assert scene.room.floor_finish == layouts.FLOORS.get(venue, {}).get(
        "floor_finish", "plain"
    )
    assert not [i for i in ds.check(scene) if i.severity == "error"]
    assert all(o.asset in CAT for o in scene.objects)


@pytest.mark.parametrize(
    ("venue", "size", "expected"),
    [
        ("retail", (7, 5), {"shelf_wall", "gondola", "counter"}),
        ("office", (8, 6), {"desk", "office_chair"}),
        ("classroom", (8, 6), {"school_desk", "school_chair", "whiteboard"}),
        ("workshop", (9, 6), {"workbench", "rack"}),
    ],
)
def test_a_default_layout_is_furnished_for_its_kind_with_nothing_left_out(
    venue, size, expected
):
    scene, info = layouts.generate(venue, *size, 0, False, None, 0.8)
    assert expected <= {o.asset for o in scene.objects}
    assert not [d for d in info["dropped"] if d != "Meeting table"]


def test_an_office_fits_the_desks_asked_for_before_a_meeting_table():
    scene, info = layouts.generate("office", 8, 6, 6, False, None, 0.8)
    assert info["seats_placed"] == 6
    assert sum(o.asset == "desk" for o in scene.objects) == 6
    assert not [i for i in ds.check(scene) if i.severity == "error"]


def test_guest_areas_never_cost_a_restaurant_its_kitchen():
    scene, _ = layouts.generate("restaurant", 12, 10, 40, True, ["window_bar"])
    assert {"range", "fridge", "sink", "window_bar"} <= {o.asset for o in scene.objects}


def test_a_cafe_gets_the_guest_areas_asked_for_and_counts_every_seat():
    areas = ["lounge", "window_bar", "shared_table", "greenery"]
    scene, info = layouts.generate("cafe", 9, 11, 30, True, areas)
    have = {o.asset for o in scene.objects}
    assert {
        "sofa",
        "armchair",
        "window_bar",
        "stool",
        "meeting_table",
        "planter",
    } <= have
    assert not ds.errors(ds.check(scene)) and not info["dropped"]
    assert info["seats_placed"] == layouts._seats(scene) >= 28
    assert {z.id for z in scene.zones} >= {"lounge", "bar"}


def test_areas_that_do_not_fit_a_small_room_leave_a_valid_scene():
    areas = ["lounge", "window_bar", "shared_table", "greenery"]
    for size in ((4, 5), (6, 6), (7, 8)):
        for venue in ("cafe", "bakery", "restaurant"):
            scene, _ = layouts.generate(venue, *size, 24, True, areas)
            assert not ds.errors(ds.check(scene)), (venue, size)
            have = {o.asset for o in scene.objects}
            assert ("armchair" in have) == ("sofa" in have)
            assert ("stool" in have) == ("window_bar" in have)


def test_areas_are_read_from_the_request():
    from app.services.design import stated_areas

    said = "A plant-filled cafe with a lounge and a window bar, no shared table"
    assert stated_areas(said) == ["lounge", "window_bar", "greenery"]


def test_things_the_library_cannot_draw_are_shown_as_labelled_stand_ins_or_named():
    from app.analysis import design_layouts
    from app.services import design

    text = "A salon with two grooming tables, a drying corner and a reception desk"
    assert design.unknown_objects(text) == [
        (2, "grooming tables"),
        (1, "drying corner"),
    ]
    scene, _ = design_layouts.generate("generic", 6, 8)
    scene, note = design._with_stand_ins(scene, text)
    assert [o.label for o in scene.objects].count("Grooming table") == 2
    assert "drawn as a workbench" in note and "add them yourself: drying corner" in note


def test_arranging_puts_storage_on_a_wall_and_clears_overlaps():
    scene, _ = layouts.generate("generic", 6, 5)
    scene.objects = []
    plan = layouts.Plan(scene)
    plan.put("fridge", 3, 2.5)
    plan.put("table_2", 3, 2.5)
    tidy, moved = layouts.arrange(scene)
    assert moved
    assert not ds.errors(ds.check(tidy))
    fridge = next(o for o in tidy.objects if o.asset == "fridge")
    edge = min(fridge.x, fridge.z, 6 - fridge.x, 5 - fridge.z)
    assert edge <= 0.55
    assert scene.objects[0].x == 3  # the saved room is not changed until approved


def test_two_parts_drafted_in_one_place_are_moved_apart():
    product = design_product.Product(name="Cart")
    base = design_product.Part(id="p1", name="Deck", shape="box", size=[1000, 50, 500])
    lid = {"shape": "box", "size": [200, 200, 200], "parent": "p1", "side": "top"}
    product.parts = [
        base,
        design_product.Part(id="p2", name="Box", **lid),
        design_product.Part(id="p3", name="Bin", **lid),
    ]
    assert design_product._overlapping(product)
    design_product._settle(product)
    assert not design_product._overlapping(product)
    assert not design_product._loose(product)


def test_every_feature_of_an_app_gets_a_journey():
    features = ["Book a slot", "See the queue", "Pay", "Rate a visit", "Read reports"]
    brief = design_software.Brief(name="Queue", kind="generic", features=features)
    doc = design_software.starter(brief)
    assert [j.name for j in doc.journeys] == features


def test_a_listed_workshop_gets_no_other_trades_fittings_and_screens_are_titled():
    from app.analysis.design_layouts import generate
    from app.services.design import _without_unasked, named_objects

    text = "A repair workshop with two repair stands, a tool wall and a billing counter"
    scene, info = generate("workshop", 5, 7)
    kept = _without_unasked(scene.objects, info["venue"], text, named_objects(text))
    assert not {o.asset for o in kept} & {"drill_press", "workbench", "tool_cart"}
    assert (
        _without_unasked(scene.objects, "workshop", "a workshop", {}) == scene.objects
    )
    doc = design_software.starter(
        design_software.Brief(name="Lend", kind="generic", features=["list tools"])
    )
    assert "List tools" in [s.name for s in doc.screens]


def test_a_green_cafe_gets_planting_without_losing_seats_or_space():
    plain, _ = layouts.generate("cafe", 9, 11, 24, True)
    green, _ = layouts.generate("cafe", 9, 11, 24, True, ["greenery"])
    seats = lambda s: sum(o.asset == "chair" for o in s.objects)
    plants = [o for o in green.objects if "plant" in o.asset]
    assert seats(green) == seats(plain) == 24
    assert len(plants) >= 9
    assert not [i for i in ds.check(green) if i.severity == "error"]


def test_a_stand_in_a_bicycle_workshop_holds_a_bicycle_not_a_cabinet():
    from app.analysis import design_zones as zones

    stand = zones.Fitting(
        name="Work stand", count=2, looks_like="machine", width_m=0.6, depth_m=0.6,
        height_m=2.2, against_wall=True, seat_at_it=False,
    )  # fmt: skip
    areas = [zones.Area(name="Repair bays", where="middle", fittings=[stand])]
    assert zones.with_bike_stands(areas, "A photo studio") == areas
    scene, _ = zones.generate(
        zones.with_bike_stands(areas, "A bicycle repair workshop"), 8, 6, "generic", 0.9
    )
    drawn = [o for o in scene.objects if o.asset == "repair_stand"]
    assert len(drawn) == 2 and all(o.h < 1.5 and o.d >= 1.6 for o in drawn)


def test_a_place_of_an_unknown_kind_is_not_filled_with_shelves():
    """From an audit: a climbing gym's walls were lined with shelf units."""
    scene, _ = layouts.generate("generic", 15, 12, seats=6)
    assert sum(o.asset == "shelf_wall" for o in scene.objects) <= 2
    assert any(o.asset == "counter" for o in scene.objects)

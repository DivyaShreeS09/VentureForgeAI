"""The asset catalogue and the layout recipes that turn a brief into a first scene.

Dimensions are ordinary real-world sizes, given as editable starting points. No prices are
stored: a cost appears on an object only when a person (or a supplier quote they entered) puts
it there. The recipes are deterministic, so a model only supplies the brief (venue, size,
seats, equipment) and never coordinates; the same brief always gives the same scene.
"""

import math
from dataclasses import dataclass

from app.analysis.design_scene import (
    Opening,
    Room,
    Scene,
    SceneObject,
    Zone,
    _replace_with_load,
    add_tables_for_two,
    check,
    corners,
    door_rect,
    errors,
    find_spot,
    polygons_overlap,
)


@dataclass(frozen=True)
class Asset:
    id: str
    label: str
    kind: str
    w: float
    d: float
    h: float
    color: str
    material: str = "wood"
    elevation: float = 0.0
    solid: bool = True

    def make(self, ident: str) -> SceneObject:
        return SceneObject(
            id=ident,
            asset=self.id,
            label=self.label,
            x=0,
            z=0,
            w=self.w,
            d=self.d,
            h=self.h,
            elevation=self.elevation,
            color=self.color,
            material=self.material,
            solid=self.solid,
        )


def _assets(*rows: Asset) -> dict[str, Asset]:
    return {a.id: a for a in rows}


A = Asset
CATALOGUE: dict[str, Asset] = _assets(
    A("table_2", "Table for two", "table", 0.7, 0.7, 0.75, "#9a6b43"),
    A("table_4", "Table for four", "table", 1.2, 0.8, 0.75, "#9a6b43"),
    A("table_round", "Round table", "table", 0.9, 0.9, 0.75, "#8b5e3c"),
    A("bar_table", "High bar table", "table", 0.6, 0.6, 1.05, "#4a4a4a", "metal"),
    A("chair", "Chair", "seat", 0.45, 0.45, 0.9, "#3d6b8e", "fabric"),
    A("stool", "Stool", "seat", 0.36, 0.36, 0.75, "#2f2f2f", "metal"),
    A("school_chair", "Student chair", "seat", 0.45, 0.5, 0.85, "#4a7aa8", "plastic"),
    A("armchair", "Armchair", "seat", 0.85, 0.77, 1.0, "#8a6a52", "fabric"),
    A("sofa", "Sofa", "seat", 1.8, 0.85, 0.8, "#7a5c8a", "fabric"),
    A("bench", "Bench", "seat", 1.2, 0.5, 0.9, "#8b6b4a"),
    A("school_desk", "Student desk", "table", 0.7, 0.55, 0.8, "#b99a6b"),
    A("coffee_table", "Coffee table", "table", 1.2, 0.6, 0.4, "#8b6b4a"),
    A("counter", "Service counter", "counter", 2.0, 0.65, 0.95, "#c9b79c", "stone"),
    A("counter_short", "Short counter", "counter", 1.2, 0.65, 0.95, "#c9b79c", "stone"),
    A("reception_desk", "Reception desk", "counter", 1.8, 0.7, 1.05, "#d9d4c8"),
    A("display_case", "Display case", "counter", 1.2, 0.55, 1.2, "#d9e6ee", "glass"),
    A("prep_table", "Prep table", "counter", 1.5, 0.7, 0.9, "#b9bcc0", "metal"),
    A("workbench", "Workbench", "counter", 1.8, 0.75, 0.9, "#7d6a52"),
    A("desk", "Desk", "table", 1.6, 0.8, 0.75, "#a58a66"),
    A("meeting_table", "Meeting table", "table", 2.4, 1.1, 0.75, "#7b5a3a"),
    A("office_chair", "Office chair", "seat", 0.55, 0.55, 1.0, "#2f3a46", "fabric"),
    A("exam_bed", "Examination bed", "medical", 1.9, 0.65, 0.6, "#e8eef2", "fabric"),
    A("shelf_wall", "Wall shelf unit", "storage", 1.3, 0.45, 2.0, "#a98c66"),
    A("gondola", "Display gondola", "storage", 1.1, 0.4, 1.55, "#d6d6d6", "metal"),
    A("rack", "Storage rack", "storage", 1.1, 0.5, 2.0, "#8e949a", "metal"),
    A("crate", "Wooden crate", "storage", 0.8, 0.4, 0.35, "#a98c66"),
    A("cabinet", "Cabinet", "storage", 1.1, 0.5, 1.85, "#c9c1b2"),
    A("fridge", "Refrigerator", "equipment", 0.7, 0.7, 1.8, "#d8dde0", "metal"),
    A(
        "display_fridge",
        "Display fridge",
        "equipment",
        0.9,
        0.65,
        1.9,
        "#cfe3ee",
        "glass",
    ),
    A("freezer", "Freezer", "equipment", 0.8, 0.75, 0.9, "#dfe3e6", "metal"),
    A("oven", "Oven", "equipment", 0.9, 0.8, 1.0, "#6f7479", "metal"),
    A("sink", "Sink unit", "equipment", 1.2, 0.6, 0.9, "#c4c8cc", "metal"),
    A("range", "Cooking range", "equipment", 0.9, 0.75, 0.9, "#6a6e72", "metal"),
    A(
        "espresso_machine",
        "Espresso machine",
        "equipment",
        0.6,
        0.55,
        0.5,
        "#2b2b2b",
        "metal",
        0.95,
    ),
    A(
        "grinder",
        "Coffee grinder",
        "equipment",
        0.2,
        0.3,
        0.45,
        "#2b2b2b",
        "metal",
        0.95,
    ),
    A(
        "pos_terminal",
        "Billing terminal",
        "equipment",
        0.4,
        0.4,
        0.4,
        "#1f1f1f",
        "plastic",
        0.95,
    ),
    A(
        "printer_3d",
        "Equipment on bench",
        "equipment",
        0.5,
        0.5,
        0.5,
        "#454b52",
        "metal",
        0.9,
    ),
    A("whiteboard", "Whiteboard", "fixture", 2.0, 0.08, 1.1, "#f4f4f4", "plastic", 1.0),
    A("plant", "Plant", "decor", 0.6, 0.6, 1.0, "#4f7a4a", "fabric"),
    A("tall_plant", "Tall plant", "decor", 0.7, 0.7, 1.9, "#3f6f45", "fabric"),
    A("planter", "Planter box", "decor", 1.2, 0.35, 0.95, "#8a6a4a"),
    A(
        "hanging_plant",
        "Hanging plant",
        "decor",
        0.5,
        0.5,
        0.8,
        "#4c8a54",
        "fabric",
        2.2,
        False,
    ),
    A(
        "menu_board",
        "Menu board",
        "fixture",
        2.0,
        0.05,
        0.8,
        "#2c2f2e",
        "paint",
        1.6,
        False,
    ),
    A("window_bar", "Window bar", "table", 1.8, 0.4, 1.05, "#7a5236"),
    A("rug", "Rug", "decor", 2.0, 1.4, 0.02, "#a05a4a", "fabric", 0.0, False),
    A(
        "pendant_light",
        "Pendant light",
        "light",
        0.43,
        0.43,
        0.9,
        "#f2d48a",
        "glass",
        2.1,
        False,
    ),
    A("drill_press", "Drill press", "equipment", 0.53, 0.61, 1.05, "#5d6a6e", "metal"),
    # Plain shapes for equipment the library has no model of; the label says what it is.
    A("machine", "Machine", "equipment", 0.8, 0.8, 1.4, "#8a9299", "metal"),
    A("round_machine", "Round machine", "equipment", 0.7, 0.7, 0.9, "#8a9299", "metal"),
    A("tub", "Tub", "equipment", 1.2, 0.7, 0.8, "#dfe6ea", "stone"),
    # Sized with the bicycle on it: the stand alone would leave no room for the work.
    A("repair_stand", "Bicycle stand", "equipment", 0.65, 1.7, 1.3, "#5d6a6e", "metal"),
    A("tool_cart", "Tool cart", "equipment", 1.2, 0.75, 0.95, "#a5433a", "metal"),
    A(
        "fire_extinguisher",
        "Fire extinguisher",
        "fixture",
        0.28,
        0.3,
        0.66,
        "#c0392b",
        "metal",
        0.3,
        False,
    ),
    A("partition", "Partition wall", "wall", 2.0, 0.1, 2.4, "#ddd8cc", "paint"),
)

KNOWN_VENUES = (
    "bakery",
    "cafe",
    "restaurant",
    "retail",
    "office",
    "clinic",
    "workshop",
    "classroom",
    "generic",
)


class Plan:
    """Builds a scene object by object so recipes read as a list of placements."""

    def __init__(self, scene: Scene):
        self.scene = scene
        self.counts: dict[str, int] = {}
        self.missing: list[str] = []  # areas asked for that did not fit
        self.clear: list[list[tuple[float, float]]] = []  # floor in front of doorways

    def put(
        self, asset: str, x: float, z: float, rotation: float = 0, **over
    ) -> SceneObject:
        n = self.counts.get(asset, 0) + 1
        self.counts[asset] = n
        obj = (
            CATALOGUE[asset]
            .make(f"{asset}-{n}")
            .model_copy(
                update={
                    "x": round(x, 3),
                    "z": round(z, 3),
                    "rotation": rotation,
                    **over,
                }
            )
        )
        self.scene.objects.append(obj)
        return obj

    def row(self, asset, x0, x1, z, count=None, rotation=0, gap=0.1, **over):
        """Objects side by side along X between x0 and x1 (as many as fit, or `count`)."""
        w = CATALOGUE[asset].w if rotation % 180 == 0 else CATALOGUE[asset].d
        fit = max(0, int((x1 - x0 + gap) // (w + gap)))
        n = fit if count is None else min(count, fit)
        used = n * w + (n - 1) * gap
        start = x0 + (x1 - x0 - used) / 2 + w / 2
        for i in range(n):
            self.put(asset, start + i * (w + gap), z, rotation, **over)
        return n

    def column(self, asset, z0, z1, x, count=None, rotation=90, gap=0.1, **over):
        d = CATALOGUE[asset].w if rotation % 180 == 90 else CATALOGUE[asset].d
        fit = max(0, int((z1 - z0 + gap) // (d + gap)))
        n = fit if count is None else min(count, fit)
        used = n * d + (n - 1) * gap
        start = z0 + (z1 - z0 - used) / 2 + d / 2
        for i in range(n):
            self.put(asset, x, start + i * (d + gap), rotation, **over)
        return n


def _seating_grid(
    plan: Plan, x0, x1, z0, z1, seats, aisle, table="table_2", chairs_per=2
):
    """Tables with chairs in rows inside a region, as many as `seats` needs and the region holds."""
    t = CATALOGUE[table]
    c = CATALOGUE["chair"]
    ends = chairs_per == 4
    pitch_x = t.w + (2 * (c.d + 0.05) if ends else 0) + aisle
    pitch_z = t.d + 2 * (c.d + 0.05) + aisle * 0.6
    cols = max(1, int((x1 - x0 + aisle) // pitch_x))
    rows = max(1, int((z1 - z0 + aisle * 0.6) // pitch_z))
    placed = 0
    for r in range(rows):
        for k in range(cols):
            if placed >= seats:
                return placed
            cx = (
                x0
                + (x1 - x0 - (cols * t.w + (cols - 1) * aisle)) / 2
                + t.w / 2
                + k * pitch_x
            )
            cz = (
                z0
                + (z1 - z0 - (rows * pitch_z - aisle * 0.6)) / 2
                + (t.d / 2 + c.d + 0.05)
                + r * pitch_z
            )
            first = len(plan.scene.objects)
            plan.put(table, cx, cz)
            seated_before = placed
            off = t.d / 2 + c.d / 2 + 0.05
            end = t.w / 2 + c.d / 2 + 0.05
            spots = [(0, -off, 180), (0, off, 0), (-end, 0, 90), (end, 0, 270)]
            for dx, dz, rot in spots[:chairs_per]:
                if placed >= seats:
                    break
                plan.put("chair", cx + dx, cz + dz, rot)
                placed += 1
            # A table and its chairs go in together or not at all, so none is left stranded.
            group = {o.id for o in plan.scene.objects[first:]}
            if any(
                i.severity == "error" and group & set(i.ids) for i in check(plan.scene)
            ):
                del plan.scene.objects[first:]
                placed = seated_before
    return placed


def _partition(plan: Plan, z: float, width: float, gap_at: float, gap: float = 1.1):
    """A wall across the room at `z` with a doorway, so the space behind it stays reachable."""
    left = gap_at - gap / 2
    right = width - (gap_at + gap / 2)
    x0, x1 = gap_at - gap / 2, gap_at + gap / 2
    plan.clear.append([(x0, z), (x1, z), (x1, z + 1.1), (x0, z + 1.1)])
    if left > 0.3:
        plan.put("partition", left / 2, z, 0, w=left)
    if right > 0.3:
        plan.put("partition", width - right / 2, z, 0, w=right)


def _zone(plan: Plan, ident, name, x, z, w, d):
    if w < 0.1 or d < 0.1:
        return
    plan.scene.zones.append(
        Zone(
            id=ident,
            name=name,
            x=round(x, 2),
            z=round(z, 2),
            w=round(w, 2),
            d=round(d, 2),
        )
    )


def _lounge(plan: Plan, x: float, z: float) -> None:
    """A sofa against the east wall, two armchairs facing it and a low table between them.
    `x` is the wall and `z` the middle of the group."""
    plan.put("rug", x - 1.6, z, 90, w=2.3, d=2.6)
    plan.put("sofa", x - 0.45, z, 90)
    plan.put("coffee_table", x - 1.45, z, 90, w=1.1)
    for side in (-1, 1):
        plan.put("armchair", x - 2.55, z + side * 0.55, 270)
    plan.put("tall_plant", x - 0.4, z + 1.35)


def _window_bar(plan: Plan, seats: int, top: float, green: bool) -> None:
    """Stools along a bar on the west wall, up to the front of the room."""
    front = plan.scene.room.depth - 0.8
    count = min(max(seats, 0), max(0, int((front - top) // 0.65)), 6)
    if count < 2:
        return
    length = count * 0.65
    z0 = front - length
    plan.put("window_bar", 0.22, z0 + length / 2, 270, w=length)
    for i in range(count):
        plan.put("stool", 0.72, z0 + (i + 0.5) * 0.65, 270)
    if green:
        for i in range(1, count, 2):
            plan.put("hanging_plant", 0.3, z0 + i * 0.65)
    _zone(plan, "bar", "Window bar", 0, z0, 1.0, length)


def _shared_table(plan: Plan, seats: int, x: float, z: float) -> None:
    plan.put("meeting_table", x, z, label="Shared table")
    for i in range(min(8, seats)):
        side = -1 if i % 2 == 0 else 1
        chair_x = x - 0.87 + (i // 2) * 0.58
        plan.put("chair", chair_x, z + side * 0.83, 180 if side < 0 else 0)
    for side in (-1, 1):
        plan.put("pendant_light", x + side * 0.65, z)


def _guest_areas(plan: Plan, seats: int, include: tuple[str, ...], top: float) -> int:
    """The areas a person asked for, then tables for two for the seats still missing."""
    scene, green = plan.scene, "greenery" in include
    W, D = scene.room.width, scene.room.depth

    def lounge():
        _lounge(plan, W, D - 1.95)
        # A low hedge sets the lounge apart without closing it off.
        for i in range(2 if green else 0):
            plan.put("planter", W - 0.65 - i * 1.25, D - 3.55)
        _zone(plan, "lounge", "Lounge", W - 3.2, D - 3.4, 3.2, 3.4)

    areas = {
        "lounge": lounge,
        "window_bar": lambda: _window_bar(plan, seats - _seats(scene), top, green),
        "shared_table": lambda: _shared_table(
            plan, seats - _seats(scene), W / 2, top + 0.95
        ),
    }
    for name, place in areas.items():
        if name not in include:
            continue
        objects, zones = list(scene.objects), list(scene.zones)
        before = len(errors(check(scene)))
        place()
        # An area stands complete or not at all: half a lounge is no use to anyone.
        if len(errors(check(scene))) > before:
            scene.objects, scene.zones = objects, zones
            plan.missing.append(name.replace("_", " "))
    # The floor beside the counter is free too; whatever stands there is stepped around.
    _tables_between(plan, seats - _seats(scene), top - 1.2, D - 0.6)
    return _seats(scene)


def _tables_between(plan: Plan, seats: int, top: float, bottom: float) -> None:
    """Straight rows of tables for two in the floor the other areas leave free, with a
    passage beside every table. The start of the rows is moved until enough of them fit."""
    room, aisle = plan.scene.room, plan.scene.min_aisle + 0.1
    table, chair = CATALOGUE["table_2"], CATALOGUE["chair"]
    off = table.d / 2 + chair.d / 2 + 0.05
    deep = table.d + 2 * (chair.d + 0.05)
    wanted = math.ceil(seats / 2)
    taken = [corners(o) for o in plan.scene.objects if o.solid] + plan.clear
    for op in plan.scene.openings:
        if op.kind == "door":
            x0, z0, x1, z1 = door_rect(op, room, 1.8)
            taken.append([(x0, z0), (x1, z0), (x1, z1), (x0, z1)])

    def free(x: float, z: float) -> bool:
        w, d = table.w / 2 + aisle / 2, deep / 2 + 0.25
        spot = [(x - w, z - d), (x + w, z - d), (x + w, z + d), (x - w, z + d)]
        return not any(polygons_overlap(spot, other) for other in taken)

    def rows(dx: float, dz: float) -> list[tuple[float, float]]:
        xs = _steps(
            0.4 + table.w / 2 + dx, room.width - 0.4 - table.w / 2, table.w + aisle
        )
        zs = _steps(top + deep / 2 + dz, bottom - deep / 2, deep + aisle * 0.6)
        return [(x, z) for z in zs for x in xs if free(x, z)]

    shifts = [(i * 0.2, j * 0.2) for j in range(11) for i in range(8)]
    for x, z in max((rows(*s) for s in shifts), key=len)[: max(wanted, 0)]:
        plan.put("table_2", x, z)
        plan.put("chair", x, z - off, 180)
        if seats > 1:
            plan.put("chair", x, z + off, 0)
        seats -= 2
    repair(plan.scene)


def _steps(first: float, last: float, by: float) -> list[float]:
    return [first + i * by for i in range(max(0, int((last - first) / by + 1e-6) + 1))]


def _seats(scene: Scene) -> int:
    """How many people can sit down, counting a sofa as the three it holds."""
    holds = {"chair": 1, "stool": 1, "armchair": 1, "office_chair": 1, "sofa": 3}
    return sum(holds.get(o.asset, 0) for o in scene.objects)


def _bakery(plan: Plan, seats: int, aisle: float, kitchen: bool, extra: list[str]):
    """A cafe whose back room is for baking and whose counter is mostly display."""
    back = ("oven", "prep_table", "sink", "fridge", "freezer")
    if plan.scene.room.width >= 9:
        return _cafe(plan, seats, aisle, kitchen, extra, (*back, "oven"), cases=2)
    return _cafe(plan, seats, aisle, kitchen, extra, back)


def _cafe(
    plan: Plan,
    seats: int,
    aisle: float,
    kitchen: bool,
    extra: list[str],
    back: tuple[str, ...] = ("fridge", "freezer", "sink", "oven", "prep_table"),
    cases: int = 1,
):
    room = plan.scene.room
    W, D = room.width, room.depth
    kitchen_depth = min(2.6, max(0.8 + aisle + 0.2, D * 0.25)) if kitchen else 0.0
    # Room behind the counter for staff to walk, then the counter itself.
    counter_z = kitchen_depth + aisle + 0.4
    # Back of house along the north wall.
    if kitchen:
        _zone(plan, "kitchen", "Kitchen and storage", 0, 0, W, kitchen_depth)
        x = 0.15
        for asset in back:
            w = CATALOGUE[asset].w
            if x + w > W - 0.15:
                break
            plan.put(asset, x + w / 2, CATALOGUE[asset].d / 2 + 0.05)
            x += w + 0.1
        _partition(plan, kitchen_depth, W, W - 1.2)
    # The counter and display cases stand in one line from the left wall. The other end stays
    # open: it is the staff's way through, and leaves the rest of the floor for tables.
    case_w = CATALOGUE["display_case"].w + 0.05
    start = 0.3
    counter_w = min(W - start - 1.6 - cases * case_w, 3.6)
    n = plan.row("counter", start, start + counter_w, counter_z)
    _zone(plan, "service", "Ordering and service", 0, kitchen_depth + 0.1, W, 1.3)
    end = start
    if n:
        line = [o for o in plan.scene.objects if o.asset == "counter"]
        left = line[0].x - line[0].w / 2
        end = line[-1].x + line[-1].w / 2
        for asset, x in (
            ("espresso_machine", left + 0.5),
            ("grinder", left + 0.95),
            ("pos_terminal", end - 0.45),
        ):
            plan.put(asset, x, counter_z)
    for i in range(cases):
        plan.put("display_case", end + 0.05 + (i + 0.5) * case_w, counter_z)
    seat_top = counter_z + 0.33 + aisle + 0.6
    seat_bottom = D - 1.9
    _zone(
        plan, "seating", "Seating", 0, seat_top - 0.4, W, seat_bottom - seat_top + 0.4
    )
    if kitchen and W >= 5:
        plan.put("menu_board", W * 0.4, kitchen_depth + 0.09)
    for i in range(2):
        plan.put("pendant_light", W * (i + 1) / 3, counter_z + 0.9)
    if "greenery" in extra:
        # Above the counter, clear of the lights, and in the corner customers see first.
        for i in range(3):
            plan.put("hanging_plant", W * (2 * i + 1) / 6, counter_z)
        plan.put("tall_plant", 0.4, D - 0.4)
        plan.put("tall_plant", W - 0.4, counter_z)
    if extra:
        seated = _guest_areas(plan, seats, tuple(extra), seat_top)
    else:
        seated = _seating_grid(plan, 0.3, W - 0.3, seat_top, seat_bottom, seats, aisle)
        plan.put("plant", W - 0.4, D - 0.4)
    if "greenery" in extra:
        _greenery(plan, seat_top)
    return seated


def _greenery(plan: Plan, top: float) -> None:
    """Planting along both side walls, added after the seating so it never takes a seat's
    place: a spot that would cause any new warning is left empty."""
    W, D = plan.scene.room.width, plan.scene.room.depth
    allowed = len(check(plan.scene))
    z = top + 0.3
    while z <= D - 0.9:
        for x, turn in ((0.2, 90), (W - 0.2, 270)):
            plan.put("planter", x, z, turn)
            if len(check(plan.scene)) > allowed:
                plan.scene.objects.pop()
                plan.counts["planter"] -= 1
        z += 1.35


def _restaurant(plan: Plan, seats: int, aisle: float, kitchen: bool, extra: list[str]):
    room = plan.scene.room
    W, D = room.width, room.depth
    kd = min(3.4, max(0.8 + aisle + 0.4, D * 0.32))
    _zone(plan, "kitchen", "Kitchen", 0, 0, W, kd)
    x = 0.15
    for asset in ("range", "prep_table", "fridge", "freezer", "sink", "oven"):
        w = CATALOGUE[asset].w
        if x + w > W - 0.15:
            break
        plan.put(asset, x + w / 2, CATALOGUE[asset].d / 2 + 0.05)
        x += w + 0.1
    _partition(plan, kd, W, W - 1.2)
    # Beside the door when a lounge takes the corner.
    plan.put(
        "reception_desk", W * 0.3 + 2 if "lounge" in extra else W - 1.2, D - 1.0, 0
    )
    seat_top, seat_bottom = kd + 0.6, D - 2.0
    if extra:
        _zone(plan, "dining", "Dining", 0, kd + 0.2, W, seat_bottom - kd)
        return _guest_areas(plan, seats, tuple(extra), seat_top)
    _zone(plan, "dining", "Dining", 0, kd + 0.2, W, seat_bottom - kd)
    return _seating_grid(
        plan, 0.3, W - 0.3, seat_top, seat_bottom, seats, aisle, "table_4", 4
    )


def _retail(plan: Plan, seats: int, aisle: float, kitchen: bool, extra: list[str]):
    room = plan.scene.room
    W, D = room.width, room.depth
    _zone(plan, "sales", "Sales floor", 0, 0, W, D - 1.6)
    # Centres sit half a unit's depth plus a little from the wall, or they fall outside the room.
    plan.row("shelf_wall", 0.3, W - 0.3, 0.26, rotation=0)
    plan.column("shelf_wall", 1.0, D - 2.2, 0.26, rotation=270)
    plan.column("shelf_wall", 1.0, D - 2.2, W - 0.26, rotation=90)
    inner = W - 2 * (0.35 + aisle + 0.25)
    pitch = 0.5 + aisle + 0.3
    spare = D - 1.6 - aisle - 0.2 - 1.6  # room left for rows after the first
    rows = int(spare // pitch) + 1 if spare >= 0 else 0
    for r in range(min(rows, 4)):
        plan.row("gondola", (W - inner) / 2, (W + inner) / 2, 1.6 + r * pitch)
    _zone(plan, "checkout", "Checkout", 0, D - 1.6, W, 1.6)
    plan.put("counter", W - 1.4, D - 1.4, 0)
    plan.put("pos_terminal", W - 1.9, D - 1.4)
    return 0


def _office(plan: Plan, seats: int, aisle: float, kitchen: bool, extra: list[str]):
    room = plan.scene.room
    W, D = room.width, room.depth
    _zone(plan, "desks", "Desks", 0, 0, W, D * 0.65)
    desk = CATALOGUE["desk"]
    # Desks that were asked for come before the meeting area; only the door side stays free.
    last = max(D * 0.65 + 0.6, D - 1.2) if seats else D * 0.65 + 0.6
    seats = seats or max(
        2, int(W * D * 0.65 / 6.5)
    )  # about 6.5 m2 per desk with its aisle
    cols = max(1, int((W - 0.6 + aisle) // (desk.w + aisle)))
    placed = 0
    r = 0
    while placed < seats:
        z = 0.5 + r * (desk.d + 0.6 + aisle + 0.3)
        if z + desk.d + 0.8 > last:
            break
        for k in range(cols):
            if placed >= seats:
                break
            x = 0.3 + desk.w / 2 + k * (desk.w + aisle)
            if x + desk.w / 2 > W - 0.3:
                break
            plan.put("desk", x, z + desk.d / 2)
            plan.put("office_chair", x, z + desk.d + 0.35, 180)
            placed += 1
        r += 1
    _zone(plan, "meeting", "Meeting area", 0, D * 0.7, W, D * 0.3)
    if W >= 4 and D >= 6:
        plan.put("meeting_table", W * 0.65, D - 2.0 if D > 7 else D - 1.5)
    plan.put("plant", W - 0.4, 0.4)
    plan.put("whiteboard", W / 2, D - 0.12)
    if W >= 5 and D >= 7:
        plan.put("armchair", 0.7, D - 0.7, 45)
        plan.put("coffee_table", 1.7, D - 0.5)
    return placed


def _clinic(plan: Plan, seats: int, aisle: float, kitchen: bool, extra: list[str]):
    room = plan.scene.room
    W, D = room.width, room.depth
    _zone(plan, "waiting", "Waiting and reception", 0, D * 0.55, W, D * 0.45)
    plan.put("reception_desk", W - 1.4, D - 1.6, 0)
    plan.column("bench", D * 0.6, D - 1.8, 0.25, count=2, rotation=270)
    plan.put("plant", W - 0.4, D * 0.58)
    _zone(plan, "exam", "Examination", 0, 0, W, D * 0.5)
    _partition(plan, D * 0.52, W, W / 2)
    rooms = max(1, min(3, int(W // 3.0)))
    for i in range(rooms):
        cx = W * (i + 0.5) / rooms
        plan.put("exam_bed", cx - 0.7, 1.2, 90)
        plan.put("desk", cx + 0.7, 0.45, 0, w=1.0)
        plan.put("cabinet", cx + 0.7, 2.2, 0)
    return 0


def _workshop(plan: Plan, seats: int, aisle: float, kitchen: bool, extra: list[str]):
    room = plan.scene.room
    W, D = room.width, room.depth
    _zone(plan, "work", "Work area", 0, 0.8, W, D - 0.8)
    plan.row("rack", 0.3, W - 0.3, 0.3, rotation=0)
    bench = CATALOGUE["workbench"]
    rows = max(1, int((D - 2.4) // (bench.d + aisle + 0.2)))
    for r in range(min(rows, 3)):
        plan.row("workbench", 0.4, W - 0.4, 2.0 + r * (bench.d + aisle + 0.2), count=3)
    plan.put("drill_press", W - 0.4, D - 0.45)
    plan.put("tool_cart", 0.8, D - 0.6)
    plan.put("fire_extinguisher", 0.2, D - 0.2)
    return 0


def _classroom(plan: Plan, seats: int, aisle: float, kitchen: bool, extra: list[str]):
    room = plan.scene.room
    W, D = room.width, room.depth
    _zone(plan, "teaching", "Teaching front", 0, 0, W, 1.8)
    plan.put("whiteboard", W / 2, 0.15)
    plan.put("desk", W / 2, 1.0, 0)
    placed = 0
    desk = CATALOGUE["school_desk"]
    seats = seats or max(
        6, int(W * (D - 2.4) / 2.2)
    )  # as many as fit; the loop stops at the room
    cols = max(1, int((W - 0.6 + aisle) // (desk.w + aisle)))
    z = 2.4
    while placed < seats and z + desk.d + 0.8 < D - 0.3:
        for k in range(cols):
            if placed >= seats:
                break
            x = 0.3 + desk.w / 2 + k * (desk.w + aisle)
            if x + desk.w / 2 > W - 0.3:
                break
            plan.put("school_desk", x, z)
            plan.put("school_chair", x, z + desk.d / 2 + 0.3, 180)
            placed += 1
        z += desk.d + 0.6 + aisle + 0.1
    return placed


def _generic(plan: Plan, seats: int, aisle: float, kitchen: bool, extra: list[str]):
    room = plan.scene.room
    W, D = room.width, room.depth
    _zone(plan, "main", "Main area", 0, 0, W, D)
    # What the room is for is not known, so it gets a little storage and stays open.
    plan.row("shelf_wall", 0.3, min(W, 3.4) - 0.3, 0.26)
    plan.put("counter", W - 1.4, D - 1.5, 0)
    placed = (
        _seating_grid(plan, 0.3, W - 2.2, 1.2, D - 0.8, seats, aisle) if seats else 0
    )
    return placed


# The floor each kind of venue starts with; all of it can be changed in the room settings.
FLOORS = {
    "cafe": {"floor_finish": "wood", "floor_color": "#b48a60"},
    "bakery": {"floor_finish": "tile", "floor_color": "#d8cbb4"},
    "restaurant": {"floor_finish": "wood", "floor_color": "#a07a52"},
    "retail": {"floor_finish": "tile", "floor_color": "#cfcac0"},
    "office": {"floor_finish": "carpet", "floor_color": "#7b8590"},
    "clinic": {"floor_finish": "tile", "floor_color": "#dfe4e6"},
    "workshop": {"floor_finish": "concrete", "floor_color": "#9a9b9a"},
    "classroom": {"floor_finish": "tile", "floor_color": "#cbbfaa"},
}

RECIPES = {
    "bakery": _bakery,
    "cafe": _cafe,
    "restaurant": _restaurant,
    "retail": _retail,
    "office": _office,
    "clinic": _clinic,
    "workshop": _workshop,
    "classroom": _classroom,
    "generic": _generic,
}


# What a person would stand against a wall; tables, seats and counters stay where they are.
_BY_THE_WALL = {
    "shelf_wall", "rack", "cabinet", "fridge", "display_fridge", "freezer", "oven",
    "range", "sink", "workbench",
}  # fmt: skip


def arrange(scene: Scene) -> tuple[Scene, list[str]]:
    """Tidy a room: storage and appliances against the nearest wall, then anything that
    overlaps, blocks a door or cannot be reached to the closest place where it does not.
    Returns the new scene and what moved."""
    new = scene.model_copy(deep=True)
    room, moved = new.room, []

    def against_wall(x: float, z: float, o: SceneObject, rotation: float) -> bool:
        w, d = (o.w, o.d) if rotation % 180 == 0 else (o.d, o.w)
        gap = min(x - w / 2, room.width - x - w / 2, z - d / 2, room.depth - z - d / 2)
        return gap <= 0.15

    def move(o: SceneObject, near: tuple[float, float], to_wall: bool) -> None:
        rest = new.model_copy(
            update={"objects": [x for x in new.objects if x is not o]}
        )
        known = errors(check(rest))

        def fits(x: float, z: float, rotation: float) -> bool:
            if to_wall and not against_wall(x, z, o, rotation):
                return False
            there = o.model_copy(update={"x": x, "z": z, "rotation": rotation})
            trial = rest.model_copy(update={"objects": [*rest.objects, there]})
            return not errors(check(trial)) - known

        spot = find_spot(rest, o.w, o.d, near, o.elevation, o.h, accept=fits)
        if spot:
            x, z, rotation = spot
            after = o.model_copy(
                update={"x": round(x, 3), "z": round(z, 3), "rotation": rotation}
            )
            _replace_with_load(new, after)
            moved.append(o.label or o.asset)

    for o in [o for o in new.objects if o.asset in _BY_THE_WALL]:
        if against_wall(o.x, o.z, o, o.rotation):
            continue
        sides = (o.x, room.width - o.x, o.z, room.depth - o.z)
        near = ((0, o.z), (room.width, o.z), (o.x, 0), (o.x, room.depth))
        move(o, near[sides.index(min(sides))], True)
    for _ in range(20):
        wrong = [i for i in check(new) if i.severity == "error"]
        if not wrong:
            break
        ids = [i for i in wrong[0].ids if any(o.id == i for o in new.objects)]
        if not ids:
            break
        o = next(o for o in new.objects if o.id == ids[-1])
        before = len(moved)
        move(o, (o.x, o.z), False)
        if len(moved) == before:
            break
    return new, moved


def repair(scene: Scene) -> list[str]:
    """Remove the most recently placed object involved in each error until none remain, and say
    what was removed. The recipes avoid this; it is the guarantee that a scene is valid."""
    dropped: list[str] = []
    order = {o.id: i for i, o in enumerate(scene.objects)}
    for _ in range(60):
        errs = [i for i in check(scene) if i.severity == "error"]
        if not errs:
            break
        ids = [x for x in errs[0].ids if x in order]
        if not ids:
            break
        # Generated objects go before ones a person has placed, the newest first.
        edited = {o.id for o in scene.objects if o.user_edited}
        victim = max(ids, key=lambda x: (x not in edited, order[x]))
        gone = next(o for o in scene.objects if o.id == victim)
        gone_too = [gone]
        if gone.asset.startswith(("table_", "bar_table")):
            # Its chairs would be left standing around nothing.
            reach = max(gone.w, gone.d) / 2 + 0.45
            gone_too += [
                o
                for o in scene.objects
                if o.asset == "chair"
                and o.id not in edited
                and math.hypot(o.x - gone.x, o.z - gone.z) <= reach
            ]
        for o in gone_too:
            scene.objects.remove(o)
            dropped.append(o.label or o.asset)
    return dropped


def keep_edited(new: Scene, old: Scene) -> list[str]:
    """Put the objects a person placed in `old` into `new`, removing generated objects that
    collide with them. Returns what was kept."""
    kept = [o for o in old.objects if o.user_edited]
    taken = {o.id for o in new.objects}
    for o in kept:
        ident, n = o.id, 1
        while ident in taken:
            n += 1
            ident = f"{o.id}-kept{n}"
        taken.add(ident)
        new.objects.append(o.model_copy(update={"id": ident}))
    repair(new)
    return [o.label or o.asset for o in kept]


def empty_room(
    venue: str, width: float, depth: float, min_aisle: float = 0.8, height: float = 3.0
) -> Scene:
    """The room itself: its floor, a door on the south wall and windows."""
    kind = venue if venue in RECIPES else "generic"
    room = Room(width=width, depth=depth, height=height, **FLOORS.get(kind, {}))
    scene = Scene(room=room, venue=kind, min_aisle=min_aisle)
    door_w = 1.1 if width >= 4 else 0.9
    scene.openings.append(
        Opening(
            id="door-1",
            kind="door",
            wall="south",
            offset=round(width * 0.3, 2),
            width=door_w,
            height=2.1,
        )
    )
    windows = max(1, int(width // 3))
    for i in range(windows):
        scene.openings.append(
            Opening(
                id=f"window-{i + 1}",
                kind="window",
                wall="north" if i % 2 == 0 else "south",
                offset=round(
                    width * (i + 1) / (windows + 1) + (0.8 if i % 2 else 0), 2
                ),
                width=1.2,
                height=1.2,
                sill=0.9,
            )
        )
    return scene


def generate(
    venue: str,
    width: float,
    depth: float,
    seats: int = 0,
    kitchen: bool = True,
    extra: list[str] | None = None,
    min_aisle: float = 0.8,
    height: float = 3.0,
) -> tuple[Scene, dict]:
    """A first layout for a venue type in a room of the given size, and a summary of it.

    Unknown venue types fall back to the generic recipe and say so in the summary."""
    scene = empty_room(venue, width, depth, min_aisle, height)
    kind = scene.venue
    if "window_bar" in (extra or []):
        # A window bar needs windows to look out of.
        for i in range(max(1, int(depth // 4))):
            scene.openings.append(
                Opening(
                    id=f"window-west-{i + 1}",
                    kind="window",
                    wall="west",
                    offset=round(depth - 2.6 - i * 2.0, 2),
                    width=1.6,
                    height=1.4,
                    sill=1.1,
                )
            )
    plan = Plan(scene)
    # Recipes leave a little more than the narrowest passage so that nothing sits exactly on
    # the limit.
    placed = RECIPES[kind](plan, seats, min_aisle + 0.1, kitchen, extra or [])
    # Anything that does not fit is dropped rather than forced in.
    scene.objects = [
        o
        for o in scene.objects
        if all(
            -1e-3 <= x <= width + 1e-3 and -1e-3 <= z <= depth + 1e-3
            for x, z in corners(o)
        )
    ]
    dropped = repair(scene)
    if kind in ("bakery", "cafe", "restaurant"):
        # The rows leave corners free: fill them, from whichever end of the room holds more.
        short = seats - _seats(scene)
        best = scene.objects
        for near in ((width, depth), (0, depth), (width / 2, depth / 2)):
            if short <= 0 or len(best) > len(scene.objects) + short:
                break
            trial = scene.model_copy(update={"objects": list(scene.objects)})
            add_tables_for_two(trial, short, CATALOGUE, near, by_person=False)
            best = max(best, trial.objects, key=len)
        scene.objects = best
    chairs = _seats(scene)
    placed = chairs if chairs or dropped else placed
    notes = []
    if venue not in RECIPES:
        notes.append(
            f"No layout recipe exists for '{venue}', so a general one was used."
        )
    if seats and placed < seats:
        notes.append(
            f"Only {placed} of {seats} seats fit while keeping a {min_aisle:g} m passage "
            "everywhere; a larger room or fewer other items would seat more."
        )
    if dropped:
        notes.append("Left out because they did not fit: " + ", ".join(dropped) + ".")
    if plan.missing:
        notes.append(f"No room was found for: {', '.join(plan.missing)}.")
    note = " ".join(notes) or None
    return scene, {
        "venue": kind,
        "requested_venue": venue,
        "seats_requested": seats,
        "seats_placed": placed,
        "dropped": dropped,
        "note": note,
    }

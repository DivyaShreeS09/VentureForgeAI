"""A 3D design scene as plain data, with the rules that keep it physically sensible.

Units are metres. The floor is the X-Z plane with X to the east and Z to the south, Y is up,
and the room's north-west corner is the origin. An object's position is the centre of its
footprint and `rotation` turns it clockwise seen from above, in degrees (0 faces south). The
browser renders with `rotation.y = -radians(rotation)`, which gives the same footprint.

Nothing here knows about a venue type; layouts and the catalogue live in `design_layouts`.
Every change is an operation checked before it is applied, so a model's suggestion can only
ever become a valid scene or a stated refusal.
"""

import math
from collections import deque
from collections.abc import Callable
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import BaseModel, Field, ValidationError, model_validator

EPS = 1e-3
MAX_OBJECTS = 300
WALL_NAMES = ("north", "east", "south", "west")
Material = Literal["wood", "metal", "plastic", "fabric", "stone", "glass", "paint"]
CostSource = Literal["user_entered", "estimate", "quote"]
Size = Annotated[float, Field(ge=0.02, le=60)]


class Cost(BaseModel):
    amount: float = Field(ge=0, le=1e10)
    source: CostSource = "user_entered"


class SceneObject(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    asset: str = Field(min_length=1, max_length=40)
    label: str = Field(default="", max_length=80)
    x: float = Field(ge=-100, le=100)
    z: float = Field(ge=-100, le=100)
    # Height of the object's underside above the floor (a machine on a counter, a pendant light).
    elevation: float = Field(default=0, ge=0, le=20)
    rotation: float = Field(default=0, ge=-360, le=360)
    w: Size
    d: Size
    h: Size
    color: str = Field(default="#b8b8b8", pattern=r"^#[0-9a-fA-F]{6}$")
    material: Material = "wood"
    cost: Cost | None = None
    # The name of the procurement item this object is one unit of, so it is never counted twice.
    procurement_item: str | None = Field(default=None, max_length=80)
    # Set once a person has placed or changed the object; generators leave such objects alone.
    user_edited: bool = False
    # Things people walk around freely (rugs) or that hang overhead are not obstacles.
    solid: bool = True
    # A realistic model keeps its own colours unless the person asks for theirs.
    recolor: bool = False


class Opening(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    kind: Literal["door", "window"]
    wall: Literal["north", "east", "south", "west"]
    # Centre of the opening along its wall, in metres from the wall's start (north and south walls
    # start at the west end, east and west walls at the north end).
    offset: float = Field(ge=0, le=60)
    width: Size = 1.0
    height: Size = 2.1
    sill: float = Field(default=0, ge=0, le=5)


class Zone(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=60)
    x: float
    z: float
    w: Size
    d: Size


Finish = Literal["plain", "wood", "tile", "concrete", "carpet"]


class Room(BaseModel):
    width: float = Field(ge=1, le=60)
    depth: float = Field(ge=1, le=60)
    height: float = Field(default=3.0, ge=2, le=12)
    floor_color: str = Field(default="#8a7966", pattern=r"^#[0-9a-fA-F]{6}$")
    wall_color: str = Field(default="#e8e2d6", pattern=r"^#[0-9a-fA-F]{6}$")
    floor_finish: Finish = "plain"


class Scene(BaseModel):
    room: Room
    objects: list[SceneObject] = Field(default_factory=list, max_length=MAX_OBJECTS)
    openings: list[Opening] = Field(default_factory=list, max_length=40)
    zones: list[Zone] = Field(default_factory=list, max_length=20)
    # The narrowest passage people need, in metres.
    min_aisle: float = Field(default=0.8, ge=0.4, le=2.0)
    venue: str = Field(default="generic", max_length=40)

    @model_validator(mode="after")
    def _unique_ids(self):
        ids = [o.id for o in self.objects] + [o.id for o in self.openings]
        if len(ids) != len(set(ids)):
            raise ValueError("object and opening ids must be unique")
        return self


# ---- geometry -----------------------------------------------------------------------------


def corners(o: SceneObject) -> list[tuple[float, float]]:
    """The footprint's four corners (x, z)."""
    a = math.radians(o.rotation)
    ux, uz = math.cos(a), math.sin(a)
    vx, vz = -math.sin(a), math.cos(a)
    hw, hd = o.w / 2, o.d / 2
    return [
        (o.x + sx * hw * ux + sz * hd * vx, o.z + sx * hw * uz + sz * hd * vz)
        for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))
    ]


def _axes(pts):
    for i in range(2):
        ex, ez = pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]
        n = math.hypot(ex, ez) or 1.0
        yield (-ez / n, ex / n)


def _project(pts, axis):
    values = [p[0] * axis[0] + p[1] * axis[1] for p in pts]
    return min(values), max(values)


def polygons_overlap(a, b, margin: float = EPS) -> bool:
    """Separating-axis test for two convex quadrilaterals; touching edges do not overlap."""
    for axis in [*_axes(a), *_axes(b)]:
        lo_a, hi_a = _project(a, axis)
        lo_b, hi_b = _project(b, axis)
        if hi_a <= lo_b + margin or hi_b <= lo_a + margin:
            return False
    return True


def vertical_overlap(a: SceneObject, b: SceneObject) -> bool:
    return (
        a.elevation < b.elevation + b.h - EPS and b.elevation < a.elevation + a.h - EPS
    )


def collides(a: SceneObject, b: SceneObject) -> bool:
    return (
        a.solid
        and b.solid
        and vertical_overlap(a, b)
        # Too far apart to touch at any rotation: the usual case, and much cheaper to test.
        and math.hypot(a.x - b.x, a.z - b.z)
        < (math.hypot(a.w, a.d) + math.hypot(b.w, b.d)) / 2
        and polygons_overlap(corners(a), corners(b))
    )


def inside_room(o: SceneObject, room: Room) -> bool:
    return all(
        -EPS <= x <= room.width + EPS and -EPS <= z <= room.depth + EPS
        for x, z in corners(o)
    )


def point_to_polygon(px: float, pz: float, pts) -> float:
    """Distance from a point to a convex polygon (0 when inside)."""
    inside = True
    best = math.inf
    for i in range(4):
        (x1, z1), (x2, z2) = pts[i], pts[(i + 1) % 4]
        ex, ez = x2 - x1, z2 - z1
        length2 = ex * ex + ez * ez or 1e-12
        t = max(0.0, min(1.0, ((px - x1) * ex + (pz - z1) * ez) / length2))
        best = min(best, math.hypot(px - (x1 + t * ex), pz - (z1 + t * ez)))
        if (ex * (pz - z1) - ez * (px - x1)) < 0:
            inside = False
    return 0.0 if inside else best


def door_rect(
    opening: Opening, room: Room, depth: float
) -> tuple[float, float, float, float]:
    """The floor in front of a door that must stay clear, as (x0, z0, x1, z1)."""
    half = opening.width / 2
    lo, hi = opening.offset - half, opening.offset + half
    if opening.wall == "north":
        return lo, 0, hi, depth
    if opening.wall == "south":
        return lo, room.depth - depth, hi, room.depth
    if opening.wall == "west":
        return 0, lo, depth, hi
    return room.width - depth, lo, room.width, hi


def _rect_pts(r):
    x0, z0, x1, z1 = r
    return [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]


def opening_fits(opening: Opening, room: Room) -> bool:
    length = room.width if opening.wall in ("north", "south") else room.depth
    half = opening.width / 2
    return (
        opening.offset - half >= -EPS
        and opening.offset + half <= length + EPS
        and (opening.height <= room.height + EPS)
    )


# ---- checking -----------------------------------------------------------------------------


class Issue(BaseModel):
    severity: Literal["error", "warning"]
    code: str
    message: str
    ids: list[str] = Field(default_factory=list)


@lru_cache(maxsize=2048)
def _cells_near(pts: tuple, radius: float, step: float) -> list[tuple[int, int]]:
    """Grid cells closer than `radius` to a footprint. Remembered, because placing one object
    checks the same room many times over."""
    xs, zs = [p[0] for p in pts], [p[1] for p in pts]
    return [
        (i, j)
        for i in range(
            int((min(xs) - radius) / step), int((max(xs) + radius) / step) + 1
        )
        for j in range(
            int((min(zs) - radius) / step), int((max(zs) + radius) / step) + 1
        )
        if point_to_polygon((i + 0.5) * step, (j + 0.5) * step, pts) < radius
    ]


def _walk_grid(scene: Scene, step: float = 0.1):
    """Cells people can stand in, reachable from a door, given the narrowest passage."""
    room = scene.room
    nx, nz = max(1, int(room.width / step)), max(1, int(room.depth / step))
    radius = scene.min_aisle / 2
    blocked = [[False] * nz for _ in range(nx)]
    for o in scene.objects:
        if not o.solid or o.elevation >= 1.8:
            continue
        for i, j in _cells_near(tuple(corners(o)), radius, step):
            if 0 <= i < nx and 0 <= j < nz:
                blocked[i][j] = True
    starts = []
    for opening in scene.openings:
        if opening.kind != "door":
            continue
        x0, z0, x1, z1 = door_rect(opening, room, max(opening.width, 0.9))
        for i in range(max(0, int(x0 / step)), min(nx, int(x1 / step) + 1)):
            for j in range(max(0, int(z0 / step)), min(nz, int(z1 / step) + 1)):
                if not blocked[i][j]:
                    starts.append((i, j))
    # People stand inside the walls, so a cell within `radius` of a wall is fine to reach but
    # not to count as free passage; walls are not treated as obstacles here.
    seen = set(starts)
    queue = deque(starts)
    while queue:
        i, j = queue.popleft()
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            a, b = i + di, j + dj
            if 0 <= a < nx and 0 <= b < nz and not blocked[a][b] and (a, b) not in seen:
                seen.add((a, b))
                queue.append((a, b))
    return seen, step, bool(starts)


def check(scene: Scene) -> list[Issue]:
    issues: list[Issue] = []
    room = scene.room
    for o in scene.objects:
        if not inside_room(o, room):
            issues.append(
                Issue(
                    severity="error",
                    code="out_of_bounds",
                    message=f"{o.label or o.asset} reaches outside the room.",
                    ids=[o.id],
                )
            )
    for i, a in enumerate(scene.objects):
        for b in scene.objects[i + 1 :]:
            if collides(a, b):
                issues.append(
                    Issue(
                        severity="error",
                        code="overlap",
                        message=f"{a.label or a.asset} overlaps {b.label or b.asset}.",
                        ids=[a.id, b.id],
                    )
                )
    for opening in scene.openings:
        if not opening_fits(opening, room):
            issues.append(
                Issue(
                    severity="error",
                    code="opening_out_of_wall",
                    message=f"The {opening.kind} does not fit on the {opening.wall} wall.",
                    ids=[opening.id],
                )
            )
            continue
        if opening.kind != "door":
            continue
        clear = _rect_pts(door_rect(opening, room, max(opening.width, 0.9)))
        for o in scene.objects:
            if o.solid and o.elevation < 2.0 and polygons_overlap(corners(o), clear):
                issues.append(
                    Issue(
                        severity="error",
                        code="blocks_door",
                        message=f"{o.label or o.asset} blocks the door.",
                        ids=[o.id, opening.id],
                    )
                )
    if not any(op.kind == "door" for op in scene.openings):
        issues.append(
            Issue(severity="warning", code="no_door", message="The room has no door.")
        )
    elif not any(i.severity == "error" for i in issues):
        reachable, step, has_start = _walk_grid(scene)
        if has_start:
            reach = scene.min_aisle / 2 + 0.45
            for o in scene.objects:
                if not o.solid or o.elevation >= 1.8 or o.asset.startswith("_"):
                    continue
                pts = corners(o)
                x_lo = int((min(p[0] for p in pts) - reach) / step)
                x_hi = int((max(p[0] for p in pts) + reach) / step)
                z_lo = int((min(p[1] for p in pts) - reach) / step)
                z_hi = int((max(p[1] for p in pts) + reach) / step)
                found = any(
                    (i, j) in reachable
                    and point_to_polygon((i + 0.5) * step, (j + 0.5) * step, pts)
                    <= reach
                    for i in range(x_lo, x_hi + 1)
                    for j in range(z_lo, z_hi + 1)
                )
                if not found:
                    issues.append(
                        Issue(
                            severity="error",
                            code="unreachable",
                            message=(
                                f"{o.label or o.asset} cannot be reached from the door "
                                f"with a {scene.min_aisle:g} m passage."
                            ),
                            ids=[o.id],
                        )
                    )
    return issues


def errors(issues: list[Issue]) -> set[tuple[str, tuple[str, ...]]]:
    return {(i.code, tuple(sorted(i.ids))) for i in issues if i.severity == "error"}


# ---- operations ---------------------------------------------------------------------------


class AddObject(BaseModel):
    op: Literal["add_object"]
    asset: str
    x: float | None = None
    z: float | None = None
    rotation: float = 0
    w: Size | None = None
    d: Size | None = None
    h: Size | None = None
    elevation: float | None = Field(default=None, ge=0, le=20)
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    material: Material | None = None
    label: str | None = Field(default=None, max_length=80)


class MoveObject(BaseModel):
    op: Literal["move_object"]
    id: str
    x: float | None = None
    z: float | None = None
    # A named place instead of coordinates; the nearest free spot there is used.
    to: Literal["entrance", "back_wall"] | None = None


class RotateObject(BaseModel):
    op: Literal["rotate_object"]
    id: str
    rotation: float = Field(ge=-360, le=360)


class ResizeObject(BaseModel):
    op: Literal["resize_object"]
    id: str
    w: Size | None = None
    d: Size | None = None
    h: Size | None = None


class RemoveObject(BaseModel):
    op: Literal["remove_object"]
    id: str


class DuplicateObject(BaseModel):
    op: Literal["duplicate_object"]
    id: str
    dx: float | None = None
    dz: float | None = None


class StyleObject(BaseModel):
    op: Literal["set_style"]
    id: str
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    material: Material | None = None
    label: str | None = Field(default=None, max_length=80)
    recolor: bool | None = None


class ReplaceObject(BaseModel):
    op: Literal["replace_object"]
    id: str
    asset: str


class SetCost(BaseModel):
    op: Literal["set_cost"]
    id: str
    amount: float | None = Field(default=None, ge=0, le=1e10)
    source: CostSource = "user_entered"
    procurement_item: str | None = Field(default=None, max_length=80)


class SetRoom(BaseModel):
    op: Literal["set_room"]
    width: float | None = Field(default=None, ge=1, le=60)
    depth: float | None = Field(default=None, ge=1, le=60)
    height: float | None = Field(default=None, ge=2, le=12)
    floor_color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    wall_color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    floor_finish: Finish | None = None


class AddSeating(BaseModel):
    op: Literal["add_seating"]
    seats: int = Field(ge=1, le=60)


class SetOpening(BaseModel):
    op: Literal["set_opening"]
    id: str | None = None
    kind: Literal["door", "window"] = "window"
    wall: Literal["north", "east", "south", "west"]
    offset: float = Field(ge=0, le=60)
    width: Size | None = None


class RemoveOpening(BaseModel):
    op: Literal["remove_opening"]
    id: str


Operation = Annotated[
    AddObject
    | MoveObject
    | RotateObject
    | ResizeObject
    | RemoveObject
    | DuplicateObject
    | StyleObject
    | ReplaceObject
    | SetCost
    | SetRoom
    | AddSeating
    | SetOpening
    | RemoveOpening,
    Field(discriminator="op"),
]


class OperationList(BaseModel):
    operations: list[Operation] = Field(max_length=40)


class Refusal(BaseModel):
    operation: dict
    reason: str


class Outcome(BaseModel):
    scene: Scene
    applied: list[str] = Field(default_factory=list)
    refused: list[Refusal] = Field(default_factory=list)
    issues: list[Issue] = Field(default_factory=list)


def parse_operations(raw: list) -> tuple[list[Operation], list[Refusal]]:
    """Operations that match the schema, and a refusal for each that does not."""
    good, bad = [], []
    for item in raw:
        try:
            good.append(
                OperationList.model_validate({"operations": [item]}).operations[0]
            )
        except ValidationError as exc:
            first = exc.errors()[0]
            reason = f"{'.'.join(str(p) for p in first['loc'][2:])}: {first['msg']}"
            bad.append(
                Refusal(operation=item if isinstance(item, dict) else {}, reason=reason)
            )
    return good, bad


def find_spot(
    scene: Scene,
    w: float,
    d: float,
    near: tuple[float, float],
    elevation: float = 0,
    h: float = 0.8,
    margin: float = 0.05,
    accept: Callable[[float, float, float], bool] | None = None,
    allowed: Callable[[float, float], bool] | None = None,
) -> tuple[float, float, float] | None:
    """The free position (x, z, rotation) closest to `near` where a w x d object fits inside
    the room without colliding or blocking a door, trying 0 and 90 degrees. `accept` can
    reject a position that is free but no good (for example one nobody could walk to)."""
    room = scene.room
    probe = SceneObject(
        id="_probe", asset="_probe", x=0, z=0, w=w, d=d, h=h, elevation=elevation
    )
    doors = [
        _rect_pts(door_rect(op, room, max(op.width, 0.9)))
        for op in scene.openings
        if op.kind == "door"
    ]
    # What the object, grown by the margin, could touch; the footprints never change.
    grown = probe.model_copy(update={"w": w + 2 * margin, "d": d + 2 * margin})
    reach = math.hypot(grown.w, grown.d) / 2
    around = [
        (o.x, o.z, reach + math.hypot(o.w, o.d) / 2, corners(o))
        for o in scene.objects
        if o.solid and vertical_overlap(grown, o)
    ]
    step = 0.1
    spots = [
        (math.hypot(i * step - near[0], j * step - near[1]), i * step, j * step, rot)
        for rot in (0, 90)
        for i in range(int(room.width / step) + 1)
        for j in range(int(room.depth / step) + 1)
    ]
    rejected = 0
    # Nearest first, so that only as many are examined as it takes to find one.
    for _, x, z, rot in sorted(spots, key=lambda c: c[0]):
        for o in (probe, grown):
            o.x, o.z, o.rotation = x, z, rot
        if not inside_room(probe, room) or (allowed and not allowed(x, z)):
            continue
        poly = corners(probe)
        if any(polygons_overlap(poly, door) for door in doors):
            continue
        poly = corners(grown)
        if any(
            math.hypot(x - ox, z - oz) < near_enough and polygons_overlap(poly, pts)
            for ox, oz, near_enough, pts in around
        ):
            continue
        if accept is None or accept(x, z, rot):
            return x, z, rot
        rejected += 1
        if rejected >= 40:
            break
    return None


def _adds_no_errors(scene: Scene, extra: list[SceneObject], known: set | None = None):
    trial = scene.model_copy(update={"objects": [*scene.objects, *extra]})
    known = errors(check(scene)) if known is None else known
    return not errors(check(trial)) - known


def _stands_on(item: SceneObject, base: SceneObject) -> bool:
    """Whether `item` stands on `base`, as a coffee machine does on a counter."""
    if (
        item.elevation < 0.2
        or abs(item.elevation - (base.elevation + base.h)) > 0.06
        or item.id == base.id
    ):
        return False
    a = math.radians(base.rotation)
    dx, dz = item.x - base.x, item.z - base.z
    return (
        abs(dx * math.cos(a) + dz * math.sin(a)) <= base.w / 2
        and abs(dz * math.cos(a) - dx * math.sin(a)) <= base.d / 2
    )


def _with_load(
    before: SceneObject, after: SceneObject, load: list[SceneObject]
) -> list[SceneObject]:
    """`after`, and what stood on `before`, moved, turned and raised along with it."""
    turned = after.rotation - before.rotation
    a = math.radians(turned)
    rise = after.elevation + after.h - before.elevation - before.h
    moved = [after]
    for o in load:
        dx, dz = o.x - before.x, o.z - before.z
        moved.append(
            o.model_copy(
                update={
                    "x": round(after.x + dx * math.cos(a) - dz * math.sin(a), 3),
                    "z": round(after.z + dx * math.sin(a) + dz * math.cos(a), 3),
                    "rotation": (o.rotation + turned) % 360,
                    "elevation": max(0.0, round(o.elevation + rise, 3)),
                    "user_edited": True,
                }
            )
        )
    return moved


def _replace_with_load(scene: Scene, after: SceneObject) -> None:
    """Put the changed object back, taking along whatever stands on it."""
    before = _find(scene, after.id)
    load = [o for o in scene.objects if _stands_on(o, before)]
    new = {o.id: o for o in _with_load(before, after, load)}
    scene.objects = [new.get(o.id, o) for o in scene.objects]


def _door_point(scene: Scene) -> tuple[float, float]:
    for op in scene.openings:
        if op.kind == "door":
            if op.wall == "north":
                return op.offset, 0
            if op.wall == "south":
                return op.offset, scene.room.depth
            if op.wall == "west":
                return 0, op.offset
            return scene.room.width, op.offset
    return scene.room.width / 2, scene.room.depth


def _next_id(scene: Scene, stem: str) -> str:
    taken = {o.id for o in scene.objects} | {o.id for o in scene.openings}
    n = 1
    while f"{stem}-{n}" in taken:
        n += 1
    return f"{stem}-{n}"


def _find(scene: Scene, ident: str) -> SceneObject:
    for o in scene.objects:
        if o.id == ident:
            return o
    raise KeyError(f"There is no object '{ident}'.")


def _apply(scene: Scene, op, catalogue) -> str:
    """Apply one operation in place and describe it. Raises KeyError or ValueError to refuse."""
    if isinstance(op, AddObject):
        spec = catalogue.get(op.asset)
        if spec is None:
            raise KeyError(f"There is no asset '{op.asset}' in the catalogue.")
        obj = spec.make(_next_id(scene, op.asset))
        updates = {
            k: v
            for k, v in op.model_dump(exclude={"op", "asset", "x", "z"}).items()
            if v is not None
        }
        obj = obj.model_copy(update={**updates, "user_edited": True})
        if op.x is None or op.z is None:
            spot = find_spot(
                scene,
                obj.w,
                obj.d,
                _door_point(scene),
                obj.elevation,
                obj.h,
                margin=scene.min_aisle / 2,
                accept=lambda x, z, rot: _adds_no_errors(
                    scene, [obj.model_copy(update={"x": x, "z": z, "rotation": rot})]
                ),
            )
            if spot is None:
                raise ValueError(
                    f"There is no free space for a {obj.label or obj.asset}."
                )
            obj = obj.model_copy(
                update={"x": spot[0], "z": spot[1], "rotation": spot[2]}
            )
        else:
            obj = obj.model_copy(update={"x": op.x, "z": op.z})
        if len(scene.objects) >= MAX_OBJECTS:
            raise ValueError("The scene has reached its object limit.")
        scene.objects.append(obj)
        return f"Added {obj.label or obj.asset}."
    if isinstance(op, MoveObject):
        obj = _find(scene, op.id)
        if op.to:
            target = (
                _door_point(scene)
                if op.to == "entrance"
                else (scene.room.width / 2, 0.0)
            )
            load = [o for o in scene.objects if _stands_on(o, obj)]
            lifted = {obj.id, *(o.id for o in load)}
            others = scene.model_copy(
                update={"objects": [o for o in scene.objects if o.id not in lifted]}
            )
            known = errors(check(scene))

            def reachable(x: float, z: float, rot: float) -> bool:
                at = obj.model_copy(update={"x": x, "z": z, "rotation": rot})
                return _adds_no_errors(others, _with_load(obj, at, load), known)

            # A clear passage all round if there is room, otherwise closer to its neighbours.
            spot = next(
                (
                    found
                    for margin in (scene.min_aisle / 2, 0.05)
                    if (
                        found := find_spot(
                            others,
                            obj.w,
                            obj.d,
                            target,
                            obj.elevation,
                            obj.h,
                            margin=margin,
                            accept=reachable,
                        )
                    )
                ),
                None,
            )
            if spot is None:
                place = "near the entrance" if op.to == "entrance" else "at the back"
                raise ValueError(
                    f"There is no free space {place} that keeps everything reachable."
                )
            change = dict(zip(("x", "z", "rotation"), spot, strict=True))
        elif op.x is not None and op.z is not None:
            change = {"x": op.x, "z": op.z}
        else:
            raise ValueError("A move needs x and z, or a named place.")
        _replace_with_load(
            scene, obj.model_copy(update={**change, "user_edited": True})
        )
        return f"Moved {obj.label or obj.asset}."
    if isinstance(op, RotateObject):
        obj = _find(scene, op.id)
        _replace_with_load(
            scene,
            obj.model_copy(update={"rotation": op.rotation, "user_edited": True}),
        )
        return f"Rotated {obj.label or obj.asset}."
    if isinstance(op, ResizeObject):
        obj = _find(scene, op.id)
        size = op.model_dump(include={"w", "d", "h"}, exclude_none=True)
        new = obj.model_copy(update={**size, "user_edited": True})
        if (new.w, new.d, new.h) == (obj.w, obj.d, obj.h):
            raise ValueError(f"{obj.label or obj.asset} already has that size.")
        _replace_with_load(scene, new)
        return (
            f"Resized {obj.label or obj.asset} from {obj.w:g} x {obj.d:g} x {obj.h:g} m "
            f"to {new.w:g} x {new.d:g} x {new.h:g} m (width x depth x height)."
        )
    if isinstance(op, RemoveObject):
        obj = _find(scene, op.id)
        scene.objects.remove(obj)
        return f"Removed {obj.label or obj.asset}."
    if isinstance(op, DuplicateObject):
        src = _find(scene, op.id)
        copy_ = src.model_copy(
            update={"id": _next_id(scene, src.asset), "user_edited": True}
        )
        if op.dx is not None or op.dz is not None:
            copy_.x, copy_.z = src.x + (op.dx or 0), src.z + (op.dz or 0)
        else:
            spot = find_spot(
                scene,
                src.w,
                src.d,
                (src.x, src.z),
                src.elevation,
                src.h,
                margin=scene.min_aisle / 2,
            )
            if spot is None:
                raise ValueError(
                    f"There is no free space for another {src.label or src.asset}."
                )
            copy_.x, copy_.z, copy_.rotation = spot
        scene.objects.append(copy_)
        return f"Duplicated {src.label or src.asset}."
    if isinstance(op, StyleObject):
        obj = _find(scene, op.id)
        for key in ("color", "material", "label", "recolor"):
            value = getattr(op, key)
            if value is not None:
                setattr(obj, key, value)
        obj.user_edited = True
        return f"Restyled {obj.label or obj.asset}."
    if isinstance(op, ReplaceObject):
        obj = _find(scene, op.id)
        spec = catalogue.get(op.asset)
        if spec is None:
            raise KeyError(f"There is no asset '{op.asset}' in the catalogue.")
        was = obj.label or obj.asset
        # Position, turn, price and procurement link stay; the look and size are the new asset's.
        fresh = spec.make(obj.id).model_copy(
            update={
                "x": obj.x,
                "z": obj.z,
                "rotation": obj.rotation,
                "cost": obj.cost,
                "procurement_item": obj.procurement_item,
                "user_edited": True,
            }
        )
        scene.objects[scene.objects.index(obj)] = fresh
        return f"Replaced {was} with {fresh.label}."
    if isinstance(op, SetCost):
        obj = _find(scene, op.id)
        obj.cost = (
            None if op.amount is None else Cost(amount=op.amount, source=op.source)
        )
        if op.procurement_item is not None:
            obj.procurement_item = op.procurement_item or None
        return f"Set the cost of {obj.label or obj.asset}."
    if isinstance(op, SetRoom):
        for key in (
            "width",
            "depth",
            "height",
            "floor_color",
            "wall_color",
            "floor_finish",
        ):
            value = getattr(op, key)
            if value is not None:
                setattr(scene.room, key, value)
        return "Changed the room."
    if isinstance(op, AddSeating):
        return _add_seating(scene, op.seats, catalogue)
    if isinstance(op, SetOpening):
        existing = next((o for o in scene.openings if o.id == op.id), None)
        width = op.width or (1.0 if op.kind == "door" else 1.2)
        if existing:
            existing.wall, existing.offset, existing.width = op.wall, op.offset, width
            return f"Moved the {existing.kind}."
        scene.openings.append(
            Opening(
                id=_next_id(scene, op.kind),
                kind=op.kind,
                wall=op.wall,
                offset=op.offset,
                width=width,
                height=2.1 if op.kind == "door" else 1.2,
                sill=0 if op.kind == "door" else 0.9,
            )
        )
        return f"Added a {op.kind}."
    if isinstance(op, RemoveOpening):
        found = next((o for o in scene.openings if o.id == op.id), None)
        if found is None:
            raise KeyError(f"There is no opening '{op.id}'.")
        scene.openings.remove(found)
        return f"Removed the {found.kind}."
    raise ValueError("Unknown operation.")


# How far into the room generated layouts keep the way in from a door open.
_ENTRY_DEPTH = 1.8


def add_tables_for_two(
    scene: Scene, seats: int, catalogue, near: tuple[float, float], by_person: bool
) -> int:
    """Tables for two with their chairs, in the free spots closest to `near` that people can
    still walk to, never in a kitchen. Returns the seats placed, perhaps fewer than asked."""
    table, chair = catalogue.get("table_2"), catalogue.get("chair")
    if table is None or chair is None:
        raise KeyError("The catalogue has no table and chair to seat people with.")
    kept_free = [
        (k.x, k.z, k.x + k.w, k.z + k.d) for k in scene.zones if k.id == "kitchen"
    ]
    if not by_person:
        # A table facing the door would be the first thing in every customer's way.
        half = table.w / 2
        for op in scene.openings:
            if op.kind == "door":
                x0, z0, x1, z1 = door_rect(op, scene.room, _ENTRY_DEPTH)
                kept_free.append((x0 - half, z0 - half, x1 + half, z1 + half))

    def public(x: float, z: float) -> bool:
        return not any(x0 <= x <= x1 and z0 <= z <= z1 for x0, z0, x1, z1 in kept_free)

    placed = 0
    while placed < seats:
        t = table.make(_next_id(scene, "table_2"))
        chair_d = chair.make("c").d

        def seating(x: float, z: float, rot: float) -> list[SceneObject]:
            tbl = t.model_copy(
                update={"x": x, "z": z, "rotation": rot, "user_edited": by_person}
            )
            made = [tbl]
            a = math.radians(rot)
            offset = t.d / 2 + chair_d / 2 + 0.05
            taken = scene.model_copy(update={"objects": [*scene.objects, tbl]})
            for side in (-1, 1):
                # Chairs sit on either long side of the table and face it.
                c = chair.make(_next_id(taken, "chair")).model_copy(
                    update={
                        "x": x - side * offset * math.sin(a),
                        "z": z + side * offset * math.cos(a),
                        "rotation": rot + (180 if side == 1 else 0),
                        "user_edited": by_person,
                    }
                )
                made.append(c)
                taken.objects.append(c)
            return made

        # A clear passage all round if there is room, otherwise close together: `accept`
        # still refuses a spot that nobody could reach.
        known = errors(check(scene))
        spot = next(
            (
                found
                for margin in (scene.min_aisle / 2, 0.1)
                if (
                    found := find_spot(
                        scene,
                        t.w,
                        t.d + 2 * (chair_d + 0.05),
                        near,
                        0,
                        t.h,
                        margin=margin,
                        accept=lambda x, z, rot: _adds_no_errors(
                            scene, seating(x, z, rot), known
                        ),
                        allowed=public,
                    )
                )
            ),
            None,
        )
        if spot is None:
            break
        scene.objects.extend(seating(*spot))
        placed += 2
    return placed


def _add_seating(scene: Scene, seats: int, catalogue) -> str:
    middle = (scene.room.width / 2, scene.room.depth / 2)
    placed = add_tables_for_two(scene, seats, catalogue, middle, by_person=True)
    if placed < seats:
        raise ValueError(
            f"Only {placed} of {seats} seats fit while keeping a "
            f"{scene.min_aisle:g} m passage."
        )
    return f"Added seating for {seats}."


def apply_operations(scene: Scene, operations: list, catalogue) -> Outcome:
    """Apply operations one at a time. An operation is refused, and leaves the scene as it was,
    when it is invalid or makes the scene worse than it was before it."""
    working = scene.model_copy(deep=True)
    applied: list[str] = []
    refused: list[Refusal] = []
    baseline = errors(check(working))
    for op in operations:
        trial = working.model_copy(deep=True)
        try:
            message = _apply(trial, op, catalogue)
            trial = Scene.model_validate(trial.model_dump())
        except (KeyError, ValueError, ValidationError) as exc:
            reason = (
                exc.args[0] if isinstance(exc, KeyError) else str(exc).splitlines()[0]
            )
            refused.append(Refusal(operation=op.model_dump(), reason=str(reason)))
            continue
        after = errors(check(trial))
        new = after - baseline
        if new:
            code = sorted(new)[0][0]
            reason = next(i.message for i in check(trial) if i.code == code)
            refused.append(Refusal(operation=op.model_dump(), reason=reason))
            continue
        working, baseline = trial, after
        applied.append(message)
    return Outcome(
        scene=working, applied=applied, refused=refused, issues=check(working)
    )

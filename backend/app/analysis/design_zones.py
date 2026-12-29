"""A first room for a venue no recipe knows: a pottery studio, a grooming salon, a lab.

The brief names the venue's areas and what stands in each, with real sizes. Code decides every
position: areas run from the entrance to the back, things that belong at a wall touch one, and
the rest keep a passage between them. What does not fit is reported, never forced in."""

import math
import re
from typing import Literal

from pydantic import BaseModel, Field

from app.analysis.design_layouts import CATALOGUE, Plan, _zone, empty_room
from app.analysis.design_scene import Scene, SceneObject, check, errors, find_spot

Form = Literal[
    "table", "desk", "counter", "shelf", "cabinet", "bed", "bench", "sofa", "machine",
    "round_machine", "tub", "mat", "screen", "board", "plant",
]  # fmt: skip
_DRAWN = {
    "table": "workbench", "desk": "desk", "counter": "counter", "shelf": "rack",
    "cabinet": "cabinet", "bed": "exam_bed", "bench": "bench", "sofa": "sofa",
    "machine": "machine", "round_machine": "round_machine", "tub": "tub", "mat": "rug",
    "screen": "partition", "board": "whiteboard", "plant": "plant",
    "bike_stand": "repair_stand",  # set by code below; the model is not offered it
}  # fmt: skip
_WORKED_AT = {"table", "desk", "counter", "machine", "round_machine"}
_SEAT_ROOM = 0.6  # a stool in front of a station, with the knees under it


class Fitting(BaseModel):
    """One kind of thing in an area. Every field is asked for, so none is left to chance."""

    name: str = Field(min_length=1, max_length=40)
    count: int = Field(ge=1, le=12)
    looks_like: Form
    width_m: float = Field(ge=0.2, le=6)
    depth_m: float = Field(ge=0.1, le=4)
    height_m: float = Field(ge=0.02, le=3)
    against_wall: bool
    # Someone sits at it to work, so each one gets a stool.
    seat_at_it: bool


class Area(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    where: Literal["entrance", "middle", "back"]
    fittings: list[Fitting] = Field(max_length=6)


def describes_a_venue(areas: list[Area]) -> bool:
    return sum(len(a.fittings) for a in areas) >= 3


_BIKE_STAND = re.compile(r"\b(repair|work|bike|bicycle|cycle) ?stands?\b", re.I)


def with_bike_stands(areas: list[Area], venue_text: str) -> list[Area]:
    """A stand in a bicycle workshop holds a bicycle at chest height. The model gives it the
    size and look of a cabinet."""
    if not re.search(r"\b(bike|bicycle|cycle)s?\b", venue_text, re.I):
        return areas
    stand = CATALOGUE["repair_stand"]
    return [
        area.model_copy(
            update={
                "fittings": [
                    f.model_copy(
                        update={
                            "looks_like": "bike_stand",
                            "width_m": stand.w,
                            "depth_m": stand.d,
                            "height_m": stand.h,
                            "against_wall": False,
                        }
                    )
                    if _BIKE_STAND.search(f.name)
                    else f
                    for f in area.fittings
                ]
            }
        )
        for area in areas
    ]


def _object(plan: Plan, f: Fitting) -> SceneObject:
    known = {c.label.casefold(): c.id for c in CATALOGUE.values()}
    name = f.name.strip()
    if f.count > 1 and not name.endswith("ss"):
        name = name.removesuffix("s")
    asset = known.get(name.casefold()) or _DRAWN[f.looks_like]
    n = plan.counts[asset] = plan.counts.get(asset, 0) + 1
    return (
        CATALOGUE[asset]
        .make(f"{asset}-{n}")
        .model_copy(
            update={
                "label": name[:1].upper() + name[1:],
                "w": f.width_m,
                "d": f.depth_m,
                "h": min(f.height_m, plan.scene.room.height - 0.2),
                "solid": f.looks_like != "mat",
            }
        )
    )


def _rects(scene: Scene, areas: list[Area]) -> list[tuple[Area, tuple]]:
    """Each area's share of the floor: rows from back to entrance, sized by what they hold."""

    def load(area: Area) -> float:
        return 2 + 3 * sum(f.count * f.width_m * f.depth_m for f in area.fittings)

    W, D = scene.room.width, scene.room.depth
    rows = [[a for a in areas if a.where == w] for w in ("back", "middle", "entrance")]
    rows = [r for r in rows if r]
    total = sum(math.sqrt(sum(map(load, r))) for r in rows)
    found, z = [], 0.0
    for row in rows:
        depth = D * math.sqrt(sum(map(load, row))) / total
        x = 0.0
        for area in row:
            width = W * load(area) / sum(map(load, row))
            found.append((area, (x, z, width, depth)))
            x += width
        z += depth
    return found


def _aims(f: Fitting, rect: tuple, scene: Scene) -> list[tuple[float, float]]:
    """Where each copy would like to be: along the area's wall, or on an even grid."""
    x, z, w, d = rect
    W, D = scene.room.width, scene.room.depth
    n = f.count
    if f.against_wall:
        if z <= 0.01:
            return [(x + (i + 0.5) * w / n, 0) for i in range(n)]
        sides = [s for s, at in ((0, x <= 0.01), (W, x + w >= W - 0.01)) if at]
        if sides:
            each = math.ceil(n / len(sides))
            return [
                (sides[i % len(sides)], z + (i // len(sides) + 0.5) * d / each)
                for i in range(n)
            ]
        return [(x + (i + 0.5) * w / n, D) for i in range(n)]
    columns = min(n, max(1, round(math.sqrt(n * w / d))))
    rows = math.ceil(n / columns)
    return [
        (x + (i % columns + 0.5) * w / columns, z + (i // columns + 0.5) * d / rows)
        for i in range(n)
    ]


def _place(scene: Scene, o: SceneObject, aim, rect, wall: bool, seat: bool) -> bool:
    """Put `o` at the closest good place to `aim`, inside its area if it can be."""
    W, D = scene.room.width, scene.room.depth
    deep = o.d + (_SEAT_ROOM if seat else 0)
    known = errors(check(scene))

    def turned(x: float, z: float, rotation: float) -> list[SceneObject]:
        """The thing with its back to the wall, and its stool in front."""
        if rotation == 90:
            rotation = 270 if x < W / 2 else 90
        elif z > D / 2 and (wall or seat):
            rotation = 180
        a = math.radians(rotation)
        front = (-math.sin(a), math.cos(a))

        def at(out: float) -> dict:
            return {
                "x": round(x + out * front[0], 3),
                "z": round(z + out * front[1], 3),
                "rotation": rotation,
            }

        if not seat:
            return [o.model_copy(update=at(0))]
        stool = CATALOGUE["stool"].make(f"seat-{o.id}")
        h = min(0.5, o.h)
        return [
            o.model_copy(update=at(-_SEAT_ROOM / 2)),
            stool.model_copy(update={**at(deep / 2 - stool.d / 2), "h": max(h, 0.35)}),
        ]

    def good(x: float, z: float, rotation: float) -> bool:
        if wall:
            half = deep / 2
            gap = min(z, D - z) if rotation == 0 else min(x, W - x)
            if gap - half > 0.12:
                return False
        trial = scene.model_copy(
            update={"objects": [*scene.objects, *turned(x, z, rotation)]}
        )
        return not errors(check(trial)) - known

    def near_wall(x: float, z: float) -> bool:
        return not wall or min(x, W - x, z, D - z) <= max(o.w, deep) / 2 + 0.12

    def inside(x: float, z: float) -> bool:
        return (
            rect[0] - 0.2 <= x <= rect[0] + rect[2] + 0.2
            and rect[1] - 0.2 <= z <= rect[1] + rect[3] + 0.2
            and near_wall(x, z)
        )

    room = 0.06 if wall else scene.min_aisle * 0.75
    for allowed, margin in ((inside, room), (inside, 0.06), (near_wall, 0.06)):
        spot = find_spot(
            scene,
            o.w,
            deep,
            aim,
            o.elevation,
            o.h,
            margin,
            accept=good,
            allowed=allowed,
        )
        if spot:
            scene.objects += turned(*spot)
            return True
    return False


def generate(
    areas: list[Area], width: float, depth: float, venue: str, min_aisle: float
) -> tuple[Scene, dict]:
    scene = empty_room(venue, width, depth, min_aisle)
    plan = Plan(scene)
    left_out: list[str] = []
    placed = _rects(scene, areas)
    for n, (area, rect) in enumerate(placed):
        _zone(plan, f"area-{n + 1}", area.name, *rect)
    # Walls fill first, then the largest things, so that small ones go where there is room.
    jobs = [(f, rect) for area, rect in placed for f in area.fittings]
    jobs.sort(key=lambda j: (not j[0].against_wall, -j[0].width_m * j[0].depth_m))
    for f, rect in jobs:
        missed = sum(
            not _place(
                scene,
                _object(plan, f),
                aim,
                rect,
                f.against_wall,
                f.seat_at_it and f.looks_like in _WORKED_AT,
            )
            for aim in _aims(f, rect, scene)
        )
        if missed:
            left_out.append(f"{f.name} ×{missed}" if f.count > 1 else f.name)
    note = (
        f"No free place was found for: {', '.join(left_out)}. A larger room or fewer "
        "things would fit."
        if left_out
        else None
    )
    simple = sorted(
        {
            o.label
            for o in scene.objects
            if o.asset in ("machine", "round_machine", "tub", "workbench")
            and o.label != CATALOGUE[o.asset].label
        }
    )
    if simple:
        drawn = f"Drawn as plain shapes at a typical size, so check the real one: {', '.join(simple)}."
        note = f"{note} {drawn}" if note else drawn
    return scene, {"venue": venue, "note": note}


def names(text: str) -> set[str]:
    """Words of a name, for finding a thing asked for among those placed."""
    return {
        w[:-1] if len(w) > 3 and w.endswith("s") else w
        for w in re.findall(r"[a-z]+", text.casefold())
    }

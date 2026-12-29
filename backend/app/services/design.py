"""The design studio's saved scenes, proposals and bill of materials.

A scene is a versioned document. Anything generated or suggested is stored first as a pending
proposal; it becomes the saved scene only when a person approves it, and only if the scene has
not changed since the proposal was made.
"""

import json
import math
import re
import uuid
from collections import Counter
from typing import Literal

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.analysis import design_layouts, design_scene, design_zones, financial_model
from app.analysis.design_scene import Scene
from app.assistant import memory
from app.assistant.llm import ChatModel
from app.models.startup import Startup
from app.models.user import User
from app.schemas.venture_plans import VersionInfo
from app.services import documents, planning

SQFT_PER_SQM = 10.7639
ASPECT = 4 / 3


class StaleProposal(ValueError):
    pass


Area = Literal["lounge", "window_bar", "shared_table", "greenery"]


class Brief(BaseModel):
    """What a first layout is built from. The model fills this in; code places the objects."""

    venue: Literal[
        "bakery",
        "cafe",
        "restaurant",
        "retail",
        "office",
        "clinic",
        "workshop",
        "classroom",
        "generic",
    ] = "generic"
    width_m: float | None = Field(default=None, ge=2, le=40)
    depth_m: float | None = Field(default=None, ge=2, le=40)
    area_value: float | None = Field(default=None, gt=0, le=100000)
    area_unit: Literal["sqft", "sqm"] | None = None
    seats: int = Field(
        default=0,
        ge=0,
        le=100,
        description="Seats asked for. In an office, the desks; in a classroom, the students.",
    )
    kitchen: bool = True
    min_aisle_m: float = Field(default=0.8, ge=0.5, le=1.5)
    # Areas for guests in a cafe, bakery or restaurant.
    include: list[Area] = Field(default_factory=list, max_length=4)
    # What this venue in particular is made of, for places no recipe covers.
    areas: list[design_zones.Area] = Field(default_factory=list, max_length=5)

    model_config = {
        "json_schema_extra": lambda schema: schema.update(required=["venue", "areas"])
    }


def dimensions(brief: Brief) -> tuple[float, float] | None:
    """Width and depth in metres, from explicit sides or from an area. None when neither."""
    if brief.width_m and brief.depth_m:
        return brief.width_m, brief.depth_m
    if brief.area_value and brief.area_unit:
        area = brief.area_value / (SQFT_PER_SQM if brief.area_unit == "sqft" else 1)
        width = math.sqrt(area * ASPECT)
        return round(width, 2), round(area / width, 2)
    return None


# ---- documents ----------------------------------------------------------------------------


def _info(row) -> VersionInfo:
    return VersionInfo(
        version=row.version, created_at=row.created_at, summary=row.summary
    )


def current_scene(db: Session, startup_id: uuid.UUID) -> tuple[Scene, int] | None:
    row = documents.current(db, startup_id, "design_scene")
    return (Scene.model_validate(row.data), row.version) if row else None


def pending_proposal(db: Session, startup_id: uuid.UUID) -> dict | None:
    row = documents.current(db, startup_id, "design_proposal")
    if row is None or row.data.get("status") != "pending":
        return None
    return {**row.data, "version": row.version}


def view(db: Session, startup_id: uuid.UUID) -> dict:
    saved = documents.current(db, startup_id, "design_scene")
    scene = Scene.model_validate(saved.data) if saved else None
    return {
        "saved": _info(saved).model_dump(mode="json") if saved else None,
        "scene": scene.model_dump(mode="json") if scene else None,
        "issues": [i.model_dump() for i in design_scene.check(scene)] if scene else [],
        "versions": [
            _info(r).model_dump(mode="json")
            for r in documents.history(db, startup_id, "design_scene")
        ],
        "proposal": pending_proposal(db, startup_id),
        "bill": bill(db, startup_id, scene) if scene else None,
    }


def save_scene(
    db: Session,
    startup_id: uuid.UUID,
    user: User,
    scene: Scene,
    summary: str,
    base: int | None = None,
) -> dict:
    documents.save(
        db, startup_id, "design_scene", scene.model_dump(mode="json"), summary, user.id,
        base=base,
    )  # fmt: skip
    return view(db, startup_id)


def restore(
    db: Session, startup_id: uuid.UUID, user: User, version: int
) -> dict | None:
    old = next(
        (
            r
            for r in documents.history(db, startup_id, "design_scene")
            if r.version == version
        ),
        None,
    )
    if old is None:
        return None
    return save_scene(
        db,
        startup_id,
        user,
        Scene.model_validate(old.data),
        f"Restored version {version}",
    )


# ---- proposals ----------------------------------------------------------------------------


def store_proposal(
    db: Session,
    startup_id: uuid.UUID,
    user: User,
    scene: Scene,
    *,
    kind: str,
    instruction: str,
    applied: list[str],
    refused: list[dict],
    notes: str | None = None,
) -> dict:
    current = current_scene(db, startup_id)
    data = {
        "status": "pending",
        "kind": kind,
        "instruction": instruction,
        "base_version": current[1] if current else 0,
        "scene": scene.model_dump(mode="json"),
        "applied": applied,
        "refused": refused,
        "issues": [i.model_dump() for i in design_scene.check(scene)],
        "notes": notes,
    }
    documents.save(db, startup_id, "design_proposal", data, instruction[:100], user.id)
    return pending_proposal(db, startup_id) or {}


def propose_operations(
    db: Session,
    startup_id: uuid.UUID,
    user: User,
    operations: list,
    instruction: str,
) -> dict:
    """Check operations against the saved scene and store the result as a proposal."""
    current = current_scene(db, startup_id)
    if current is None:
        raise ValueError(
            "There is no saved design to change yet. Generate a layout first."
        )
    parsed, malformed = design_scene.parse_operations(operations)
    outcome = design_scene.apply_operations(
        current[0], parsed, design_layouts.CATALOGUE
    )
    refused = [r.model_dump() for r in [*malformed, *outcome.refused]]
    if not outcome.applied:
        # Nothing to preview: say why instead of offering an empty suggestion.
        reasons = "; ".join(r["reason"] for r in refused) or "no change was understood"
        raise ValueError(f"Nothing could be changed: {reasons}")
    return store_proposal(
        db,
        startup_id,
        user,
        outcome.scene,
        kind="edit",
        instruction=instruction,
        applied=outcome.applied,
        refused=refused,
    )


def _without_unasked(objects: list, venue: str, text: str, named: dict) -> list:
    """A recipe's fittings that belong to another trade go when the person listed their own:
    a shop's shelving in any room, a carpenter's benches in a bicycle repair workshop."""
    listed = len(named) + len(unknown_objects(text))
    if venue == "generic" and listed:
        others = {"shelf_wall", "counter"}
    elif venue == "workshop" and listed >= 3:
        others = {"workbench", "drill_press", "tool_cart", "storage_rack", "counter"}
    else:
        return objects
    return [o for o in objects if o.asset not in others or o.asset in named]


def _include(db: Session, startup_id: uuid.UUID, brief: Brief) -> list[str]:
    """The areas asked for, plus planting when the venture's own description calls for it."""
    startup = db.get(Startup, startup_id)
    said = stated_areas(startup.description or "") if startup else []
    extra = ["greenery"] if "greenery" in said else []
    return list(dict.fromkeys([*brief.include, *extra]))


# Recipes for these are too general to be any one trade's room.
_OWN_AREAS = {"generic", "workshop", "clinic", "retail"}


def _propose_areas(db, startup_id, user, brief: Brief, sides, instruction: str) -> dict:
    """A room drawn from what the venue itself needs, with what was asked for and is missing."""
    about = f"{instruction} {db.get(Startup, startup_id).description}"
    scene, info = design_zones.generate(
        design_zones.with_bike_stands(brief.areas, about),
        *sides,
        brief.venue,
        brief.min_aisle_m,
    )
    current = current_scene(db, startup_id)
    kept = design_layouts.keep_edited(scene, current[0]) if current else []
    placed = [
        design_zones.names(f"{o.label} {o.asset.replace('_', ' ')}")
        for o in scene.objects
    ]
    asked = [
        design_layouts.CATALOGUE[a].label.lower() for a in named_objects(instruction)
    ]
    asked += [name for _, name in unknown_objects(instruction)]
    absent = [
        a for a in asked if not any(design_zones.names(a) & words for words in placed)
    ]
    notes = [
        info["note"],
        f"Not in the layout, so add them yourself: {', '.join(absent)}."
        if absent
        else "",
        f"Kept your own changes: {', '.join(kept)}." if kept else "",
        "There are no prices yet; add costs from quotes or estimates.",
    ]
    what = "" if brief.venue == "generic" else f"{brief.venue} "
    return store_proposal(
        db, startup_id, user, scene, kind="layout", instruction=instruction,
        applied=[
            f"Laid out a {what}room of {sides[0]:g} x {sides[1]:g} m: "
            + ", ".join(a.name for a in brief.areas)
        ],
        refused=[], notes=" ".join(n for n in notes if n),
    )  # fmt: skip


def propose_layout(
    db: Session, startup_id: uuid.UUID, user: User, brief: Brief, instruction: str
) -> dict:
    sides = dimensions(brief)
    if sides is None:
        raise ValueError(
            "I need the size of the space: either its width and depth, or its area."
        )
    if brief.venue in _OWN_AREAS and design_zones.describes_a_venue(brief.areas):
        return _propose_areas(db, startup_id, user, brief, sides, instruction)
    scene, info = design_layouts.generate(
        brief.venue,
        sides[0],
        sides[1],
        brief.seats,
        brief.kitchen,
        _include(db, startup_id, brief),
        brief.min_aisle_m,
    )
    named = named_objects(instruction)
    scene.objects = _without_unasked(scene.objects, info["venue"], instruction, named)
    scene, no_room = _with_named_objects(scene, instruction)
    scene, stand_ins = _with_stand_ins(scene, instruction)
    current = current_scene(db, startup_id)
    kept: list[str] = []
    if current is not None:
        kept = design_layouts.keep_edited(scene, current[0])
    notes = " ".join(
        n
        for n in (
            info["note"],
            no_room,
            stand_ins,
            f"Kept your own changes: {', '.join(kept)}." if kept else None,
            "Objects have default sizes and no prices; add costs from quotes or estimates.",
        )
        if n
    )
    return store_proposal(
        db,
        startup_id,
        user,
        scene,
        kind="layout",
        instruction=instruction,
        applied=[f"Laid out a {info['venue']} of {sides[0]:g} x {sides[1]:g} m"],
        refused=[],
        notes=notes,
    )


def propose_arrangement(db: Session, startup_id: uuid.UUID, user: User) -> dict:
    """The saved room, tidied, waiting for approval like any other suggestion."""
    current = current_scene(db, startup_id)
    if current is None:
        raise ValueError("Save a design first; there is nothing to arrange.")
    scene, moved = design_layouts.arrange(current[0])
    if not moved:
        raise ValueError("Nothing needs moving: everything is already in place.")
    return store_proposal(
        db,
        startup_id,
        user,
        scene,
        kind="operations",
        instruction="Arrange the room",
        applied=[f"Moved {', '.join(moved)}"],
        refused=[],
        notes="Storage and appliances go to the walls; overlaps are cleared.",
    )


def approve(db: Session, startup_id: uuid.UUID, user: User, base_version: int) -> dict:
    proposal = pending_proposal(db, startup_id)
    if proposal is None:
        raise ValueError("There is no pending design change.")
    current = current_scene(db, startup_id)
    if proposal["base_version"] != (current[1] if current else 0) or (
        base_version != proposal["base_version"]
    ):
        raise StaleProposal(
            "The saved design changed after this suggestion was made; ask again."
        )
    documents.save(
        db,
        startup_id,
        "design_scene",
        proposal["scene"],
        f"Approved: {proposal['instruction'][:80]}",
        user.id,
        base=base_version,
    )
    _close(db, startup_id, user, proposal, "approved")
    return view(db, startup_id)


def reject(db: Session, startup_id: uuid.UUID, user: User) -> dict:
    proposal = pending_proposal(db, startup_id)
    if proposal is not None:
        _close(db, startup_id, user, proposal, "rejected")
    return view(db, startup_id)


def _close(db, startup_id, user, proposal: dict, status: str) -> None:
    data = {k: v for k, v in proposal.items() if k != "version"}
    documents.save(
        db,
        startup_id,
        "design_proposal",
        {**data, "status": status},
        f"{status}: {data['instruction'][:80]}",
        user.id,
    )


# ---- asking the model ---------------------------------------------------------------------


def _usable(data: dict) -> Brief:
    """The brief without any field the model filled in out of range; those get the default."""
    try:
        return Brief.model_validate(data)
    except ValidationError as exc:
        bad = {e["loc"][0] for e in exc.errors() if e["loc"]}
        if not isinstance(data, dict):
            raise
        return Brief.model_validate({k: v for k, v in data.items() if k not in bad})


# "Shared workspace" was once read as a workshop; what happens there tells them apart.
_VENUE_MEANS = {
    "bakery": "baked goods are made and sold",
    "cafe": "drinks and light food at tables",
    "restaurant": "cooked meals at tables",
    "retail": "goods on display for sale",
    "office": "people work at desks with computers, also a shared workspace or an agency",
    "clinic": "people are examined or treated",
    "workshop": "things are made, machined or repaired by hand, also a craft or art studio",
    "classroom": "a group is taught",
    "generic": "anything else, such as a gym, gallery, lab, farm or storage",
}


async def brief_from_text(model: ChatModel, text: str, known: str) -> Brief | None:
    messages = [
        {
            "role": "system",
            "content": (
                "Fill in a layout brief from what the person wrote. Use only what they "
                "stated or the confirmed facts; leave a field out if unknown. "
                "Do not invent dimensions or seat counts. venue says what people do "
                "there: "
                + "; ".join(f"{k} = {v}" for k, v in _VENUE_MEANS.items())
                + ". A kitchen is true when food is prepared on site.\n"
                "areas are the 2 to 5 parts this venue needs to do its work, in this trade "
                "and no other, each at the entrance, in the middle or at the back. fittings "
                "are the things standing there: first everything the person named, with "
                "their count and under their words, then what the trade cannot work "
                "without. Give real sizes in metres. against_wall is true for storage, "
                "sinks, ovens and tall machines; seat_at_it for a station someone sits at. "
                "looks_like is the nearest shape. Choose so that all of it fits with room "
                "to walk: the things together cover at most a third of the floor. Never "
                "leave out the equipment the venue is named after.\n"
                "Example, a bicycle repair shop: areas [{name: Reception, where: entrance, "
                "fittings: [{name: Drop-off counter, count: 1, looks_like: counter, "
                "width_m: 1.6, depth_m: 0.6, height_m: 1.0, against_wall: false, "
                "seat_at_it: false}]}, {name: Repair bays, where: middle, fittings: [{name: "
                "Repair stand, count: 3, looks_like: machine, width_m: 0.7, depth_m: 1.8, "
                "height_m: 1.3, against_wall: false, seat_at_it: false}]}, {name: Parts and "
                "tools, where: back, fittings: [{name: Parts shelf, count: 3, looks_like: "
                "shelf, width_m: 1.2, depth_m: 0.45, height_m: 2.0, against_wall: true, "
                "seat_at_it: false}, {name: Tool bench, count: 1, looks_like: table, "
                "width_m: 1.8, depth_m: 0.7, height_m: 0.9, against_wall: true, seat_at_it: "
                "false}]}]."
            ),
        },
        {
            "role": "user",
            "content": f"Confirmed facts:\n{known}\n\nRequest: {text}",
        },
    ]
    for _ in range(2):  # the small model sometimes returns unusable JSON: one more try
        raw = await model.complete_json(messages, Brief.model_json_schema())
        try:
            brief = _usable(json.loads(raw))
        except ValueError:
            continue
        # A size the person typed is read by code; a small model can drop or alter it.
        seats = brief.seats or stated_seats(text, brief.venue)
        return brief.model_copy(
            update={**stated_size(text), "seats": seats, "include": stated_areas(text)}
        )
    return None


_NUMBER = r"(\d[\d,]*(?:\.\d+)?)"
_SIDES = re.compile(
    _NUMBER
    + r"\s*(?:m|metres?|meters?|ft|feet|foot)?\s*(?:x|×|by)\s*"  # "7 m by 5 m" and "7 x 5 m"
    + _NUMBER
    + r"\s*(m|metres?|meters?|ft|feet|foot)\b",
    re.IGNORECASE,
)
_AREA = re.compile(
    _NUMBER + r"[\s-]*(sq\.?\s*ft|sqft|square[\s-]+(?:feet|foot)|"
    r"sq\.?\s*m(?:etres?|eters?)?\b|sqm|square[\s-]+(?:metres?|meters?)|m2\b|m²)",
    re.IGNORECASE,
)


def stated_size(text: str) -> dict:
    """The room size written in a request, as brief fields; empty when none is written."""

    def number(value: str) -> float:
        return float(value.replace(",", ""))

    if found := _SIDES.search(text):
        scale = 0.3048 if found[3].lower().startswith("f") else 1.0
        width, depth = (round(number(found[i]) * scale, 2) for i in (1, 2))
        if 2 <= width <= 40 and 2 <= depth <= 40:
            return {
                "width_m": width,
                "depth_m": depth,
                "area_value": None,
                "area_unit": None,
            }
    if found := _AREA.search(text):
        unit = "sqft" if "f" in found[2].lower() else "sqm"
        if 0 < number(found[1]) <= 100000:
            return {
                "area_value": number(found[1]),
                "area_unit": unit,
                "width_m": None,
                "depth_m": None,
            }
    return {}


_AREAS: dict[Area, str] = {
    "lounge": r"lounge|sofa (?:corner|area|seating)|soft seating",
    "window_bar": r"window (?:bar|seats?|seating|counter)|bar stools?|laptop (?:bar|counter)",
    "shared_table": r"(?:shared|communal|long|large) table",
    "greenery": r"plants?|plant-filled|greenery|garden|hanging plants",
}


def stated_areas(text: str) -> list[Area]:
    """The guest areas a request names, unless it says it does not want them."""
    said = text.lower()
    return [
        area
        for area, words in _AREAS.items()
        if re.search(rf"(?<!no )(?<!without )(?<!without a )\b(?:{words})\b", said)
    ]


_SMALL = "one two three four five six seven eight nine ten eleven twelve".split()
_COUNT = rf"(\d{{1,3}}|{'|'.join(_SMALL)})"
_SEATS = rf"\bseat(?:s|ing)?\s+(?:for\s+)?{_COUNT}\b|\b{_COUNT}[\s-]+seat(?:s|er)?\b"
_SEAT_NOUN = {"office": "desks?", "classroom": "students?"}


def stated_seats(text: str, venue: str) -> int:
    """The seats, desks or students written in a request; 0 when none is written."""
    noun = _SEAT_NOUN.get(venue)
    pattern = rf"\b{_COUNT}\s+{noun}\b" if noun else _SEATS
    found = re.search(pattern, text, re.IGNORECASE)
    if not found:
        return 0
    word = next(g for g in found.groups() if g).lower()
    count = int(word) if word.isdigit() else _SMALL.index(word) + 1
    return min(count, 100)


# Everyday words for catalogue objects whose own names differ.
_ALSO_CALLED = {
    "bookshelf": "shelf_wall",
    "bookshelve": "shelf_wall",
    "bookcase": "shelf_wall",
    "couch": "sofa",
    "treatment bed": "exam_bed",
    "massage bed": "exam_bed",
    "storage shelf": "rack",
    "storage shelve": "rack",
    "partition": "partition",
    "lounge chair": "armchair",
}
# Seating follows the number of seats asked for, so it is not added a second time here.
_BY_SEATS = {"chair", "office_chair", "school_chair", "stool", "table_2"}


def named_objects(text: str) -> dict[str, int]:
    """Catalogue objects a request names, with how many: "two sofas and a whiteboard"."""
    names = {c.label.lower(): key for key, c in design_layouts.CATALOGUE.items()}
    names |= {k.replace("_", " "): k for k in design_layouts.CATALOGUE} | _ALSO_CALLED
    any_name = "|".join(sorted(map(re.escape, names), key=len, reverse=True))
    found: dict[str, int] = {}
    pattern = rf"\b(?:(no|without|not)\s+)?(?:(?:an?\s+)?{_COUNT}\s+)?(?:an?\s+)?({any_name})(e?s)?\b"
    for m in re.finditer(pattern, text.lower()):
        refused, count, name, plural = m.groups()
        asset = names[name]
        if refused or asset in _BY_SEATS:
            continue
        number = 2 if plural else 1
        if count:
            number = int(count) if count.isdigit() else _SMALL.index(count) + 1
        found[asset] = max(found.get(asset, 0), min(number, 20))
    return found


# The nearest catalogue shape for something the library has no model of, by its last word.
_STAND_INS = {
    "table": "workbench", "stand": "workbench", "station": "workbench",
    "bath": "sink", "bathing area": "sink", "basin": "sink", "tub": "sink",
    "wall": "shelf_wall", "shelf": "shelf_wall", "shelves": "shelf_wall",
}  # fmt: skip


def unknown_objects(text: str) -> list[tuple[int, str]]:
    """Things asked for after "with" that the catalogue has no model of, with how many:
    "with two grooming tables and a drying corner"."""
    listed = text.lower().partition(" with ")[2]
    found = []
    for part in re.split(r",|;|\.|\band\b", listed):
        m = re.fullmatch(rf"\s*({_COUNT}|an?)\s+([a-z][a-z -]{{2,40}}?)\s*", part)
        if not m or named_objects(part) or stated_areas(part):
            continue
        count, name = m.group(1), m.group(m.lastindex)
        if re.search(r"\b(kitchen|seat|chair|stool|window|door|metre|meter)", name):
            continue
        number = int(count) if count.isdigit() else 1
        if count in _SMALL:
            number = _SMALL.index(count) + 1
        found.append((max(1, min(number, 10)), name))
    return found


def _with_stand_ins(scene: Scene, text: str) -> tuple[Scene, str | None]:
    """Labelled stand-ins for what the library cannot draw, and words that say so."""
    shown, left_out = [], []
    for number, name in unknown_objects(text):
        last = name.split()[-1]
        asset = _STAND_INS.get(name) or _STAND_INS.get(last.removesuffix("s"))
        label = name.removesuffix("s") if number > 1 else name
        placed = 0
        if asset:
            add = {"op": "add_object", "asset": asset, "label": label.capitalize()}
            operations, _ = design_scene.parse_operations([add] * number)
            outcome = design_scene.apply_operations(
                scene, operations, design_layouts.CATALOGUE
            )
            scene, placed = outcome.scene, number - len(outcome.refused)
        if placed:
            model = design_layouts.CATALOGUE[asset].label.lower()
            shown.append(f"{name} (drawn as a {model})")
        if placed < number:
            left_out.append(name)
    notes = []
    if shown:
        notes.append(
            f"The library has no exact model for these, so they are stand-ins: "
            f"{', '.join(shown)}."
        )
    if left_out:
        notes.append(f"Not in the layout, so add them yourself: {', '.join(left_out)}.")
    return scene, " ".join(notes) or None


def _with_named_objects(scene: Scene, text: str) -> tuple[Scene, str | None]:
    """The layout with the objects the person named that its recipe left out."""
    have = Counter(o.asset for o in scene.objects)
    missing = [
        {"op": "add_object", "asset": asset}
        for asset, wanted in named_objects(text).items()
        for _ in range(wanted - have[asset])
    ]
    operations, _ = design_scene.parse_operations(missing)
    outcome = design_scene.apply_operations(scene, operations, design_layouts.CATALOGUE)
    if not outcome.refused:
        return outcome.scene, None
    return (
        outcome.scene,
        f"No free place was found for {len(outcome.refused)} of the objects you named.",
    )


def describe_scene(scene: Scene) -> str:
    lines = [f"Room {scene.room.width:g} x {scene.room.depth:g} m (x east, z south)."]
    for o in scene.objects:
        lines.append(
            f"{o.id}: {o.label or o.asset} at x={o.x:.2f} z={o.z:.2f} rot={o.rotation:g} "
            f"w={o.w:g} d={o.d:g} h={o.h:g}"
        )
    for op in scene.openings:
        lines.append(f"{op.id}: {op.kind} on the {op.wall} wall at {op.offset:g} m")
    return "\n".join(lines)


def placed_by_code(operations: list) -> list:
    """Drop positions a model made up for new objects: code finds a free, reachable spot."""
    return [
        {k: v for k, v in op.items() if k not in ("x", "z", "rotation")}
        if isinstance(op, dict) and op.get("op") == "add_object"
        else op
        for op in operations
    ]


async def operations_from_text(
    model: ChatModel, scene: Scene, instruction: str
) -> list | None:
    raw = await model.complete_json(
        [
            {
                "role": "system",
                "content": (
                    "Turn the request into editing operations on the scene. Use only ids "
                    "that appear in the scene and assets from the catalogue. Prefer "
                    "move_object with to=entrance, add_seating for 'more seats', and "
                    "set_cost only with an amount the person gave. Do not invent costs. "
                    "Sizes are metres: wider, longer, deeper or taller is resize_object "
                    "with the new w, d or h (its size now plus the change asked for). "
                    "Return no operation for something you cannot do. Catalogue: "
                    + ", ".join(design_layouts.CATALOGUE)
                ),
            },
            {
                "role": "user",
                "content": f"{describe_scene(scene)}\n\nRequest: {instruction}",
            },
        ],
        design_scene.OperationList.model_json_schema(),
    )
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    ops = data.get("operations") if isinstance(data, dict) else None
    return placed_by_code(ops) if isinstance(ops, list) else None


def known_facts_text(db: Session, startup_id: uuid.UUID) -> str:
    facts = memory.current_facts(db, startup_id)
    return "\n".join(f"- {f.key}: {f.value}" for f in facts) or "(none)"


# ---- bill of materials --------------------------------------------------------------------


def bill(db: Session, startup_id: uuid.UUID, scene: Scene) -> dict:
    """What the scene contains and costs, set against the procurement and finance documents.
    Nothing here changes either document."""
    procured = planning.load_procurement(db, startup_id)
    chosen: dict[str, dict] = {}
    if procured and procured.items:
        for row in planning.procurement_result(procured)["items"]:
            chosen[row["name"].strip().lower()] = row
    groups: dict[tuple, dict] = {}
    for o in scene.objects:
        # Matched by name when no item was chosen, as applying the design does.
        name = o.procurement_item or o.label or o.asset
        item = o.procurement_item or (name if name.strip().lower() in chosen else None)
        link = item.strip().lower() if item else None
        unit, source = None, None
        if o.cost is not None:
            unit, source = o.cost.amount, o.cost.source
        elif link and link in chosen and chosen[link]["chosen"]:
            c = chosen[link]
            unit = round(c["chosen"]["upfront"] / max(c["quantity"], 1), 2)
            source = "procurement"
        key = (o.asset, link, unit, source)
        g = groups.setdefault(
            key,
            {
                "asset": o.asset,
                "label": o.label or o.asset,
                "procurement_item": item,
                "unit_cost": unit,
                "source": source,
                "quantity": 0,
            },
        )
        g["quantity"] += 1
    lines = []
    for g in groups.values():
        g["total"] = (
            None if g["unit_cost"] is None else round(g["unit_cost"] * g["quantity"], 2)
        )
        lines.append(g)
    priced = sum(g["total"] for g in lines if g["total"] is not None)
    mismatches = []
    for key, row in chosen.items():
        in_scene = sum(
            g["quantity"]
            for g in lines
            if (g["procurement_item"] or "").strip().lower() == key
        )
        if in_scene and in_scene != row["quantity"]:
            mismatches.append(
                {
                    "item": row["name"],
                    "in_scene": in_scene,
                    "in_procurement": row["quantity"],
                }
            )
    available = None
    finance_row = documents.current(db, startup_id, "finance")
    if finance_row:
        inputs = finance_row.data["inputs"]
        cash = inputs.get("opening_cash", 0)
        if cash or inputs.get("opening_cash_confirmed"):
            available = financial_model.rupees(cash)
    return {
        "lines": sorted(lines, key=lambda g: (g["unit_cost"] is None, g["label"])),
        "priced_total": round(priced, 2),
        "unpriced": [g["label"] for g in lines if g["unit_cost"] is None],
        "unlinked": [
            {"label": g["label"], "quantity": g["quantity"]}
            for g in lines
            if not g["procurement_item"]
        ],
        "quantity_mismatches": mismatches,
        "money_available": available,
        "over_budget": None if available is None else priced > available,
        "note": (
            "Costs are the ones entered on objects or taken from your procurement document. "
            "Nothing here is a market price, and nothing is added to your finance or "
            "procurement plan until you do it."
        ),
    }

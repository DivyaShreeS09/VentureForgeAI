"""A physical product as a tree of parts: shapes with sizes, materials, positions, an assembly
order and costs that say where they came from.

A part either sits at a typed offset from its parent or is mated to one of the parent's faces.
A mated part stays in contact when either part is resized or turned. This is concept geometry
built from simple shapes, not manufacturing-ready CAD.

Sizes are millimetres. A size may be a number or a short expression over the product's named
parameters ("width - 2 * wall"), so changing one parameter resizes everything that uses it.
Checks name geometric and bookkeeping problems; they say nothing about strength, safety or
whether the product can be manufactured.
"""

import ast
import math
import operator
import re
from collections.abc import Container, Iterable
from typing import Annotated, Literal

from pydantic import BaseModel, Field, ValidationError, field_validator

from app.analysis.design_scene import Issue

# A tray is an open-topped round vessel (a pot, bowl or cup); a ring is a round frame.
Shape = Literal["box", "cylinder", "sphere", "cone", "tray", "ring", "plant"]
_TAPERED = ("cylinder", "tray", "plant")
_ROUND = (*_TAPERED, "cone", "ring")
Source = Literal["quote", "estimate", "unknown"]
Side = Literal["top", "bottom", "left", "right", "front", "back", "inside"]
Joint = Literal[
    "unspecified",
    "fixed",
    "screwed",
    "glued",
    "welded",
    "hinged",
    "sliding",
    "press_fit",
]
# The direction a cylinder's or cone's height runs; a wheel on an axle lies left_right.
Axis = Literal["upright", "left_right", "front_back"]
Vector = Annotated[list[float], Field(min_length=3, max_length=3)]
# A position across a parent's face: -1 and 1 are its edges.
Slide = Annotated[
    list[Annotated[float, Field(ge=-1, le=1)]], Field(min_length=2, max_length=2)
]
MATERIALS = {
    "plastic": "#c9ced6",
    "aluminium": "#b8bcc2",
    "steel": "#8d939b",
    "wood": "#a9794c",
    "rubber": "#2b2b2b",
    "glass": "#bfe3ee",
    "fabric": "#7a8fb5",
    "ceramic": "#ece7df",
    "light": "#fff4d6",  # a lamp or LED panel
}
Material = Literal[
    "plastic", "aluminium", "steel", "wood", "rubber", "glass", "fabric", "ceramic",
    "light",
]  # fmt: skip

Colour = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]

_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}


def evaluate(expr: str | float | int, params: dict[str, float]) -> float:
    """A number, or arithmetic over named parameters. Nothing else is allowed."""
    if isinstance(expr, (int, float)):
        return float(expr)

    def walk(node) -> float:
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.Name) and node.id in params:
            return params[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](walk(node.left), walk(node.right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -walk(node.operand)
        raise ValueError(f"'{expr}' is not a size I can work out.")

    try:
        return walk(ast.parse(str(expr).strip(), mode="eval"))
    except (SyntaxError, ZeroDivisionError, RecursionError) as exc:
        raise ValueError(f"'{expr}' is not a size I can work out.") from exc


class Part(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=80)
    parent: str | None = Field(default=None, max_length=40)
    shape: Shape = "box"
    # Width, depth, height in mm. A cylinder's are top diameter, bottom diameter, height (so
    # it can taper); a cone uses the first as its base and a sphere as its diameter.
    size: list[Annotated[str | float, Field(union_mode="left_to_right")]] = Field(
        default_factory=lambda: [50.0, 50.0, 50.0], min_length=3, max_length=3
    )
    axis: Axis = "upright"
    # The parent's face this part is mated to; None places it by `at` alone.
    side: Side | None = None
    slide: Slide = Field(default_factory=lambda: [0.0, 0.0])
    joint: Joint = "unspecified"
    # Degrees about x, then y, then z. Parts mated to this one follow its faces but keep
    # their own angle.
    rotate: Vector = Field(default_factory=lambda: [0.0, 0.0, 0.0])
    # mm from the parent's centre, or from the mated position (x right, y up, z to viewer).
    at: list[float] = Field(
        default_factory=lambda: [0.0, 0.0, 0.0], min_length=3, max_length=3
    )
    material: Material = "plastic"
    # Its finish; None shows the material's own colour.
    color: Colour | None = None
    quantity: int = Field(default=1, ge=1, le=1000)
    step: int = Field(default=1, ge=1, le=99)
    # How far the part moves away in the exploded view, mm.
    explode: list[float] = Field(
        default_factory=lambda: [0.0, 0.0, 0.0], min_length=3, max_length=3
    )
    unit_cost: float | None = Field(default=None, ge=0, le=100_000_000)
    cost_source: Source = "unknown"
    cost_note: str = Field(default="", max_length=200)
    # True when the suggestion named no valid parent and code mated this part to the main body.
    placement_assumed: bool = False


class Need(BaseModel):
    """Something the product must have, or have proved, before it works. A shape model shows
    where parts sit; it cannot show this."""

    name: str = Field(min_length=1, max_length=60)
    why: str = Field(min_length=1, max_length=200)
    # A component is bought or made; a check is something a person has to test or calculate.
    kind: Literal["component", "check"] = "component"


class Product(BaseModel):
    name: str = Field(default="Untitled product", max_length=80)
    parameters: dict[str, float] = Field(default_factory=dict)
    parts: list[Part] = Field(default_factory=list, max_length=200)
    # What the draft said it needs to work; `needs` adds what is known for its kind.
    needs: list[Need] = Field(default_factory=list, max_length=20)


def sizes(product: Product, part: Part) -> tuple[float, float, float]:
    a, b, c = (evaluate(s, product.parameters) for s in part.size)
    return a, b, c


# ---- checks and bill of materials ---------------------------------------------------------


def check(product: Product) -> list[Issue]:
    issues: list[Issue] = []

    def add(severity, code, message, ids=()):
        issues.append(
            Issue(severity=severity, code=code, message=message, ids=list(ids))
        )

    unpriced: list[Part] = []
    by_id = {p.id: p for p in product.parts}
    if len(by_id) != len(product.parts):
        add("error", "duplicate_id", "Two parts share an id.")
    for p in product.parts:
        if p.parent is not None and p.parent not in by_id:
            add(
                "error",
                "missing_parent",
                f"{p.name} belongs to a part that does not exist.",
                [p.id],
            )
        try:
            dims = sizes(product, p)
        except ValueError as exc:
            add("error", "bad_size", f"{p.name}: {exc}", [p.id])
            continue
        if any(d <= 0 for d in dims):
            add("error", "bad_size", f"{p.name} has a size of zero or less.", [p.id])
        elif any(d > 10_000 for d in dims):
            add(
                "warning",
                "very_large",
                f"{p.name} is over 10 m in one direction.",
                [p.id],
            )
        if p.unit_cost is None:
            unpriced.append(p)
        elif p.cost_source == "unknown":
            add(
                "warning",
                "cost_source",
                f"{p.name} has a cost but no stated source.",
                [p.id],
            )
    for p in product.parts:  # loops would make the tree impossible to place
        seen, cursor = {p.id}, p.parent
        while cursor in by_id:
            if cursor in seen:
                add("error", "cycle", f"{p.name} is its own ancestor.", [p.id])
                break
            seen.add(cursor)
            cursor = by_id[cursor].parent
    for p in product.parts:
        if p.placement_assumed and p.parent in by_id:
            add(
                "warning",
                "placement_assumed",
                f"{p.name} was attached to {by_id[p.parent].name} because the suggestion "
                "did not say where it belongs. Check it, or choose its parent.",
                [p.id],
            )
    if unpriced:
        names = list(dict.fromkeys(p.name for p in unpriced))
        shown = ", ".join(names[:4]) + (", …" if len(names) > 4 else "")
        add("warning", "no_cost", f"No cost yet: {shown}.", [p.id for p in unpriced])
    steps = sorted({p.step for p in product.parts})
    if steps and steps != list(range(1, steps[-1] + 1)):
        add("warning", "step_gap", "Assembly steps skip a number.")
    if not any(i.severity == "error" for i in issues):
        clashes = {(a.name, b.name): (a, b) for a, b in _overlapping(product)}
        for a, b in clashes.values():
            add(
                "warning",
                "overlap",
                f"{a.name} and {b.name} take up the same space. Move one, or make it "
                "smaller.",
                [a.id, b.id],
            )
        for p in _loose(product):
            add("warning", "loose", f"{p.name} does not touch any other part.", [p.id])
    return issues


def _turn(v, degrees) -> list[float]:
    """Rotate a vector the way Three.js applies XYZ Euler angles: z first, then y, then x."""
    x, y, z = v
    a, b, c = (math.radians(d) for d in degrees)
    x, y = x * math.cos(c) - y * math.sin(c), x * math.sin(c) + y * math.cos(c)
    x, z = x * math.cos(b) + z * math.sin(b), -x * math.sin(b) + z * math.cos(b)
    y, z = y * math.cos(a) - z * math.sin(a), y * math.sin(a) + z * math.cos(a)
    return [x, y, z]


# side -> (axis it faces, direction, the two axes `slide` moves along)
_FACES = {
    "top": (1, 1, (0, 2)), "bottom": (1, -1, (0, 2)),
    "left": (0, -1, (2, 1)), "right": (0, 1, (2, 1)),
    "front": (2, 1, (0, 1)), "back": (2, -1, (0, 1)),
    "inside": (2, 0, (0, 1)),
}  # fmt: skip


def _half(product: Product, part: Part) -> list[float]:
    """Half the part's extent along its own x, y (height) and z (depth)."""
    w, d, h = sizes(product, part)
    if part.shape in _TAPERED:
        w = d = max(w, d)
    elif part.shape in ("cone", "ring"):
        d = w
    elif part.shape == "sphere":
        d = h = w
    if part.shape in _ROUND:
        if part.axis == "left_right":
            w, h = h, w
        elif part.axis == "front_back":
            d, h = h, d
    return [w / 2, h / 2, d / 2]


def mated_offset(product: Product, parent: Part, part: Part) -> list[float]:
    """From the parent's centre to the part's, for a part mated to one of its faces."""
    axis, direction, across = _FACES[part.side]
    outer, inner = _half(product, parent), _half(product, part)
    # Round parents have no corners: keep a diagonal slide inside the rim.
    upright = parent.shape != "box" and parent.axis == "upright"
    rounded = upright and axis == 1 and all(part.slide)
    anchor = [0.0, 0.0, 0.0]
    anchor[axis] = direction * outer[axis]
    for k, along in zip(across, part.slide):
        anchor[k] = along * max(0.0, outer[k] - inner[k]) * (0.7071 if rounded else 1)
    contact = [0.0, 0.0, 0.0]
    contact[axis] = direction * inner[axis]
    face, centre = _turn(anchor, parent.rotate), _turn(contact, part.rotate)
    return [f + c for f, c in zip(face, centre)]


def absolute_positions(product: Product) -> dict[str, list[float]]:
    by_id = {p.id: p for p in product.parts}
    out: dict[str, list[float]] = {}

    def at(part: Part, depth=0) -> list[float]:
        if part.id in out:
            return out[part.id]
        place = list(part.at)
        parent = by_id.get(part.parent)
        if parent is not None and depth < 50:
            base = at(parent, depth + 1)
            mate = mated_offset(product, parent, part) if part.side else [0.0] * 3
            place = [b + m + a for b, m, a in zip(base, mate, part.at)]
        out[part.id] = place
        return place

    for p in product.parts:
        at(p)
    return out


def _round_span(product: Product, part: Part, k: int) -> tuple[float, float]:
    """How far a round part reaches below and above its centre along one axis: it is two
    discs, one at each end of its axis, so a turned one has no corners to count."""
    w, d, h = sizes(product, part)
    lengthwise = {"left_right": 0, "front_back": 2}.get(part.axis, 1)
    lean = _turn([float(i == lengthwise) for i in range(3)], part.rotate)[k]
    across = math.sqrt(max(0.0, 1 - lean * lean))
    if part.shape == "ring":
        reach = max(0.0, w - h) / 2 * across + h / 2
        return -reach, reach
    # The browser draws a cone cut off at its tip, and foliage as wide as its wider end.
    top, bottom = {"cone": (0.3 * w, w), "plant": (max(w, d),) * 2}.get(
        part.shape, (w, d)
    )
    ends = (
        (h / 2 * lean, top / 2 * across),
        (-h / 2 * lean, bottom / 2 * across),
    )
    return min(c - r for c, r in ends), max(c + r for c, r in ends)


def bounds(product: Product) -> dict[str, list[tuple[float, float]]]:
    """Each part's (low, high) along x, y and z, with its rotation taken into account."""
    out = {}
    for part_id, centre in absolute_positions(product).items():
        part = _part(product, part_id)
        half = _half(product, part)
        if part.shape in _ROUND:
            spans = (_round_span(product, part, k) for k in range(3))
            out[part_id] = [(c + lo, c + hi) for c, (lo, hi) in zip(centre, spans)]
            continue
        if part.shape == "sphere":
            out[part_id] = [(c - half[0], c + half[0]) for c in centre]
            continue
        reach = [0.0, 0.0, 0.0]
        for k in range(3):
            edge = _turn([half[k] if i == k else 0.0 for i in range(3)], part.rotate)
            reach = [r + abs(e) for r, e in zip(reach, edge)]
        out[part_id] = [(c - r, c + r) for c, r in zip(centre, reach)]
    return out


_CONTACT_MM = 2.0


def _loose(product: Product) -> list[Part]:
    """Parts that touch nothing else, judged by their bounding boxes."""
    boxes = bounds(product)

    def touch(a, b) -> bool:
        return all(
            lo <= high + _CONTACT_MM and low <= hi + _CONTACT_MM
            for (lo, hi), (low, high) in zip(a, b)
        )

    return [
        p
        for p in product.parts
        if len(product.parts) > 1
        and not any(
            touch(boxes[p.id], box) for other, box in boxes.items() if other != p.id
        )
    ]


def _overlapping(product: Product) -> list[tuple[Part, Part]]:
    """Pairs that could not both be built where they are: neither holds the other, and they
    share over a third of the smaller one. Tilted and hollow parts are left out, because
    their boxes overlap without the parts touching."""
    boxes = bounds(product)
    solid = [
        p
        for p in product.parts
        if p.shape not in ("tray", "ring", "plant") and not any(p.rotate)
    ]
    holds = {p.parent for p in product.parts if p.side == "inside"}

    def volume(box) -> float:
        return math.prod(max(0.0, high - low) for low, high in box)

    found = []
    for n, a in enumerate(solid):
        for b in solid[n + 1 :]:
            if a.parent == b.id or b.parent == a.id or {a.id, b.id} & holds:
                continue
            shared = [
                (max(x[0], y[0]), min(x[1], y[1]))
                for x, y in zip(boxes[a.id], boxes[b.id])
            ]
            if volume(shared) > min(volume(boxes[a.id]), volume(boxes[b.id])) / 3:
                found.append((a, b))
    return found[:20]


def priced(product: Product, prices: dict[str, dict]) -> Product:
    """A copy whose unpriced parts carry the price saved for them on the purchase list, so
    the studio does not call a part unpriced that the list has a price for."""
    copy = product.model_copy(deep=True)
    for part in copy.parts:
        found = prices.get(part.name.strip().casefold())
        if part.unit_cost is None and found:
            part.unit_cost, part.cost_source = found["price"], found["source"]
            part.cost_note = "From the purchase list"
    return copy


def bill(product: Product, inside: Iterable[dict] = ()) -> dict:
    """Parts grouped by name, material and unit cost, with totals that never guess a price.
    `inside` is what is bought for it that no shape stands for, such as a battery."""
    rows: dict[tuple, dict] = {}
    for p in product.parts:
        key = (p.name.casefold(), p.material, p.unit_cost, p.cost_source)
        row = rows.setdefault(
            key,
            {"name": p.name, "material": p.material, "quantity": 0, "unit_cost": p.unit_cost,
             "source": p.cost_source, "note": p.cost_note, "ids": []},
        )  # fmt: skip
        row["quantity"] += p.quantity
        row["ids"].append(p.id)
    lines = [
        *rows.values(),
        *(
            {"name": x["name"], "material": "not drawn", "quantity": x["quantity"],
             "unit_cost": x["price"], "source": x["source"],
             "note": "From the purchase list", "ids": []}
            for x in inside
        ),
    ]  # fmt: skip
    for row in lines:
        row["total"] = (
            None
            if row["unit_cost"] is None
            else round(row["unit_cost"] * row["quantity"], 2)
        )
    priced = [r["total"] for r in lines if r["total"] is not None]
    return {
        "lines": lines,
        "total": round(sum(priced), 2),
        "missing": sum(1 for r in lines if r["total"] is None),
        "estimated": sum(
            1 for r in lines if r["total"] is not None and r["source"] != "quote"
        ),
    }


# ---- what it needs to work ----------------------------------------------------------------

# Words in the product's or its parts' names -> what such a product cannot work without, with
# the words that show the draft already said it.
# shortcut: a short list of common kinds; the drafting model adds what is special to the product.
_KNOWN_NEEDS: list[tuple[str, list[tuple[str, str, str, str]]]] = [
    (r"solar|photovoltaic", [
        ("Battery", "Stores the day's charge for shade and night.", "component", "batter"),
        ("Charge controller", "Stops the panel over-charging the battery.", "component", "controller"),
        ("Wiring and connectors", "Carries power from the panel to the battery and outlets.", "component", "wir|cabl|connector"),
        ("Fuse or circuit protection", "Cuts the power if a wire is damaged.", "component", "fuse|breaker|protection"),
        ("Energy balance", "Does a day of sun cover a day of use?", "check", "energy|output|runtime"),
    ]),
    (r"charg|usb|socket|outlet", [
        ("Voltage regulator", "Gives devices the steady voltage they expect.", "component", "regulator|converter"),
        ("Electrical safety", "A qualified person tests it, wet and dry.", "check", "electric|shock|continuity"),
    ]),
    (r"\busb\b|charg\w* (?:\w+ ){0,2}(?:phone|device|mobile|laptop)", [
        ("Charging sockets", "Where people plug in.", "component", "usb|socket|outlet|port"),
    ]),
    (r"\blamp|\blight\b|\blantern|\bled\b", [
        ("Power supply", "Feeds the light.", "component", "power|batter"),
        ("Heat", "Does it stay cool enough to touch?", "check", "heat|temperature|thermal"),
    ]),
    (r"motor|pump|\bfan\b|robot|drone", [
        ("Power supply", "Runs the motor.", "component", "power|batter"),
        ("Motor controller", "Starts, stops and protects the motor.", "component", "controller|driver"),
    ]),
    (r"bench|chair|stool|seat|shelf|table|\bdesk\b|\bbed\b", [
        ("Load strength", "How much weight can it carry, with a margin?", "check", "load|weight|strength"),
        ("Stability", "Does it tip when used at one edge?", "check", "stab|tip|wind"),
    ]),
    (r"solar|outdoor|garden|street|\bpark\b|\bstop\b", [
        ("Weather sealing", "Keeps rain and dust out of joints and electrics.", "check", "weather|water|ingress|rain|seal"),
    ]),
    (r"water filter|filter\w* (?:\w+ ){0,3}water|purif|rainwater|drinking.water", [
        ("Filter life", "How long until it has to be washed or replaced?", "check", "filter|cartridge|membrane"),
        ("Water quality", "A laboratory tests that what comes out is safe to drink.", "check", "quality|potab"),
        ("Leaks", "Does it hold water when full, for days?", "check", "leak"),
    ]),
    (r"\bfood|cook|tiffin|lunch|cutlery|water filter|purif|rainwater|drinking.water", [
        ("Food-safe materials", "Every part that food or water touches must be sold as safe for it.", "check", "food.?(?:safe|grade)"),
    ]),
]  # fmt: skip
# A part that holds or covers something is not the thing itself.
_HOLDER = re.compile(
    r"\b(box|case|casing|housing|compartment|cover|holder|tray)$", re.I
)
_TRIAL = re.compile(r"\b(test|tests|testing|check|inspection)$", re.I)
# Words too common to show that a part is the thing needed.
_WEAK = {"and", "or", "the", "a", "of", "for", "power", "supply", "unit", "system"}


def _words(text: str) -> set[str]:
    found = re.findall(r"[a-z]+", re.sub(r"\bfeet\b", "foot", text.casefold()))
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in found} - _WEAK


def covers(item: str, need: str) -> bool:
    """Whether an item's name says it is the thing needed: "Lithium battery" is a battery."""
    words = _words(need)
    return bool(words) and words <= _words(item)


def needs(
    product: Product, bought: Iterable[str] = (), purpose: str = ""
) -> list[dict]:
    """Each thing the product needs, and whether the model or the purchase list has it. A check
    is never marked done here: drawing something does not test it. `purpose` is what the
    founder said it is for: a bench that charges phones needs a socket nobody drew."""
    named = " ".join(
        [product.name, *(p.name for p in product.parts), purpose]
    ).casefold()
    wanted = list(product.needs)
    for pattern, known in _KNOWN_NEEDS:
        if re.search(pattern, named):
            said = " ".join(n.name for n in wanted).casefold()
            wanted += [
                Need(name=n, why=w, kind=k)
                for n, w, k, same in known
                if not re.search(same, said)
            ]
    parts = [p.name for p in product.parts if not _HOLDER.search(p.name.strip())]
    # "Clay material" is there once a part is made of it.
    made_of = {p.material for p in product.parts}
    parts += [
        f"{w} material"
        for ws, m in _SAID_MATERIAL
        if m in made_of
        for w in re.findall(r"[a-z]{4,}", ws)
    ]
    items = list(bought)
    rows: list[dict] = []
    for need in wanted:
        if _TRIAL.search(need.name):  # the model files "Load test" as something to buy
            need = need.model_copy(update={"kind": "check"})
        words = _words(need.name)
        if any(words and words <= _words(r["name"]) for r in rows):
            continue

        def has(names: list[str], name=need.name) -> bool:
            return any(covers(n, name) for n in names)

        state = "to_test" if need.kind == "check" else "missing"
        if need.kind == "component" and has(parts):
            state = "modelled"
        elif need.kind == "component" and has(items):
            state = "on_list"
        rows.append({**need.model_dump(), "state": state})
    return rows


# ---- operations ---------------------------------------------------------------------------


class AddPart(BaseModel):
    op: Literal["add_part"]
    name: str = Field(min_length=1, max_length=80)
    parent: str | None = None
    shape: Shape = "box"
    size: list[Annotated[str | float, Field(union_mode="left_to_right")]] | None = (
        Field(default=None, min_length=3, max_length=3)
    )
    at: list[float] | None = Field(default=None, min_length=3, max_length=3)
    side: Side | None = None
    slide: Slide | None = None
    rotate: Vector | None = None
    joint: Joint = "unspecified"
    axis: Axis = "upright"
    material: Material = "plastic"
    color: Colour | None = None
    quantity: int = Field(default=1, ge=1, le=1000)
    step: int = Field(default=1, ge=1, le=99)


class UpdatePart(BaseModel):
    op: Literal["update_part"]
    id: str
    name: str | None = Field(default=None, min_length=1, max_length=80)
    shape: Shape | None = None
    size: list[Annotated[str | float, Field(union_mode="left_to_right")]] | None = (
        Field(default=None, min_length=3, max_length=3)
    )
    at: list[float] | None = Field(default=None, min_length=3, max_length=3)
    side: Side | None = None
    slide: Slide | None = None
    rotate: Vector | None = None
    joint: Joint | None = None
    axis: Axis | None = None
    material: Material | None = None
    color: Colour | None = None
    quantity: int | None = Field(default=None, ge=1, le=1000)
    step: int | None = Field(default=None, ge=1, le=99)
    explode: list[float] | None = Field(default=None, min_length=3, max_length=3)


class RemovePart(BaseModel):
    op: Literal["remove_part"]
    id: str


class SetCost(BaseModel):
    op: Literal["set_cost"]
    id: str
    unit_cost: float = Field(ge=0, le=100_000_000)
    source: Literal["quote", "estimate"]
    note: str = Field(default="", max_length=200)


class SetParameter(BaseModel):
    op: Literal["set_parameter"]
    name: str = Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,23}$")
    value: float = Field(gt=0, le=100_000)


class Reparent(BaseModel):
    op: Literal["reparent"]
    id: str
    parent: str | None = None


Operation = Annotated[
    AddPart | UpdatePart | RemovePart | SetCost | SetParameter | Reparent,
    Field(discriminator="op"),
]


class OperationList(BaseModel):
    operations: list[Operation] = Field(max_length=40)


def _part(product: Product, ident: str) -> Part:
    for p in product.parts:
        if p.id == ident:
            return p
    raise KeyError(f"There is no part '{ident}'.")


def _new_id(product: Product) -> str:
    taken = {p.id for p in product.parts}
    n = 1
    while f"part-{n}" in taken:
        n += 1
    return f"part-{n}"


def _apply(product: Product, op) -> str:
    if isinstance(op, AddPart):
        if len(product.parts) >= 200:
            raise ValueError("The product has reached its part limit.")
        if op.parent is not None:
            _part(product, op.parent)
        fields = op.model_dump(exclude={"op"}, exclude_none=True)
        made = Part(id=_new_id(product), **fields)
        product.parts.append(made)
        return f"Added {made.name}."
    if isinstance(op, UpdatePart):
        part = _part(product, op.id)
        for key, value in op.model_dump(
            exclude={"op", "id"}, exclude_none=True
        ).items():
            setattr(part, key, value)
        return f"Changed {part.name}."
    if isinstance(op, RemovePart):
        part = _part(product, op.id)
        product.parts = [p for p in product.parts if p.id != part.id]
        for p in product.parts:
            if p.parent == part.id:
                p.parent = part.parent
        return f"Removed {part.name}; its children moved up a level."
    if isinstance(op, SetCost):
        part = _part(product, op.id)
        part.unit_cost, part.cost_source, part.cost_note = (
            op.unit_cost,
            op.source,
            op.note,
        )
        return f"Set the cost of {part.name}."
    if isinstance(op, SetParameter):
        product.parameters[op.name] = op.value
        return f"Set {op.name} to {op.value:g}."
    if isinstance(op, Reparent):
        part = _part(product, op.id)
        if op.parent is not None:
            _part(product, op.parent)
        part.parent = op.parent
        part.placement_assumed = False
        return f"Moved {part.name} in the hierarchy."
    raise ValueError("Unknown operation.")


class Outcome(BaseModel):
    document: Product
    applied: list[str] = Field(default_factory=list)
    refused: list[dict] = Field(default_factory=list)


def apply_operations(product: Product, raw: list) -> Outcome:
    """Apply what is valid, in order, to a copy. A change that would leave an error
    (a size that cannot be worked out, a loop) is refused with its reason."""
    work = product.model_copy(deep=True)
    applied, refused = [], []
    for item in raw:
        try:
            op = OperationList.model_validate({"operations": [item]}).operations[0]
        except ValidationError as exc:
            first = exc.errors()[0]
            refused.append(
                {
                    "operation": item if isinstance(item, dict) else {},
                    "reason": f"{'.'.join(str(p) for p in first['loc'][2:])}: {first['msg']}",
                }
            )
            continue
        trial = work.model_copy(deep=True)
        try:
            done = _apply(trial, op)
            Product.model_validate(trial.model_dump())
            blocking = [i for i in check(trial) if i.severity == "error"]
            if blocking and not [i for i in check(work) if i.severity == "error"]:
                raise ValueError(blocking[0].message)
        except (KeyError, ValueError, ValidationError) as exc:
            reason = (
                exc.args[0] if isinstance(exc, KeyError) else str(exc).split("\n")[0]
            )
            refused.append({"operation": op.model_dump(), "reason": str(reason)})
            continue
        applied.append(done)
        work = trial
    return Outcome(document=work, applied=applied, refused=refused)


def describe(product: Product) -> str:
    lines = [f"Product: {product.name}. Parameters: {product.parameters or 'none'}."]
    for p in product.parts:
        lines.append(
            f"{p.id}: {p.name} ({p.shape}, {p.material}) parent={p.parent} side={p.side} size={p.size} at={p.at} rotate={p.rotate} step={p.step} x{p.quantity}"
        )
    return "\n".join(lines)


# ---- a first structure, proposed as an assembly -------------------------------------------

Placement = Literal[
    "center", "corners", "left_and_right", "left", "right", "front", "back",
    "upper", "lower", "row", "stack",
]  # fmt: skip
_SLIDES = {
    "center": [(0, 0)],
    "corners": [(-1, 1), (1, 1), (-1, -1), (1, -1)],
    "left_and_right": [(-1, 0), (1, 0)],
    "left": [(-1, 0)], "right": [(1, 0)],
    "front": [(0, 1)], "back": [(0, -1)],
    "upper": [(0, 1)], "lower": [(0, -1)],
}  # fmt: skip
Millimetres = Annotated[float, Field(ge=1, le=10_000)]


class AssemblyPart(BaseModel):
    """One kind of part as the model proposes it: what it is mated to, not where it is.
    Fields have no defaults so that the model must decide each of them."""

    name: str = Field(min_length=1, max_length=60)
    shape: Shape
    width: Millimetres
    depth: Millimetres
    height: Millimetres
    # Only for a cylinder that tapers, such as a lampshade or a cup.
    bottom_diameter: Annotated[float | None, Field(ge=1, le=10_000)]
    axis: Axis
    material: Material
    attached_to: str | None = Field(max_length=60)
    side: Side
    placement: Placement
    count: int = Field(ge=1, le=12)
    tilt_forward: float = Field(ge=-90, le=90)
    tilt_sideways: float = Field(ge=-90, le=90)
    joint: Joint
    color: str | None = None

    # The model has to choose a colour too, while a brief written elsewhere may leave it out.
    model_config = {
        "json_schema_extra": lambda schema: schema["required"].append("color")
    }

    @field_validator("color")
    @classmethod
    def _usable_colour(cls, value: str | None) -> str | None:
        return value if value and re.fullmatch(r"#[0-9a-fA-F]{6}", value) else None

    @field_validator("attached_to")
    @classmethod
    def _no_parent(cls, value: str | None) -> str | None:
        """The small model writes "none" for the main body; that is no parent, not a part."""
        none = {"", "none", "null", "n/a", "na", "-", "nothing", "no parent", "root"}
        return None if value is None or value.strip().casefold() in none else value


Stated = Annotated[float | None, Field(ge=1, le=10_000)]


class Brief(BaseModel):
    """A proposed assembly, or a question when the request cannot be built from shapes."""

    names_a_physical_object: bool
    name: str = Field(min_length=1, max_length=80)
    # Overall sizes in mm, only where the person gave them.
    stated_width: Stated
    stated_depth: Stated
    stated_height: Stated
    parts: list[AssemblyPart] = Field(max_length=10)
    # What it needs to work that the shapes do not show.
    needs: list[Need] = Field(default_factory=list, max_length=12)
    # What to ask when there are no parts.
    question: str = Field(max_length=300)


def keep_stated_sizes(brief: Brief, text: str) -> Brief:
    """Drop overall sizes the person did not write (in mm, cm, m, inches or feet)."""
    written = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", text.replace(",", ""))]

    def stated(size: float | None) -> float | None:
        found = size is not None and any(
            abs(n * unit - size) <= 0.01 * size
            for n in written
            for unit in (1, 10, 1000, 25.4, 304.8)
        )
        return size if found else None

    names = ("stated_width", "stated_depth", "stated_height")
    return brief.model_copy(update={n: stated(getattr(brief, n)) for n in names})


_SAID_MATERIAL = [
    (r"clay|terracotta|earthen(?:ware)?|ceramic|pottery", "ceramic"),
    (r"wood|wooden|bamboo|timber|plywood", "wood"),
    (r"steel|iron", "steel"),
    (r"aluminium|aluminum", "aluminium"),
    (r"glass", "glass"),
    (r"rubber", "rubber"),
    (r"cloth|cotton|jute|fabric|canvas", "fabric"),
    (r"plastic|acrylic", "plastic"),
]


def keep_stated(brief: Brief, text: str) -> Brief:
    """The sizes and the material the person wrote, not the model's guess at them. Someone who
    says "clay box" and names no other material did not ask for a steel one."""
    brief = keep_stated_sizes(brief, text)
    said = [
        m for words, m in _SAID_MATERIAL if re.search(rf"\b({words})\b", text, re.I)
    ]
    if len(said) != 1 or any(p.material == said[0] for p in brief.parts):
        return brief
    body = next((p for p in brief.parts if not p.attached_to), None)
    parts = [
        p.model_copy(update={"material": said[0]})
        if body and p.material == body.material
        else p
        for p in brief.parts
    ]
    return brief.model_copy(update={"parts": parts})


def _slides(spec: AssemblyPart) -> list[tuple[float, float]]:
    if spec.placement in _SLIDES and (spec.placement, spec.count > 1) != (
        "center",
        True,
    ):
        return _SLIDES[spec.placement]
    n = spec.count
    if spec.placement != "stack":
        return [(0, 0)] if n == 1 else [(-1 + 2 * i / (n - 1), 0) for i in range(n)]
    return [(0, -1 + 2 * (i + 1) / (n + 1)) for i in range(n)]


def _outward(side: str, step: int) -> list[float]:
    axis, direction, _ = _FACES[side]
    away = [0.0, 0.0, 0.0]
    away[axis] = (direction or 1) * 40.0 * step
    return away


def starter(brief: Brief) -> Product:
    """Turn a proposed assembly into editable, mated parts. Raises ValueError, with words for
    the person, when the request was not understood or the assembly does not hold together."""
    if not brief.names_a_physical_object or not brief.parts:
        raise ValueError(
            brief.question.strip()
            or "This does not describe a physical product I can build from simple shapes. "
            "Say what the product is, its main parts and rough sizes."
        )
    product = Product(
        name=brief.name,
        needs=[
            n.model_copy(update={"name": _sentence(n.name), "why": _sentence(n.why)})
            for n in brief.needs
        ],
    )
    made: dict[str, list[Part]] = {}  # proposed name -> every copy built from it
    waiting = _hold_up_roof(list(brief.parts))
    assumed: set[str] = set()  # parts whose parent code had to choose
    step = 0
    while waiting:
        step += 1
        ready = [s for s in waiting if (s.attached_to or "").casefold() in made]
        if not made:
            ready = [s for s in waiting if not s.attached_to][:1]
            if not ready:
                # Every part names a parent. The first one whose parent is not a part of the
                # product rests on something outside it ("table", "ground", "track"): it is
                # the base, not an unconnected part.
                names = {p.name.casefold() for p in waiting}
                base = [
                    s for s in waiting if (s.attached_to or "").casefold() not in names
                ]
                if base:
                    at = waiting.index(base[0])
                    waiting[at] = base[0].model_copy(update={"attached_to": None})
                    ready = [waiting[at]]
        if not ready and made:
            # The small model often names a parent that does not exist or points two parts at
            # each other. A part that cannot be placed is mated to the first part (the main
            # body), where the person can see it and move it.
            assumed.add(waiting[0].name.casefold())
            waiting[0] = waiting[0].model_copy(update={"attached_to": next(iter(made))})
            continue
        if not ready:
            raise ValueError(
                f"The suggestion leaves {waiting[0].name} unconnected. Ask again, or say "
                "what it is attached to."
            )
        for spec in ready:
            waiting.remove(spec)
            copies = _copies(product, spec, made, step)
            for copy in copies:
                copy.placement_assumed = spec.name.casefold() in assumed
            made.setdefault(spec.name.casefold(), copies)
    _open_frames(product)
    _spread(product)
    standing = _stand_beside_posts(product)
    _fit_stated_sizes(product, brief)
    _thicken_rods(product)
    for part in standing:  # down into the tray, not on its rim
        tray = _part(product, part.parent)
        part.at = [0.0, round(-0.6 * float(tray.size[2]), 1), 0.0]
    _settle(product)
    _name_overall_sizes(product)
    errors = [i.message for i in check(product) if i.severity == "error"]
    if errors:
        raise ValueError(errors[0])
    return product


_PLACES = [[x, z] for x in (-1.0, 0.0, 1.0) for z in (-1.0, 0.0, 1.0)]


def _settle(product: Product) -> None:
    """Slide a part that shares its space with another to a place on the same face where
    fewer parts clash and none comes loose. The faces the draft named are kept."""

    def faults() -> int:
        return len(_overlapping(product)) + len(_loose(product))

    for _ in range(8):
        clashes = _overlapping(product)
        if not clashes:
            return
        best = faults()
        chosen = None
        for part in clashes[0]:
            if part.parent is None or part.side in (None, "inside"):
                continue
            was = part.slide
            for slide in _PLACES:
                part.slide = slide
                if (found := faults()) < best:
                    best, chosen = found, (part, slide)
            part.slide = was
        if chosen is None:
            return
        chosen[0].slide = chosen[1]


def _spread(product: Product) -> None:
    """Give parts the model put in one and the same place their own places. Parts wider than
    the post they are on sit around it at even heights; others move out to the edges."""
    by_id = {p.id: p for p in product.parts}
    places: dict[tuple, list[Part]] = {}
    for part in product.parts:
        if part.parent and part.side not in (None, "inside"):
            places.setdefault((part.parent, part.side), []).append(part)
    for (parent_id, side), group in places.items():
        parent = by_id[parent_id]
        width, height, _ = _half(product, parent)
        if side not in ("top", "bottom"):
            # Drawers and doors named onto the middle of one face go one above another.
            same = [
                p
                for p in group
                if p.slide == [0.0, 0.0] and _half(product, p)[1] <= height
            ]
            for n, part in enumerate(same if len(same) > 1 else []):
                part.slide = [0.0, round(1 - 2 * n / (len(same) - 1), 3)]
            continue
        around = [p for p in group if _half(product, p)[0] > 1.5 * width]
        if side == "top" and parent.shape != "box" and parent.axis == "upright":
            for part in around:
                if part.shape == "ring":  # a hoop over a post lies flat
                    part.axis = "upright"
        if height > 2 * width and len(around) > 1:
            # The last one named, such as a lamp over the trays, stays at the top.
            for part in around:
                part.axis = "upright"
            for n, part in enumerate(around[:-1]):
                part.side, part.slide = "inside", [0.0, -0.8 + 1.5 * n / len(around)]
            around[-1].slide = [0.0, 0.0]
            group = [p for p in group if p not in around]
        taken = [p.slide for p in group]
        edges = ([0.0, 1.0], [1.0, 0.0], [-1.0, 0.0], [0.0, -1.0])
        free = [edge for edge in edges if edge not in taken]
        for n, part in enumerate(group):
            if any(part.slide == other.slide for other in group[:n]) and free:
                part.slide = free.pop(0)


_BESIDE = ("left", "right", "front", "back")
_ROOF = re.compile(r"\b(roof|canopy|awning)\b", re.I)
_SEAT = re.compile(r"\b(seat|bench)\b", re.I)
_HEADROOM = 2200.0  # mm from the floor to a roof people stand up under
_RAIL = 60.0  # mm, a common square tube
_FRAME = re.compile(r"\b(frame|(bench|chair|desk|seat|stool|table) base)$", re.I)


def _hold_up_roof(parts: list[AssemblyPart]) -> list[AssemblyPart]:
    """A roof over a seat needs posts and room for a head under it. The model sometimes
    fixes it straight to the seat, or to posts no taller than the back of a chair."""
    by_name = {p.name.casefold(): p for p in parts}
    at = next((n for n, p in enumerate(parts) if _ROOF.search(p.name)), None)
    base = next((p for p in parts if not p.attached_to), None)
    if at is None or base is None or not any(_SEAT.search(p.name) for p in parts):
        return parts
    under, seen = parts[at], set()
    while under and under.name not in seen:
        if _POST.search(under.name):
            room = _HEADROOM - (base.height if under.side == "top" else 0)
            if under.axis == "upright" and under.height < room:
                tall = under.model_copy(update={"height": room})
                return [tall if p is under else p for p in parts]
            return parts
        seen.add(under.name)
        under = by_name.get((under.attached_to or "").casefold())
    if parts[at] is base:
        return parts
    post = base.model_copy(
        update={
            "name": "Roof support", "shape": "cylinder", "width": _RAIL, "depth": _RAIL,
            "height": max(1200.0, _HEADROOM - base.height), "attached_to": base.name,
            "side": "top", "placement": "corners", "count": 1, "bottom_diameter": None,
            "axis": "upright", "tilt_forward": 0, "tilt_sideways": 0, "joint": "bolted",
        }
    )  # fmt: skip
    roof = parts[at].model_copy(
        update={
            "shape": "box", "height": min(parts[at].height, _RAIL), "side": "top",
            "attached_to": post.name, "placement": "center", "count": 1,
        }
    )  # fmt: skip
    return [*parts[:at], post, roof, *parts[at + 1 :]]


def _open_frames(product: Product) -> None:
    """A frame is a rail on four legs. Drawn as the box around it, a bench becomes a solid
    block and whatever hangs under the seat ends up below the floor."""
    for frame in list(product.parts):
        width, depth, height = sizes(product, frame)
        if (
            frame.parent
            or frame.shape != "box"
            or not _FRAME.search(frame.name)
            or min(width, depth) < 5 * _RAIL
            or not 3 * _RAIL < height < 1200
            or not any(p.parent == frame.id and p.side == "top" for p in product.parts)
        ):
            continue
        frame.size[2] = _RAIL
        for part in product.parts:  # what is on its sides stays where it was
            if part.parent == frame.id and part.side == "inside":
                part.side = "bottom"
            if part.parent == frame.id and part.side in _BESIDE:
                part.at[1] = round(part.at[1] - (height - _RAIL) / 2, 1)
        for slide in ([-1.0, -1.0], [1.0, -1.0], [-1.0, 1.0], [1.0, 1.0]):
            product.parts.append(
                Part(
                    id=_new_id(product),
                    name="Leg",
                    shape="box",
                    size=[_RAIL, _RAIL, round(height - _RAIL, 1)],
                    material=frame.material,
                    color=frame.color,
                    step=frame.step,
                    parent=frame.id,
                    side="bottom",
                    slide=slide,
                    joint="welded",
                    explode=_outward("bottom", frame.step),
                )
            )


def _thicken_rods(product: Product) -> None:
    """A rod that carries something, and its twins, are at least a 25th of their length
    across: a draft once held a charging outlet on a 9 mm rod."""
    held = {p.parent for p in product.parts}
    carries = {p.name for p in product.parts if p.id in held}
    for rod in product.parts:
        across, _, length = sizes(product, rod)
        if rod.shape == "cylinder" and rod.name in carries and across < length / 40:
            rod.size[0] = rod.size[1] = round(length / 25, 1)


def _stand_beside_posts(product: Product) -> list[Part]:
    """A pot cannot stand where a post runs through its tray: four smaller ones stand around
    the post, each with whatever was on the first. Returns the parts standing in trays."""
    by_id = {p.id: p for p in product.parts}
    standing: list[Part] = []
    for part in list(product.parts):
        tray = by_id.get(part.parent)
        post = by_id.get(tray.parent) if tray else None
        if post is None or tray.side != "inside" or tray.shape != "tray":
            continue
        if part.side not in ("top", "inside") or part.slide != [0.0, 0.0]:
            continue
        room = _half(product, tray)[0] - _half(product, post)[0]
        ratio = min(1.0, 0.85 * room / (2 * _half(product, part)[0]))
        if room <= 0 or len(product.parts) > 150:
            continue
        family = [part]
        for other in family:
            family += [p for p in product.parts if p.parent == other.id]
        for member in family:
            member.size = [round(float(s) * ratio, 1) for s in member.size]
        part.side = "top"
        for slide in ([1.0, 1.0], [-1.0, 1.0], [1.0, -1.0]):
            new_ids: dict[str, str] = {}
            for member in family:
                copy = member.model_copy(deep=True, update={"id": _new_id(product)})
                new_ids[member.id] = copy.id
                copy.parent = new_ids.get(member.parent, member.parent)
                product.parts.append(copy)
                if member is part:
                    copy.slide = slide
                    standing.append(copy)
        part.slide = [-1.0, -1.0]
        standing.append(part)
    return standing


_POST = re.compile(r"(column|mast|pillar|pole|post|support|stem|leg|legs)$", re.I)
_SHEET = re.compile(r"\b(panel|roof|canopy|board|shelf|top)$", re.I)
_VESSEL = re.compile(r"\b(pot|planter|bowl|bucket)$", re.I)
_TRAY = re.compile(r"\btray$", re.I)
_GREENERY = re.compile(r"\b(plants?|foliage|herbs?|seedlings?|leaves|greenery)$", re.I)


def _readable(name: str) -> str:
    """ "planting_tray" as a person would write it."""
    words = name.replace("_", " ").strip()
    return words[:1].upper() + words[1:] if "_" in name else name


def _sentence(text: str) -> str:
    text = re.sub(r"\b(usb|led)\b", lambda m: m[0].upper(), _readable(text), flags=re.I)
    return text[:1].upper() + text[1:]


def draft(brief: Brief) -> Product:
    """The starter with its part names written as headings, ready for a person to read."""
    product = starter(brief)
    for part in product.parts:
        part.name = _sentence(part.name)
    return product


def _is_open_vessel(name: str) -> bool:
    return any(word in name.casefold() for word in ("shade", "cup", "bowl", "funnel"))


def _spanned(product: Product, parents: list, spec: AssemblyPart):
    """Where one roof or top sits across several posts, measured from the first post, and the
    width and depth that reach them all; None when each post carries its own copy. Copies
    wider than half the gap would run into each other, so those are one part too."""
    if len(parents) < 2 or spec.side != "top" or len(_slides(spec)) > 1:
        return None
    boxes = bounds(product)
    centres = [[sum(boxes[p.id][k]) / 2 for k in (0, 2)] for p in parents]
    gaps = [max(c[k] for c in centres) - min(c[k] for c in centres) for k in (0, 1)]
    if not any(gaps) or spec.width < gaps[0] / 2 or spec.depth < gaps[1] / 2:
        return None
    x, z = (sum(c[k] for c in centres) / len(centres) - centres[0][k] for k in (0, 1))
    reach = [
        max(own, gap) for own, gap in zip((spec.width, spec.depth), gaps, strict=True)
    ]
    return [round(x, 1), 0.0, round(z, 1)], reach


def _lift(product: Product, parent: Part, spec: AssemblyPart) -> float:
    """How far to raise an upright part fixed to the side of a shorter one, so that both
    stand on the same level instead of the taller going through the floor."""
    if spec.side in ("top", "bottom", "inside") or spec.axis != "upright":
        return 0.0
    if spec.tilt_forward or spec.tilt_sideways or not _POST.search(spec.name):
        return 0.0
    return round(max(0.0, (spec.height - sizes(product, parent)[2]) / 2), 1)


def _copies(product: Product, spec: AssemblyPart, made: dict, step: int) -> list[Part]:
    """Add the parts one proposed kind stands for: its pattern, on every copy of its parent."""
    added = []
    shape, width = spec.shape, spec.width
    oblong = spec.width != spec.depth and not spec.bottom_diameter
    if shape == "tray" and (oblong or _SHEET.search(_readable(spec.name))):
        shape = (
            "box"  # a tray is round; a panel, a roof or a shoe tray is a flat rectangle
        )
    depth = spec.depth if shape == "box" else width
    if _GREENERY.search(_readable(spec.name)):
        # Leaves, not a ball; one plant fills a pot that has no room for a row of them.
        shape = "plant"
        spec = spec.model_copy(
            update={"count": 1, "placement": "center"} if spec.count > 1 else {}
        )
    if _VESSEL.search(_readable(spec.name)) or (
        shape != "box" and _TRAY.search(_readable(spec.name))
    ):
        shape = "tray"
    if shape in _TAPERED and spec.bottom_diameter:
        depth = spec.bottom_diameter
    elif shape == "cone" and _is_open_vessel(spec.name):
        # The model often draws a shade or cup as a pointed cone; these are truncated.
        shape, width, depth = "cylinder", spec.width * 0.4, spec.width
    parents = made.get((spec.attached_to or "").casefold(), [None])
    middle = None
    if spanned := _spanned(product, parents, spec):
        middle, (width, depth) = spanned
    for parent in parents[:1] if middle else parents:
        slides = _slides(spec) if parent else [(0, 0)]
        lift = _lift(product, parent, spec) if parent else 0.0
        if lift:  # it runs past the whole face, so there is no upper and lower copy
            slides = list(dict.fromkeys((across, 0) for across, _ in slides))
        for slide in slides:
            if len(product.parts) >= 200:
                raise ValueError("The suggestion has too many parts. Ask for fewer.")
            part = Part(
                id=_new_id(product),
                name=_readable(spec.name),
                shape=shape,
                size=[width, depth, spec.height],
                # A post that something stands on is never lying down.
                axis="upright"
                if shape in ("tray", "plant") or _POST.search(spec.name)
                else spec.axis,
                material=spec.material,
                color=spec.color,
                step=step,
            )
            if parent is not None:
                # Resting on several equal posts, it lies flat; tilted, they pierce it.
                if not middle:
                    part.rotate = [spec.tilt_forward, 0, -spec.tilt_sideways]
                part.parent, part.side = parent.id, spec.side
                part.slide, part.joint = list(slide), spec.joint
                part.explode = _outward(spec.side, step - 1)
                part.at = middle or [0.0, lift, 0.0]
            product.parts.append(part)
            added.append(part)
    return added


def overall(product: Product, without: Container[str] = ()) -> list[float]:
    """The assembled product's extent along width, depth and height, mm."""
    boxes = [box for id_, box in bounds(product).items() if id_ not in without]
    if not boxes:
        return [0.0, 0.0, 0.0]
    span = [max(b[k][1] for b in boxes) - min(b[k][0] for b in boxes) for k in range(3)]
    return [span[0], span[2], span[1]]


def _sizes_along(part: Part, axis: int) -> tuple[int, ...]:
    """Which of a part's sizes run along the product's width (0), depth (1) or height (2).
    Round parts stay round, so both diameters change together."""
    if part.shape == "box":
        return (axis,)
    lengthwise = {"left_right": 0, "front_back": 1}.get(part.axis, 2)
    return (2,) if axis == lengthwise else (0, 1)


def sticking_out(product: Product) -> set[str]:
    """Parts on the sides of a body, such as a tap or a handle, and what they carry. Empty
    when they are most of the product, as the arms on a post are."""
    out: set[str] = set()
    for _ in product.parts:
        out |= {
            p.id
            for p in product.parts
            if p.side in ("left", "right", "front", "back") or p.parent in out
        }
    whole = overall(product)
    body = overall(product, out) if len(out) < len(product.parts) else [0.0] * 3
    return out if all(b >= 0.6 * w for b, w in zip(body, whole)) else set()


def _fit_stated_sizes(product: Product, brief: Brief) -> None:
    """Make the whole match the overall sizes the person gave. A round body cannot be as
    wide and as deep as stated once a tap adds to its depth: then the stated sizes are the
    body's, and the tap sticks out of them."""
    wanted = (brief.stated_width, brief.stated_depth, brief.stated_height)

    def met(without: Container[str] = ()) -> bool:
        return all(
            target is None or abs(size - target) <= 0.02 * target
            for size, target in zip(overall(product, without), wanted)
        )

    drawn = [(list(p.size), list(p.at)) for p in product.parts]
    extra = sticking_out(product)
    _scale_to(product, wanted)
    if met() or not extra:
        return
    fitted = [(list(p.size), list(p.at)) for p in product.parts]
    for part, (size, at) in zip(product.parts, drawn):
        part.size, part.at = size, at
    _scale_to(product, wanted, extra)
    if not met(extra):
        for part, (size, at) in zip(product.parts, fitted):
            part.size, part.at = size, at


def _scale_to(product: Product, wanted, without: Container[str] = ()) -> None:
    """Mated parts stay in contact, so only sizes change. A few passes settle tilted parts."""
    for _ in range(4):
        for axis, target in enumerate(wanted):
            if target is None:
                continue
            ratio = target / overall(product, without)[axis]
            for part in product.parts:
                for k in _sizes_along(part, axis):
                    part.size[k] = max(1.0, round(part.size[k] * ratio, 1))
                across = (0, 2, 1)[axis]  # a roof's offset to the middle of its posts
                part.at[across] = round(part.at[across] * ratio, 1)


def _name_overall_sizes(product: Product) -> None:
    """Make the largest width, depth and height named parameters, and use each name wherever
    a part has exactly that size, so one number resizes the matching parts together."""
    for axis, name in enumerate(("width", "depth", "height")):
        largest = max(part.size[axis] for part in product.parts)
        product.parameters[name] = largest
        for part in product.parts:
            if part.size[axis] == largest:
                part.size[axis] = name

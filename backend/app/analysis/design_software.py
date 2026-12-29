"""A software product's design as structured data: screens, the components on them,
navigation, links between screens and user journeys.

Everything is plain data that a person edits and a prototype is drawn from; nothing is a
picture. Changes from a model arrive as typed operations that are checked here before they are
applied, and the checks name problems a designer would care about (links to nowhere, screens
nobody can reach, inputs without labels) without claiming the design is usable or accessible.
"""

import re
from typing import Annotated, Literal

from pydantic import BaseModel, Field, ValidationError

from app.analysis.design_scene import Issue

ComponentType = Literal[
    "heading",
    "text",
    "button",
    "input",
    "image",
    "list",
    "card",
    "table",
    "form",
    "tabs",
    "navbar",
    "sidebar",
    "dialog",
    # A figure that matters at a glance: text names it, items hold its value and a note.
    "stat",
]
Width = Literal["full", "half", "third"]
Style = Literal["primary", "secondary", "plain"]
# When a component shows: always (""), or only while the screen is empty or has failed.
State = Literal["", "empty", "error"]


class Component(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    type: ComponentType
    # The visible words: a heading, a paragraph, a button label, an input's label, alt text.
    text: str = Field(default="", max_length=300)
    placeholder: str = Field(default="", max_length=120)
    # List entries, table columns, tab names, the choices of an input, a figure and its note.
    items: list[Annotated[str, Field(max_length=80)]] = Field(
        default_factory=list, max_length=12
    )
    # Example rows of a table, with cells separated by "|".
    rows: list[Annotated[str, Field(max_length=200)]] = Field(
        default_factory=list, max_length=12
    )
    # The screen a click or tap goes to (a button, a card, a list entry's screen).
    target: str | None = Field(default=None, max_length=40)
    width: Width = "full"
    style: Style = "primary"
    required: bool = False
    state: State = ""


class Screen(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=60)
    route: str = Field(default="", max_length=80)
    # Who uses it; empty for everybody. The menu shows a person only their own screens.
    role: str = Field(default="", max_length=30)
    components: list[Component] = Field(default_factory=list, max_length=40)


class NavItem(BaseModel):
    label: str = Field(min_length=1, max_length=40)
    screen: str = Field(max_length=40)


class Navigation(BaseModel):
    kind: Literal["none", "top", "tabs"] = "top"
    items: list[NavItem] = Field(default_factory=list, max_length=20)


class Journey(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=80)
    steps: list[Annotated[str, Field(max_length=40)]] = Field(
        min_length=2, max_length=12
    )


class Requirement(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    title: str = Field(min_length=1, max_length=120)
    priority: Literal["must", "should", "could"] = "should"
    # The screens that deliver it.
    screens: list[Annotated[str, Field(max_length=40)]] = Field(
        default_factory=list, max_length=10
    )


class EntityLink(BaseModel):
    to: str = Field(max_length=40)
    kind: Literal["has_one", "has_many", "many_to_many"] = "has_many"


class Entity(BaseModel):
    """A thing the product stores, with its fields written as "name: type"."""

    id: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=40)
    fields: list[Annotated[str, Field(max_length=60)]] = Field(
        default_factory=list, max_length=20
    )
    links: list[EntityLink] = Field(default_factory=list, max_length=10)


class Service(BaseModel):
    """A part of the system: the app people use, an API, a database, a queue or an outside
    service. `uses` names the services it calls."""

    id: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=60)
    kind: Literal["app", "api", "database", "queue", "external"]
    tech: str = Field(default="", max_length=60)
    uses: list[Annotated[str, Field(max_length=40)]] = Field(
        default_factory=list, max_length=8
    )


class StackChoice(BaseModel):
    layer: str = Field(min_length=1, max_length=40)
    choice: str = Field(min_length=1, max_length=60)
    why: str = Field(default="", max_length=200)


class SoftwareDoc(BaseModel):
    name: str = Field(default="Untitled app", max_length=80)
    platform: Literal["web", "mobile", "both"] = "both"
    start: str | None = Field(default=None, max_length=40)
    screens: list[Screen] = Field(default_factory=list, max_length=30)
    journeys: list[Journey] = Field(default_factory=list, max_length=10)
    navigation: Navigation = Field(default_factory=Navigation)
    requirements: list[Requirement] = Field(default_factory=list, max_length=30)
    entities: list[Entity] = Field(default_factory=list, max_length=20)
    services: list[Service] = Field(default_factory=list, max_length=12)
    stack: list[StackChoice] = Field(default_factory=list, max_length=12)


# ---- checking -----------------------------------------------------------------------------


def links(screen: Screen) -> set[str]:
    return {c.target for c in screen.components if c.target}


def menu(doc: SoftwareDoc, screen: Screen) -> set[str]:
    """Screens the menu offers on `screen`: everybody's, and those of the same role."""
    if doc.navigation.kind == "none":
        return set()
    role = {s.id: s.role for s in doc.screens}
    return {
        i.screen
        for i in doc.navigation.items
        if role.get(i.screen, "") in ("", screen.role)
    }


def reachable(doc: SoftwareDoc) -> set[str]:
    """Screens a person can get to from the start screen by tapping links or navigation."""
    known = {s.id: s for s in doc.screens}
    start = (
        doc.start
        if doc.start in known
        else (doc.screens[0].id if doc.screens else None)
    )
    if start is None:
        return set()
    seen, queue = {start}, [start]
    while queue:
        here = queue.pop()
        for nxt in (links(known[here]) | menu(doc, known[here])) & known.keys():
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return seen


def check(doc: SoftwareDoc) -> list[Issue]:
    issues: list[Issue] = []

    def add(severity, code, message, ids=()):
        issues.append(
            Issue(severity=severity, code=code, message=message, ids=list(ids))
        )

    ids = [s.id for s in doc.screens] + [
        c.id for s in doc.screens for c in s.components
    ]
    if len(ids) != len(set(ids)):
        add("error", "duplicate_id", "Two screens or components share an id.")
    screens = {s.id: s for s in doc.screens}
    if doc.start is not None and doc.start not in screens:
        add("error", "bad_start", "The start screen does not exist.")
    routes = [s.route for s in doc.screens if s.route]
    for route in {r for r in routes if routes.count(r) > 1}:
        add("warning", "duplicate_route", f"Two screens use the route {route}.")
    for s in doc.screens:
        if not s.components:
            add("warning", "empty_screen", f"{s.name} has nothing on it yet.", [s.id])
        states = {c.state for c in s.components}
        kinds = {c.type for c in s.components}
        if "list" in kinds and "empty" not in states:
            add(
                "warning",
                "no_empty_state",
                f"{s.name} does not say what people see before there is anything to list.",
                [s.id],
            )
        if "input" in kinds and "error" not in states:
            add(
                "warning",
                "no_error_state",
                f"{s.name} takes input but does not say what happens when it fails.",
                [s.id],
            )
        for c in s.components:
            if c.target is not None and c.target not in screens:
                add(
                    "error",
                    "broken_link",
                    f"A {c.type} on {s.name} links to a screen that does not exist.",
                    [s.id, c.id],
                )
            if c.type == "button" and not c.text.strip():
                add(
                    "warning",
                    "unlabelled",
                    f"A button on {s.name} has no label.",
                    [c.id],
                )
            if c.type == "input" and not c.text.strip():
                add(
                    "warning",
                    "unlabelled",
                    f"An input on {s.name} has no label, so it would be unclear to "
                    "screen-reader users.",
                    [c.id],
                )
            if c.type == "image" and not c.text.strip():
                add(
                    "warning",
                    "no_alt",
                    f"An image on {s.name} has no description.",
                    [c.id],
                )
            if c.type == "button" and c.target is None:
                add(
                    "warning",
                    "inert_button",
                    f"The button '{c.text or 'unlabelled'}' on {s.name} goes nowhere in "
                    "the prototype.",
                    [c.id],
                )
    for item in doc.navigation.items:
        if item.screen not in screens:
            add(
                "error",
                "broken_nav",
                f"The menu item '{item.label}' points to no screen.",
            )
    if doc.screens:
        reach = reachable(doc)
        for s in doc.screens:
            if s.id not in reach:
                add(
                    "warning",
                    "unreachable",
                    f"{s.name} cannot be reached from the start screen.",
                    [s.id],
                )
    for j in doc.journeys:
        missing = [step for step in j.steps if step not in screens]
        if missing:
            add(
                "error", "bad_journey", f"The journey '{j.name}' uses a missing screen."
            )
            continue
        for a, b in zip(j.steps, j.steps[1:]):
            if b not in links(screens[a]) | menu(doc, screens[a]):
                add(
                    "warning",
                    "journey_gap",
                    f"In '{j.name}', nothing on {screens[a].name} leads to {screens[b].name}.",
                    [a, b],
                )
    for r in doc.requirements:
        if not r.screens:
            add(
                "warning",
                "requirement_unplaced",
                f"No screen delivers '{r.title}'.",
                [r.id],
            )
        elif any(sid not in screens for sid in r.screens):
            add(
                "error",
                "bad_requirement",
                f"'{r.title}' names a missing screen.",
                [r.id],
            )
    entities = {e.id for e in doc.entities}
    for e in doc.entities:
        if any(link.to not in entities for link in e.links):
            add(
                "error",
                "bad_entity_link",
                f"{e.name} links to a missing entity.",
                [e.id],
            )
        if not e.fields:
            add("warning", "entity_empty", f"{e.name} has no fields yet.", [e.id])
    names = {v.id for v in doc.services}
    for v in doc.services:
        if any(u not in names for u in v.uses):
            add("error", "bad_service_use", f"{v.name} uses a missing service.", [v.id])
    if doc.entities and not any(v.kind == "database" for v in doc.services):
        add(
            "warning",
            "no_database",
            "The design stores data but has no database service.",
        )
    return issues


# ---- what it needs besides screens ----------------------------------------------------------

_PERSONAL = re.compile(
    r"\b(patients?|clinics?|medical|health|hospitals?|doctors?|students?|pupils?|child\w*"
    r"|aadhaar|salar\w+|loans?)\b",
    re.IGNORECASE,
)
# The app serves many of these, each with its own people and records.
_TENANTS = re.compile(
    r"\b(clinic|hospital|school|college|hostel|shop|store|restaurant|salon|gym|branch"
    r"|compan|business|organi[sz]ation|societ)(?:s|es|y|ies)\b",
    re.IGNORECASE,
)
_TENANT = re.compile(
    r"\b(clinic|hospital|school|college|hostel|shop|store|restaurant|salon|gym|branch"
    r"|company|business|organi[sz]ation|society|tenant|account)\b",
    re.IGNORECASE,
)
_PROOF = re.compile(r"password|passcode|\botp\b|\bcode\b|\bpin\b", re.IGNORECASE)
_RIGHTS = re.compile(r"\b(role|permission|access level|staff type)s?\b", re.IGNORECASE)
_TRAIL = re.compile(r"\b(audit|access|activity|change) (?:log|trail|history)", re.I)


def _signed_in(doc: SoftwareDoc) -> bool:
    """Whether each kind of user passes a screen that asks for proof of who they are."""
    proof = [
        s
        for s in doc.screens
        if any(c.type == "input" and _PROOF.search(c.text) for c in s.components)
    ]
    roles = {s.id: s.role for s in doc.screens}
    behind = {roles.get(t) for s in proof for t in links(s)}
    wanted = {s.role for s in doc.screens if s.role}
    return bool(proof) and wanted <= behind


def _copied(doc: SoftwareDoc) -> bool:
    """Whether a record repeats another's details ("Patient name") without pointing to it."""
    for e in doc.entities:
        joined = {link.to for link in e.links}
        for other in doc.entities:
            if other.id == e.id or other.id in joined:
                continue
            if e.id in {link.to for link in other.links}:
                continue
            name = other.name.casefold()
            if any(f.casefold().startswith(name) for f in e.fields):
                return True
    return False


def needs(doc: SoftwareDoc, purpose: str = "") -> list[dict]:
    """What the app needs beyond its screens, and whether the design has it. A review is never
    marked done here: a drawing does not show that records are safe."""
    # An app people sign in to keeps records about them, planned or not.
    keeps = bool(doc.entities) or any(
        c.type == "input" and _PROOF.search(c.text)
        for s in doc.screens
        for c in s.components
    )
    if not keeps and not any(s.role for s in doc.screens):
        return []
    said = " ".join([doc.name, purpose, *(e.name for e in doc.entities)])
    stored = " ".join(
        [*(e.name for e in doc.entities), *(f for e in doc.entities for f in e.fields)]
    )
    planned = f"{stored} " + " ".join(r.title for r in doc.requirements)
    personal = bool(_PERSONAL.search(said))
    roles = {s.role.casefold() for s in doc.screens if s.role}
    rows: list[tuple[str, str, str]] = []

    def need(name: str, why: str, there: bool) -> None:
        rows.append((name, why, "modelled" if there else "missing"))

    if personal or roles:
        need(
            "Sign-in for every kind of user",
            "Only the right person opens the right screens.",
            _signed_in(doc),
        )
    if _TENANTS.search(purpose):
        owner = [e for e in doc.entities if _TENANT.search(e.name)]
        linked = {link.to for e in doc.entities for link in e.links}
        need(
            "Each organisation's records kept apart",
            "One clinic, shop or school must never see another's people.",
            any(e.links or e.id in linked for e in owner),
        )
    if len(roles) > 1:
        need(
            "Permissions for each role",
            "What each person may see and change, and what they may not.",
            bool(_RIGHTS.search(planned)),
        )
    if len(doc.entities) > 1:
        need(
            "Records that point to each other",
            "An appointment should point to its patient, not hold a second copy of the name.",
            any(e.links for e in doc.entities) and not _copied(doc),
        )
    if personal:
        need(
            "A log of who opened which record",
            "Personal records need a trail when something goes wrong.",
            bool(_TRAIL.search(planned)),
        )
        rows.append(
            (
                "Privacy and consent",
                "A qualified person reviews what is kept, who sees it and when it is deleted.",
                "to_test",
            )
        )
    if keeps:
        rows.append(
            ("Security", "Someone other than the builder tries to get in.", "to_test")
        )
        rows.append(
            (
                "Backup and recovery",
                "Can yesterday's records be brought back?",
                "to_test",
            )
        )
    return [{"name": n, "why": w, "state": state} for n, w, state in rows]


# ---- operations ---------------------------------------------------------------------------


class AddScreen(BaseModel):
    op: Literal["add_screen"]
    name: str = Field(min_length=1, max_length=60)
    route: str = Field(default="", max_length=80)


class RemoveScreen(BaseModel):
    op: Literal["remove_screen"]
    id: str


class RenameScreen(BaseModel):
    op: Literal["rename_screen"]
    id: str
    name: str = Field(min_length=1, max_length=60)


class AddComponent(BaseModel):
    op: Literal["add_component"]
    screen: str
    type: ComponentType
    text: str = Field(default="", max_length=300)
    placeholder: str = Field(default="", max_length=120)
    items: list[Annotated[str, Field(max_length=80)]] = Field(
        default_factory=list, max_length=12
    )
    target: str | None = Field(default=None, max_length=40)
    width: Width = "full"
    style: Style = "primary"
    required: bool = False
    state: State = ""
    index: int | None = Field(default=None, ge=0, le=40)


class UpdateComponent(BaseModel):
    op: Literal["update_component"]
    screen: str
    id: str
    text: str | None = Field(default=None, max_length=300)
    placeholder: str | None = Field(default=None, max_length=120)
    items: list[Annotated[str, Field(max_length=80)]] | None = Field(
        default=None, max_length=12
    )
    width: Width | None = None
    style: Style | None = None
    required: bool | None = None
    state: State | None = None


class MoveComponent(BaseModel):
    op: Literal["move_component"]
    screen: str
    id: str
    index: int = Field(ge=0, le=40)


class RemoveComponent(BaseModel):
    op: Literal["remove_component"]
    screen: str
    id: str


class LinkComponent(BaseModel):
    op: Literal["link_component"]
    screen: str
    id: str
    target: str | None = None


class SetNavigation(BaseModel):
    op: Literal["set_navigation"]
    kind: Literal["none", "top", "tabs"]
    items: list[NavItem] = Field(default_factory=list, max_length=8)


class SetStart(BaseModel):
    op: Literal["set_start"]
    screen: str


class AddJourney(BaseModel):
    op: Literal["add_journey"]
    name: str = Field(min_length=1, max_length=80)
    steps: list[Annotated[str, Field(max_length=40)]] = Field(
        min_length=2, max_length=12
    )


class RemoveJourney(BaseModel):
    op: Literal["remove_journey"]
    id: str


class AddRequirement(BaseModel):
    op: Literal["add_requirement"]
    title: str = Field(min_length=1, max_length=120)
    priority: Literal["must", "should", "could"] = "should"
    screens: list[Annotated[str, Field(max_length=40)]] = Field(
        default_factory=list, max_length=10
    )


class AddEntity(BaseModel):
    op: Literal["add_entity"]
    name: str = Field(min_length=1, max_length=40)
    fields: list[Annotated[str, Field(max_length=60)]] = Field(
        default_factory=list, max_length=20
    )
    # Ids of entities this one links to, with how.
    links: list[EntityLink] = Field(default_factory=list, max_length=10)


class AddService(BaseModel):
    op: Literal["add_service"]
    name: str = Field(min_length=1, max_length=60)
    kind: Literal["app", "api", "database", "queue", "external"]
    tech: str = Field(default="", max_length=60)
    uses: list[Annotated[str, Field(max_length=40)]] = Field(
        default_factory=list, max_length=8
    )


class SetStack(BaseModel):
    op: Literal["set_stack"]
    layer: str = Field(min_length=1, max_length=40)
    choice: str = Field(min_length=1, max_length=60)
    why: str = Field(default="", max_length=200)


class RemovePlanItem(BaseModel):
    op: Literal["remove_plan_item"]
    kind: Literal["requirement", "entity", "service", "stack"]
    id: str = Field(max_length=40)


Operation = Annotated[
    AddScreen
    | RemoveScreen
    | RenameScreen
    | AddComponent
    | UpdateComponent
    | MoveComponent
    | RemoveComponent
    | LinkComponent
    | SetNavigation
    | SetStart
    | AddJourney
    | RemoveJourney
    | AddRequirement
    | AddEntity
    | AddService
    | SetStack
    | RemovePlanItem,
    Field(discriminator="op"),
]


class OperationList(BaseModel):
    operations: list[Operation] = Field(max_length=40)


def _next(doc: SoftwareDoc, stem: str) -> str:
    taken = {s.id for s in doc.screens} | {
        c.id for s in doc.screens for c in s.components
    }
    taken |= {j.id for j in doc.journeys}
    taken |= {x.id for x in [*doc.requirements, *doc.entities, *doc.services]}
    n = 1
    while f"{stem}-{n}" in taken:
        n += 1
    return f"{stem}-{n}"


def _screen(doc: SoftwareDoc, ident: str) -> Screen:
    for s in doc.screens:
        if s.id == ident:
            return s
    raise KeyError(f"There is no screen '{ident}'.")


def _component(screen: Screen, ident: str) -> Component:
    for c in screen.components:
        if c.id == ident:
            return c
    raise KeyError(f"There is no component '{ident}' on {screen.name}.")


def _slug(name: str) -> str:
    return "/" + "-".join(
        "".join(ch for ch in name.lower() if ch.isalnum() or ch == " ").split()
    )


COMPONENT_EDITS = (
    "text", "placeholder", "items", "width", "style", "required", "state",
)  # fmt: skip


def _apply(doc: SoftwareDoc, op) -> str:
    if isinstance(op, AddScreen):
        if len(doc.screens) >= 30:
            raise ValueError("The design has reached its screen limit.")
        screen = Screen(
            id=_next(doc, "screen"), name=op.name, route=op.route or _slug(op.name)
        )
        doc.screens.append(screen)
        if doc.start is None:
            doc.start = screen.id
        return f"Added the screen {screen.name}."
    if isinstance(op, RemoveScreen):
        screen = _screen(doc, op.id)
        doc.screens.remove(screen)
        for s in doc.screens:
            for c in s.components:
                if c.target == screen.id:
                    c.target = None
        doc.navigation.items = [
            i for i in doc.navigation.items if i.screen != screen.id
        ]
        doc.journeys = [j for j in doc.journeys if screen.id not in j.steps]
        if doc.start == screen.id:
            doc.start = doc.screens[0].id if doc.screens else None
        return f"Removed {screen.name} and the links to it."
    if isinstance(op, RenameScreen):
        _screen(doc, op.id).name = op.name
        return f"Renamed the screen to {op.name}."
    if isinstance(op, AddComponent):
        screen = _screen(doc, op.screen)
        if len(screen.components) >= 40:
            raise ValueError(f"{screen.name} has reached its component limit.")
        if op.target is not None:
            _screen(doc, op.target)
        made = Component(
            id=_next(doc, "c"),
            **op.model_dump(exclude={"op", "screen", "index"}),
        )
        at = (
            len(screen.components)
            if op.index is None
            else min(op.index, len(screen.components))
        )
        screen.components.insert(at, made)
        return f"Added a {made.type} to {screen.name}."
    if isinstance(op, UpdateComponent):
        comp = _component(_screen(doc, op.screen), op.id)
        for key in COMPONENT_EDITS:
            value = getattr(op, key)
            if value is not None:
                setattr(comp, key, value)
        return f"Changed the {comp.type}."
    if isinstance(op, MoveComponent):
        screen = _screen(doc, op.screen)
        comp = _component(screen, op.id)
        screen.components.remove(comp)
        screen.components.insert(min(op.index, len(screen.components)), comp)
        return f"Moved the {comp.type}."
    if isinstance(op, RemoveComponent):
        screen = _screen(doc, op.screen)
        screen.components.remove(_component(screen, op.id))
        return f"Removed a component from {screen.name}."
    if isinstance(op, LinkComponent):
        comp = _component(_screen(doc, op.screen), op.id)
        if op.target is not None:
            _screen(doc, op.target)
        comp.target = op.target
        return "Linked the component." if op.target else "Removed the link."
    if isinstance(op, SetNavigation):
        for item in op.items:
            _screen(doc, item.screen)
        doc.navigation = Navigation(kind=op.kind, items=op.items)
        return "Changed the navigation."
    if isinstance(op, SetStart):
        doc.start = _screen(doc, op.screen).id
        return "Set the start screen."
    if isinstance(op, AddJourney):
        for step in op.steps:
            _screen(doc, step)
        doc.journeys.append(
            Journey(id=_next(doc, "journey"), name=op.name, steps=op.steps)
        )
        return f"Added the journey {op.name}."
    if isinstance(op, RemoveJourney):
        found = next((j for j in doc.journeys if j.id == op.id), None)
        if found is None:
            raise KeyError(f"There is no journey '{op.id}'.")
        doc.journeys.remove(found)
        return f"Removed the journey {found.name}."
    if isinstance(op, AddRequirement):
        for sid in op.screens:
            _screen(doc, sid)
        doc.requirements.append(
            Requirement(
                id=_next(doc, "req"),
                title=op.title,
                priority=op.priority,
                screens=op.screens,
            )
        )
        return f"Added the requirement {op.title}."
    if isinstance(op, AddEntity):
        known = {e.id for e in doc.entities}
        if any(link.to not in known for link in op.links):
            raise KeyError("An entity can only link to entities that already exist.")
        doc.entities.append(
            Entity(
                id=_next(doc, "entity"),
                name=op.name,
                fields=op.fields,
                links=op.links,
            )
        )
        return f"Added the data entity {op.name}."
    if isinstance(op, AddService):
        known = {v.id for v in doc.services}
        if any(u not in known for u in op.uses):
            raise KeyError("A service can only use services that already exist.")
        doc.services.append(
            Service(
                id=_next(doc, "service"),
                name=op.name,
                kind=op.kind,
                tech=op.tech,
                uses=op.uses,
            )
        )
        return f"Added the {op.kind} {op.name}."
    if isinstance(op, SetStack):
        doc.stack = [c for c in doc.stack if c.layer.lower() != op.layer.lower()]
        doc.stack.append(StackChoice(layer=op.layer, choice=op.choice, why=op.why))
        return f"Set {op.layer} to {op.choice}."
    if isinstance(op, RemovePlanItem):
        if op.kind == "stack":
            doc.stack = [c for c in doc.stack if c.layer != op.id]
            return f"Removed the {op.id} choice."
        group = {
            "requirement": doc.requirements,
            "entity": doc.entities,
            "service": doc.services,
        }[op.kind]
        found = next((x for x in group if x.id == op.id), None)
        if found is None:
            raise KeyError(f"There is no {op.kind} '{op.id}'.")
        group.remove(found)
        # Nothing may keep pointing at what was removed.
        for e in doc.entities:
            e.links = [link for link in e.links if link.to != op.id]
        for v in doc.services:
            v.uses = [u for u in v.uses if u != op.id]
        return f"Removed the {op.kind} {getattr(found, 'name', None) or found.title}."
    raise ValueError("Unknown operation.")


class Outcome(BaseModel):
    document: SoftwareDoc
    applied: list[str] = Field(default_factory=list)
    refused: list[dict] = Field(default_factory=list)


def apply_operations(doc: SoftwareDoc, raw: list) -> Outcome:
    """Apply what is valid, in order, to a copy; each refused operation says why."""
    work = doc.model_copy(deep=True)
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
            SoftwareDoc.model_validate(trial.model_dump())
        except (KeyError, ValueError, ValidationError) as exc:
            reason = (
                exc.args[0] if isinstance(exc, KeyError) else str(exc).split("\n")[0]
            )
            refused.append({"operation": op.model_dump(), "reason": str(reason)})
            continue
        applied.append(done)
        work = trial
    return Outcome(document=work, applied=applied, refused=refused)


def describe(doc: SoftwareDoc) -> str:
    lines = [f"App: {doc.name} ({doc.platform}). Start: {doc.start}."]
    for s in doc.screens:
        lines.append(f"{s.id}: {s.name}" + (f" (for {s.role})" if s.role else ""))
        for c in s.components:
            bits = [c.text if c.type != "stat" else f"{c.text}: {' '.join(c.items)}"]
            if not c.text:
                bits = [", ".join(c.items)]
            if c.target:
                bits.append(f"-> {c.target}")
            if c.state:
                bits.append(f"(only when {c.state})")
            lines.append(f"  {c.id} {c.type}: {' '.join(b for b in bits if b)}")
    for r in doc.requirements:
        lines.append(
            f"{r.id} requirement ({r.priority}): {r.title} -> {', '.join(r.screens)}"
        )
    for e in doc.entities:
        lines.append(f"{e.id} entity {e.name}: {', '.join(e.fields)}")
    for v in doc.services:
        lines.append(f"{v.id} {v.kind} {v.name} ({v.tech}) uses {', '.join(v.uses)}")
    if doc.navigation.kind != "none":
        lines.append(
            "Navigation: "
            + ", ".join(f"{i.label}->{i.screen}" for i in doc.navigation.items)
        )
    return "\n".join(lines)


# ---- a build plan read from the design ----------------------------------------------------

# Rule-of-thumb hours to build each kind of component, including its states and wiring. They
# are assumptions for a first conversation, not an estimate from anyone's team.
HOURS = {
    "heading": 0.25, "text": 0.25, "button": 0.5, "input": 0.75, "image": 1.0,
    "list": 3.0, "card": 2.0, "table": 4.0, "form": 4.0, "tabs": 2.0, "navbar": 3.0,
    "sidebar": 3.0, "dialog": 2.0, "stat": 1.0,
}  # fmt: skip
SCREEN_HOURS = 3.0  # layout, routing and state for each screen
TESTING_SHARE = 0.25  # of the build hours, for testing and fixing
ENTITY_HOURS = 6.0  # table, endpoints and validation for each stored entity
SERVICE_HOURS = {"app": 0.0, "api": 8.0, "database": 4.0, "queue": 6.0, "external": 6.0}


def build_plan(doc: SoftwareDoc, hourly_rate: float | None = None) -> dict:
    """Milestones, screen effort and a cost, all computed from the saved screens and journeys."""
    screens = {s.id: s for s in doc.screens}
    hours = {
        s.id: round(SCREEN_HOURS + sum(HOURS[c.type] for c in s.components), 1)
        for s in doc.screens
    }
    placed: set[str] = set()
    milestones = []
    for journey in doc.journeys:
        ids = [
            i for i in dict.fromkeys(journey.steps) if i in screens and i not in placed
        ]
        if ids:
            placed.update(ids)
            milestones.append((f"Build the {journey.name} flow", ids))
    rest = [s.id for s in doc.screens if s.id not in placed]
    if rest:
        milestones.append(("Build the remaining screens", rest))
    backend = round(
        ENTITY_HOURS * len(doc.entities)
        + sum(SERVICE_HOURS[v.kind] for v in doc.services),
        1,
    )
    build = round(sum(hours.values()) + backend, 1)
    testing = round(build * TESTING_SHARE, 1)
    rows = [
        {
            "title": title,
            "screens": [screens[i].name for i in ids],
            "hours": round(sum(hours[i] for i in ids), 1),
        }
        for title, ids in milestones
    ]
    if backend:
        rows.append(
            {
                "title": "Build the data model and services",
                "screens": [],
                "hours": backend,
            }
        )
    if doc.screens or backend:
        rows.append({"title": "Test and fix", "screens": [], "hours": testing})
    total = round(build + testing, 1)
    return {
        "milestones": rows,
        "screens": [
            {
                "id": s.id,
                "name": s.name,
                "components": len(s.components),
                "hours": hours[s.id],
            }
            for s in doc.screens
        ],
        "total_hours": total,
        "hourly_rate": hourly_rate,
        "cost": round(total * hourly_rate) if hourly_rate else None,
        "note": "Hours are rule-of-thumb assumptions per screen and component, not a quote. "
        "Replace them with your team's own figures before relying on them.",
    }


def plan_operations(plan: dict) -> list[dict]:
    """The execution record changes that put this plan's milestones and tasks on the board."""
    operations = []
    for row in plan["milestones"]:
        operations.append(
            {
                "op": "add_item",
                "collection": "milestones",
                "item": {"title": row["title"]},
            }
        )
        for name in row["screens"] or [row["title"]]:
            title = name if not row["screens"] else f"Build {name}"
            operations.append(
                {
                    "op": "add_item",
                    "collection": "tasks",
                    "item": {
                        "title": title[:120],
                        "detail": f"Part of: {row['title']}. About {row['hours']} h for "
                        "the milestone (rule of thumb).",
                    },
                }
            )
    return operations[:40]


# ---- a first structure from a short brief -------------------------------------------------


class Record(BaseModel):
    """A thing the app keeps, such as an appointment, and what is known about each one."""

    name: str = Field(min_length=1, max_length=40)
    fields: list[Annotated[str, Field(max_length=40)]] = Field(max_length=6)


class Action(BaseModel):
    label: str = Field(min_length=1, max_length=40)
    goes_to: str = Field(default="", max_length=60)


class ScreenBrief(BaseModel):
    """One screen for one kind of user, with example content in the app's own subject."""

    name: str = Field(min_length=1, max_length=40)
    role: str = Field(default="", max_length=30)
    shows: Literal["status", "list", "form", "record", "figures"] = "list"
    says: str = Field(default="", max_length=160)
    # "Label: value", the most important first.
    facts: list[Annotated[str, Field(max_length=80)]] = Field(
        default_factory=list, max_length=6
    )
    # List rows, "title, detail, detail".
    entries: list[Annotated[str, Field(max_length=80)]] = Field(
        default_factory=list, max_length=6
    )
    columns: list[Annotated[str, Field(max_length=30)]] = Field(
        default_factory=list, max_length=5
    )
    rows: list[Annotated[str, Field(max_length=160)]] = Field(
        default_factory=list, max_length=6
    )
    # A field to fill in; "Doctor: Dr Rao, Dr Iyer" is a choice.
    fields: list[Annotated[str, Field(max_length=160)]] = Field(
        default_factory=list, max_length=8
    )
    actions: list[Action] = Field(default_factory=list, max_length=3)
    when_empty: str = Field(default="", max_length=160)
    when_it_fails: str = Field(default="", max_length=160)
    # A form's words once it has worked: what was done, and what happens next.
    when_done: str = Field(default="", max_length=200)

    # The model has to answer every one, or it leaves out what makes a screen worth opening.
    model_config = {
        "json_schema_extra": lambda schema: schema.update(
            required=list(schema["properties"])
        )
    }


# What a screen is nothing without.
_CONTENT = {
    "status": ("facts",),
    "figures": ("facts",),
    "record": ("facts",),
    "list": ("entries", "rows"),
    "form": ("fields",),
}


def bare_screens(brief: "Brief") -> list[str]:
    """Screens that show nothing of what they say they show, as things to ask for."""
    return [
        f"{s.name} ({s.shows}) needs {' or '.join(_CONTENT[s.shows])}"
        for s in brief.screens
        if not any(getattr(s, field) for field in _CONTENT[s.shows])
    ]


_FOR_PHONES = re.compile(
    r"\b(mobile|phone|android|ios|iphone) apps?\b|\bon (a|the|their|your|my) "
    r"((mobile|smart) ?)?(phone|mobile)s?\b|\b(smartphones?|mobile[- ](first|only))\b",
    re.I,
)
_FOR_COMPUTERS = re.compile(
    r"\bweb[- ]?(app|tool|based|portal|only)s?\b|\bdesktops?\b|\bin (a|the|their) browser\b"
    r"|\bon (a|the|their|your|my) (computer|laptop|pc)s?\b",
    re.I,
)


def keep_stated_platform(brief: "Brief", text: str) -> "Brief":
    """The screens the person said it is for, not the model's guess at them."""
    phones, computers = _FOR_PHONES.search(text), _FOR_COMPUTERS.search(text)
    if re.search(r"\bresponsive\b", text, re.I) or (phones and computers):
        return brief.model_copy(update={"platform": "both"})
    if phones or computers:
        return brief.model_copy(update={"platform": "mobile" if phones else "web"})
    return brief


AppKind = Literal["marketplace", "booking", "dashboard", "content", "generic"]


class Brief(BaseModel):
    """What a first structure is built from. The model fills this in; code builds the screens."""

    name: str = Field(default="My app", max_length=80)
    kind: AppKind = "generic"
    platform: Literal["web", "mobile", "both"] = "both"
    # Things people do in the app, one screen each (for example "Track an order").
    features: list[Annotated[str, Field(max_length=60)]] = Field(
        default_factory=list, max_length=8
    )
    # One sentence on what the app does for a person, from what they wrote.
    summary: str = Field(default="", max_length=200)
    # Up to three example rows for the lists, in the app's own subject ("Algebra revision,
    # 45 min"). They are examples of the content, labelled as such on screen.
    sample_entries: list[Annotated[str, Field(max_length=60)]] = Field(
        default_factory=list, max_length=3
    )
    records: list[Record] = Field(default_factory=list, max_length=4)
    screens: list[ScreenBrief] = Field(default_factory=list, max_length=12)


def _c(doc, screen, type_, **fields):
    screen.components.append(Component(id=_next(doc, "c"), type=type_, **fields))


_ENTRY = re.compile(
    r"\b(add|apply|ask|book|build|buy|create|donate|enter|invite|join|log|make|order|pay|"
    r"plan|post|publish|record|register|rent|report|request|reserve|schedule|sell|send|"
    r"share|submit|swap|upload|write)\b",
    re.I,
)
_BROWSE = re.compile(
    r"\b(browse|check|compare|find|read|search|see|track|view)\b", re.I
)
_FIGURES = re.compile(
    r"\b(analytics|dashboard|figures|insights|reports|trends)\b", re.I
)
_MESSAGES = re.compile(r"\b(alert|message|notif\w*|remind\w*|sms|whatsapp)", re.I)
_PAYMENTS = re.compile(r"\b(buy|checkout|donate|pay\w*|subscri\w*)", re.I)
DETAIL = {
    "marketplace": "Item details",
    "booking": "Booking",
    "dashboard": "Record details",
    "content": "Article",
}


def _words(text: str) -> set[str]:
    """Words that can match a feature to a record, without plural endings."""
    return {w.rstrip("s") for w in re.findall(r"[a-z]{3,}", text.lower())}


def _record_for(feature: str, records: list[Record]) -> Record | None:
    """The record a feature is about: the one named in it, or the main one."""
    named = [r for r in records if _words(r.name) & _words(feature)]
    return (named or records or [None])[0]


def _field_type(name: str) -> str:
    words = _words(name)
    for kind, signs in (
        ("date", {"date", "day", "birthday"}),
        ("time", {"time", "hour"}),
        ("decimal", {"price", "amount", "cost", "fee", "total"}),
        ("integer", {"age", "count", "number", "quantity", "seat", "stock"}),
    ):
        # A phone number is digits to read out, not a quantity.
        if words & signs and not words & {"phone", "mobile"}:
            return kind
    return "text"


def _draw_entry(doc, page: Screen, feature: str, record: Record | None, done: Screen):
    _c(doc, page, "heading", text=feature)
    fields = record.fields if record and record.fields else ["Name", "Details"]
    for name in fields:
        needed = not _words(name) & {"comment", "detail", "note", "photo", "reason"}
        _c(doc, page, "input", text=name.capitalize(), required=needed)
    _c(
        doc,
        page,
        "text",
        text="This was not saved. Check the details above and try again.",
        state="error",
    )
    _c(doc, page, "button", text=feature, target=done.id)


def _draw_figures(doc, page: Screen, feature: str, record: Record | None):
    _c(doc, page, "heading", text=feature)
    _c(doc, page, "tabs", items=["This week", "This month", "All time"])
    _c(
        doc,
        page,
        "table",
        text=f"{record.name if record else 'Entries'} by period",
        items=["Period", "Count", "Change"],
    )
    _c(doc, page, "text", text="Figures appear after the first entry.", state="empty")


def _draw_browse(doc, page: Screen, feature: str, label: str, samples, detail: Screen):
    _c(doc, page, "heading", text=feature)
    _c(doc, page, "input", text="Search", placeholder=f"Search {label.lower()}")
    _c(doc, page, "list", text=label, items=samples, target=detail.id)
    _c(doc, page, "text", text=f"Nothing in {label.lower()} yet.", state="empty")
    _c(
        doc,
        page,
        "text",
        text=f"{label} could not be loaded. Check the connection and try again.",
        state="error",
    )


def _plural(name: str) -> str:
    if name.endswith("s"):
        return name
    if name.endswith("y") and name[-2:-1] not in "aeiou":
        return f"{name[:-1]}ies"
    return f"{name}s"


def _fact(text: str) -> tuple[str, str]:
    label, _, value = text.partition(":")
    return label.strip(), value.strip()


def _named(wanted: str, among: list[Screen]) -> Screen | None:
    """The screen an action names, exactly or by the words they share."""
    for s in among:
        if s.name.lower() == wanted.strip().lower():
            return s
    best = max(among, key=lambda s: len(_words(s.name) & _words(wanted)), default=None)
    return best if best and _words(best.name) & _words(wanted) else None


def _fill(doc, page: Screen, plan: ScreenBrief, record: Screen | None) -> None:
    """What a person reads and fills in on the screen, by what the screen is for."""
    _c(doc, page, "heading", text=plan.name)
    facts = [f for f in map(_fact, plan.facts) if all(f)]
    if plan.shows == "status" and all(_fact(plan.says)):
        facts.insert(0, _fact(plan.says))
    elif plan.says:
        _c(doc, page, "text", text=plan.says)
    if plan.shows in ("status", "figures"):
        for n, (label, value) in enumerate(facts):
            width = "full" if n == 0 and plan.shows == "status" else "half"
            _c(doc, page, "stat", text=label, items=[value], width=width)
    else:
        for label, value in facts:
            _c(doc, page, "text", text=f"{label}: {value}", width="half")
    # The same rows are often given both ways; the list is the one that opens a record.
    if plan.columns and plan.rows and not plan.entries:
        _c(doc, page, "table", text="", items=plan.columns, rows=plan.rows)
    if plan.entries:
        target = record.id if record and record is not page else None
        _c(doc, page, "list", items=plan.entries, target=target)
    for field in plan.fields:
        label, choices = _fact(field)
        options = [c.strip() for c in choices.split(",") if c.strip()][:12]
        optional = _words(label) & {"comment", "detail", "note", "optional", "photo"}
        _c(
            doc,
            page,
            "input",
            text=label or field,
            items=options if len(options) > 1 else [],
            required=not optional,
        )
    empty = plan.when_empty or f"Nothing in {plan.name.lower()} yet."
    failed = plan.when_it_fails or (
        "This was not saved. Your entries are still here; check them and try again."
        if plan.fields
        else f"{plan.name} could not be loaded. Check the connection and try again."
    )
    if plan.entries or plan.rows:
        _c(doc, page, "text", text=empty, state="empty")
    _c(doc, page, "text", text=failed, state="error")


def _upper(text: str) -> str:
    return text[:1].upper() + text[1:]


def _by_role(brief: Brief) -> SoftwareDoc:
    """An app drawn for the people who use it: each role has its own first screen, menu and
    ways through, and every form ends on a confirmation that leads on."""
    doc = SoftwareDoc(name=brief.name, platform=brief.platform)
    taken: set[str] = set()

    def screen(name: str, role: str = "") -> Screen:
        route = base = _slug(name)
        while route in taken:
            route = f"{base}-{len(taken)}"
        taken.add(route)
        s = Screen(id=_next(doc, "screen"), name=name[:60], route=route, role=role)
        doc.screens.append(s)
        return s

    roles: dict[str, list[tuple[ScreenBrief, Screen]]] = {}
    welcome = None
    if len({p.role.strip().lower() for p in brief.screens}) > 1:
        welcome = screen("Welcome")
    for plan in brief.screens:
        key = next((r for r in roles if r.lower() == plan.role.strip().lower()), None)
        key = plan.role.strip() if key is None else key
        roles.setdefault(key, []).append((plan, screen(plan.name, key)))
    if welcome:
        _c(doc, welcome, "heading", text=brief.name)
        if brief.summary:
            _c(doc, welcome, "text", text=brief.summary)
    for n, (role, made) in enumerate(roles.items()):
        home = made[0][1]
        pages = [page for _, page in made]
        if welcome:
            entry = home
            if n:  # The first role is the public; the others work with its data.
                entry = screen(f"{_upper(role or 'team')} sign in")
                _c(doc, entry, "heading", text=entry.name)
                _c(doc, entry, "input", text="Email", required=True)
                _c(doc, entry, "input", text="Password", required=True)
                _c(
                    doc,
                    entry,
                    "text",
                    text="That email and password do not match. Try again.",
                    state="error",
                )
                _c(doc, entry, "button", text="Sign in", target=home.id)
                _c(
                    doc,
                    entry,
                    "button",
                    text="Back",
                    target=welcome.id,
                    style="plain",
                )
            _c(
                doc,
                welcome,
                "card",
                text=f"Continue as {role.lower() or 'team'}",
                target=entry.id,
            )
        record = next((p for b, p in made if b.shows == "record"), None)
        in_menu = [p for b, p in made if b.shows != "record"][:5]
        doc.navigation.items += [NavItem(label=p.name, screen=p.id) for p in in_menu]
        for plan, page in made:
            _fill(doc, page, plan, record)
            others = [p for p in pages if p is not page]
            moves = [
                (a.label, _named(a.goes_to or a.label, others)) for a in plan.actions
            ]
            if plan.fields:
                label, after = moves[0] if moves else (plan.name, None)
                after = after or home
                done = screen(f"{plan.name} done"[:60], role)
                _c(doc, page, "button", text=label, target=done.id)
                first, _, rest = (plan.when_done or "Saved.").partition(". ")
                _c(doc, done, "heading", text=first.rstrip("."))
                if rest:
                    _c(doc, done, "text", text=rest)
                _c(doc, done, "button", text=f"Go to {after.name}", target=after.id)
                steps = [home, page, done, after]
                steps = [
                    s for i, s in enumerate(steps) if not i or s is not steps[i - 1]
                ]
                doc.journeys.append(
                    Journey(
                        id=_next(doc, "journey"),
                        name=_upper(f"{role}: {plan.name}".strip(": "))[:80],
                        steps=[s.id for s in steps],
                    )
                )
                moves = moves[1:]
            for i, (label, to) in enumerate((x for x in moves if x[1])):
                style = "primary" if i == 0 and not plan.fields else "secondary"
                _c(doc, page, "button", text=label, target=to.id, style=style)
            if page is record or (page is not home and page not in in_menu):
                source = next((p for b, p in made if b.entries and p is not page), home)
                _c(
                    doc,
                    page,
                    "button",
                    text=f"Back to {source.name}",
                    target=source.id,
                    style="plain",
                )
                if record is page and source is not page:
                    doc.journeys.append(
                        Journey(
                            id=_next(doc, "journey"),
                            name=_upper(
                                f"{role}: open {page.name.lower()}".strip(": ")
                            )[:80],
                            steps=list(dict.fromkeys([home.id, source.id, page.id])),
                        )
                    )
        # A screen nothing leads to is offered on the role's first screen.
        led_to = {t for p in pages for t in links(p)} | {p.id for p in in_menu}
        for page in pages:
            if page is not home and page.id not in led_to:
                _c(doc, home, "card", text=page.name, target=page.id, width="half")
        if welcome:
            _c(doc, home, "button", text="Leave", target=welcome.id, style="plain")
    doc.journeys = doc.journeys[:10]
    doc.start = doc.screens[0].id
    doc.navigation.kind = "tabs" if brief.platform == "mobile" else "top"
    planned = [p for made in roles.values() for p in made]
    wanted = brief.features or [p.name for p, _ in planned]
    for n, feature in enumerate(wanted, 1):
        # A feature no screen covers stays without one, and the checks say so.
        fits = [
            page.id
            for plan, page in planned
            if _words(feature)
            & _words(" ".join([plan.name, plan.says, *(a.label for a in plan.actions)]))
        ]
        doc.requirements.append(
            Requirement(
                id=f"req-{n}",
                title=feature[0].upper() + feature[1:],
                priority="must" if n <= 3 else "should",
                screens=fits[:3],
            )
        )
    _plan_system(doc, brief)
    return doc


def starter(brief: Brief) -> SoftwareDoc:
    """The screens the brief describes for each kind of user or, when it holds only
    features, a plain outline of them."""
    return _by_role(brief) if len(brief.screens) > 2 else _outline(brief)


def _outline(brief: Brief) -> SoftwareDoc:
    """Screens for each feature by what a person does there: fill something in, look things
    up or read figures. Every screen is linked, and lists and forms say what happens when
    they are empty or fail."""
    doc = SoftwareDoc(name=brief.name, platform=brief.platform)

    def screen(name: str, route: str = "") -> Screen:
        s = Screen(id=_next(doc, "screen"), name=name, route=route or _slug(name))
        doc.screens.append(s)
        return s

    written = (f.strip() for f in brief.features)
    names = list(dict.fromkeys(f[0].upper() + f[1:] for f in written if f))
    figures = [f for f in names if _FIGURES.search(f)]
    entries = [
        f
        for f in names
        if f not in figures and _ENTRY.search(f) and not _BROWSE.match(f)
    ]
    browse = [f for f in names if f not in figures and f not in entries]

    home, sign_in = screen("Home", "/"), screen("Sign in")
    pages = {f: screen(f) for f in names}
    done = screen("Confirmation") if entries else None
    main = brief.records[0] if brief.records else None
    detail = screen(
        f"{main.name} details" if main else DETAIL.get(brief.kind, "Details")
    )

    _c(doc, home, "heading", text=brief.name)
    _c(
        doc,
        home,
        "text",
        text=brief.summary or "Add one sentence about what this app does.",
    )
    first = pages[(entries or names)[0]] if names else detail
    _c(doc, home, "button", text=first.name, target=first.id)
    for page in pages.values():
        if page is not first:
            _c(doc, home, "card", text=page.name, target=page.id, width="half")
    samples = brief.sample_entries or ["Sample entry 1", "Sample entry 2"]
    if not browse:
        # Nothing else lists what was saved, so Home does.
        label = _plural(main.name) if main else "Latest entries"
        _c(doc, home, "list", text=label, items=samples, target=detail.id)
        _c(doc, home, "text", text=f"{label} appear here once saved.", state="empty")
    _c(doc, home, "button", text="Sign in", target=sign_in.id, style="plain")
    _c(doc, sign_in, "heading", text="Sign in")
    _c(
        doc,
        sign_in,
        "input",
        text="Email",
        placeholder="you@example.com",
        required=True,
    )
    _c(doc, sign_in, "input", text="Password", required=True)
    _c(
        doc,
        sign_in,
        "text",
        text="That email and password do not match. Try again.",
        state="error",
    )
    _c(doc, sign_in, "button", text="Continue", target=home.id)

    for name, page in pages.items():
        record = _record_for(name, brief.records)
        if name in figures:
            _draw_figures(doc, page, name, record)
        elif name in entries:
            _draw_entry(doc, page, name, record, done)
        else:
            label = _plural(record.name) if record else "Entries"
            _draw_browse(doc, page, name, label, samples, detail)
    _c(doc, detail, "heading", text=samples[0])
    if brief.kind in ("marketplace", "content"):
        _c(doc, detail, "image", text="Picture of the item")
    for name in main.fields if main else ["Details"]:
        _c(doc, detail, "text", text=f"{name.capitalize()}: —", width="half")
    if entries:
        page = pages[entries[0]]
        _c(doc, detail, "button", text=page.name, target=page.id)
    back = pages[browse[0]] if browse else home
    _c(
        doc,
        detail,
        "button",
        text=f"Back to {back.name}",
        target=back.id,
        style="secondary",
    )
    if done:
        _c(doc, done, "heading", text="Done")
        _c(doc, done, "text", text="Saved. Say here what happens next, and by when.")
        after = pages[browse[0]] if browse else home
        _c(doc, done, "button", text=after.name, target=after.id)

    doc.start = home.id
    items = [
        NavItem(label=s.name[:40], screen=s.id) for s in [home, *pages.values()][:5]
    ]
    doc.navigation = Navigation(
        kind="tabs" if brief.platform == "mobile" else "top", items=items
    )
    for name in names[:10]:  # the most journeys a design holds
        end = done if name in entries else detail if name in browse else None
        steps = [home.id, pages[name].id, *([end.id] if end else [])]
        doc.journeys.append(Journey(id=_next(doc, "journey"), name=name, steps=steps))
    for n, name in enumerate(names, 1):
        end = done if name in entries else detail if name in browse else None
        doc.requirements.append(
            Requirement(
                id=f"req-{n}",
                title=name,
                priority="must" if n <= 3 else "should",
                screens=[pages[name].id, *([end.id] if end else [])],
            )
        )
    _plan_system(doc, brief)
    return doc


def _plan_system(doc: SoftwareDoc, brief: Brief) -> None:
    """What the app stores and is made of, from its records and what its features need."""
    if brief.records:
        owned = [EntityLink(to=f"entity-{n + 2}") for n in range(len(brief.records))]
        user = ["name: text", "email: text"]
        doc.entities = [Entity(id="entity-1", name="User", fields=user, links=owned)]
    for n, record in enumerate(brief.records):
        fields = [f"{name}: {_field_type(name)}" for name in record.fields]
        doc.entities.append(
            Entity(id=f"entity-{n + 2}", name=record.name, fields=fields)
        )
    # "Patient name" on an appointment is a patient's: the patient has many appointments.
    for owner in doc.entities[1:]:
        owner.links = [
            EntityLink(to=e.id)
            for e in doc.entities[1:]
            if e.id != owner.id
            and any(
                f.casefold().startswith(f"{owner.name.casefold()} ") for f in e.fields
            )
        ][:10]
    said = " ".join([*brief.features, brief.summary])
    front = "React" if brief.platform != "mobile" else "React Native"
    doc.services = [
        Service(id="service-1", name="App", kind="app", tech=front, uses=["service-2"]),
        Service(
            id="service-2", name="API", kind="api", tech="FastAPI", uses=["service-3"]
        ),
        Service(id="service-3", name="Database", kind="database", tech="PostgreSQL"),
    ]
    for name, sign in (("Message sender", _MESSAGES), ("Payment provider", _PAYMENTS)):
        if sign.search(said):
            made = Service(id=_next_service(doc), name=name, kind="external")
            doc.services.append(made)
            doc.services[1].uses.append(made.id)
    doc.stack = [
        StackChoice(
            layer=layer,
            choice=choice,
            why="Default suggestion; change it to what your team knows.",
        )
        for layer, choice in (
            ("Frontend", front),
            ("Backend", "FastAPI"),
            ("Database", "PostgreSQL"),
        )
    ]


def _next_service(doc: SoftwareDoc) -> str:
    return f"service-{len(doc.services) + 1}"

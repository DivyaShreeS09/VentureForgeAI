"""A proposed procurement update derived from a saved layout or a saved product design.

Layout objects and product parts are grouped into purchasable items by name (an object
linked to a procurement item counts toward that item, so nothing is counted twice). The
proposal is compared with the saved procurement document and lists what would be added or
changed. Nothing is written until a person applies it, and applying adds a new version:
prices and options already in the document are never replaced."""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy.orm import Session

from app.analysis import design_product, execution, procurement
from app.analysis.design_scene import Scene
from app.models.startup import Startup
from app.models.user import User
from app.schemas.venture_plans import ProcurementDocument
from app.services import design, documents, planning
from app.services.auth_service import audit

Source = Literal["space", "product"]


@dataclass
class Line:
    """One thing to buy: how many, and each distinct price the design gives it."""

    name: str
    size: str
    quantity: int = 0
    prices: set[tuple[float, str]] = field(default_factory=set)

    def price(self) -> tuple[float, str] | None:
        """The one unit price all priced entries agree on, or None (none or conflicting)."""
        return next(iter(self.prices)) if len(self.prices) == 1 else None


_FROM_DESIGN = ", from the design"
_WORKS = "needed to work"


def _sorted(lines: dict[str, Line]) -> list[Line]:
    return sorted(lines.values(), key=lambda line: line.name.casefold())


def scene_lines(scene: Scene) -> list[Line]:
    found: dict[str, Line] = {}
    for o in scene.objects:
        name = (o.procurement_item or o.label or o.asset).strip()
        size = f"{o.w:g} x {o.d:g} x {o.h:g} m"
        line = found.setdefault(name.casefold(), Line(name, size))
        line.quantity += 1
        if o.cost:
            line.prices.add((o.cost.amount, o.cost.source))
    return _sorted(found)


def product_lines(
    product: design_product.Product,
    purpose: str = "",
    bought: Mapping[str, float] | None = None,
) -> list[Line]:
    """What the product needs bought. `bought` is what the purchase list has: name, quantity."""
    bought = bought or {}
    found: dict[str, Line] = {}
    for part in product.parts:
        name = part.name.strip()
        w, d, h = design_product.sizes(product, part)
        size = f"{w:.0f} x {d:.0f} x {h:.0f} mm, {part.material}"
        line = found.setdefault(name.casefold(), Line(name, size))
        line.quantity += part.quantity
        if part.unit_cost is not None:
            source = "quote" if part.cost_source == "quote" else "estimate"
            line.prices.add((part.unit_cost, source))
    # What makes it work is bought too, though no shape stands for it.
    for need in design_product.needs(product, bought, purpose):
        if need["state"] == "missing":
            name = need["name"]
            found[name.casefold()] = Line(name, f"Choose the size, {_WORKS}", 1)
        elif need["state"] == "on_list":
            # Still needed: without its line it would look left over and be removed.
            for name, count in bought.items():
                if design_product.covers(name, need["name"]):
                    line = Line(name.strip(), f"Choose the size, {_WORKS}", count)
                    found.setdefault(name.strip().casefold(), line)
    return _sorted(found)


def _left_over(item: procurement.Item, lines: list[Line], source: Source) -> bool:
    """An item an earlier version of this same design added, which the design no longer has."""
    spec = item.specification
    of_product = " mm" in f" {spec}" or _WORKS in spec
    if not spec.endswith(_FROM_DESIGN) or of_product != (source == "product"):
        return False
    return item.name.strip().casefold() not in {x.name.casefold() for x in lines}


def proposal(
    lines: list[Line], saved: ProcurementDocument | None, source: Source = "space"
) -> dict:
    """What the design would change in the procurement document (as a document and a list)."""
    document = (saved or ProcurementDocument()).model_copy(deep=True)
    index = {item.name.strip().casefold(): item for item in document.items}
    changes = []
    for g in lines:
        count = g.quantity
        price = g.price()
        spec = f"{g.size}{_FROM_DESIGN}"
        existing = index.get(g.name.casefold())
        row = {
            "item": g.name,
            "scene_quantity": count,
            "unit_price": price[0] if price else None,
            "price_source": price[1] if price else None,
            "missing_price": price is None,
            "conflicting_prices": len(g.prices) > 1,
        }
        if existing is None:
            option = (
                [procurement.Option(kind="new", unit_price=price[0], source=price[1])]
                if price
                else []
            )
            document.items.append(
                procurement.Item(
                    name=g.name,
                    quantity=count,
                    specification=spec,
                    options=option,
                )
            )
            changes.append({**row, "action": "add", "saved_quantity": None})
        elif existing.quantity != count or (
            existing.specification.endswith(_FROM_DESIGN)
            and existing.specification != spec
        ):
            changes.append(
                {**row, "action": "update", "saved_quantity": existing.quantity}
            )
            existing.quantity = count
            if existing.specification.endswith(_FROM_DESIGN):
                existing.specification = spec  # a person's own words are left alone
        else:
            changes.append(
                {**row, "action": "unchanged", "saved_quantity": existing.quantity}
            )
    changes += [
        {
            "item": item.name,
            "action": "remove",
            "scene_quantity": 0,
            "saved_quantity": item.quantity,
            "unit_price": None,
            "price_source": None,
            "missing_price": False,
            "conflicting_prices": False,
        }
        for item in document.items
        if _left_over(item, lines, source)
    ]
    return {"changes": changes, "document": document}


def _version(db: Session, startup_id: uuid.UUID) -> int:
    saved = documents.current(db, startup_id, "procurement")
    return saved.version if saved else 0


def _lines(db: Session, startup_id: uuid.UUID, source: Source) -> list[Line]:
    if source == "space":
        found = design.current_scene(db, startup_id)
        if found is not None:
            return scene_lines(found[0])
    else:
        saved = documents.current(db, startup_id, "design_product")
        if saved is not None:
            listed = planning.load_procurement(db, startup_id)
            return product_lines(
                design_product.Product.model_validate(saved.data),
                db.get(Startup, startup_id).description,
                {i.name: i.quantity for i in listed.items} if listed else {},
            )
    raise ValueError("There is no saved design yet.")


def view(db: Session, startup_id: uuid.UUID, source: Source = "space") -> dict:
    lines = _lines(db, startup_id, source)
    made = proposal(lines, planning.load_procurement(db, startup_id), source)
    return {
        "procurement_version": _version(db, startup_id),
        "changes": made["changes"],
        "note": (
            "Quantities come from the saved design. A price appears only where you "
            "entered one in the design; existing items keep their prices and options. "
            "Nothing changes until you apply it."
        ),
    }


class StaleProcurement(Exception):
    pass


def add_purchase_tasks(
    db: Session,
    startup_id: uuid.UUID,
    user: User,
    names: list[str] | None = None,
) -> list[str]:
    """Add a "Buy {item}" task for each saved procurement item the launch plan lacks.

    Tasks already in the plan are never changed or repeated; returns the items added."""
    saved = planning.load_procurement(db, startup_id)
    current = documents.current(db, startup_id, "execution")
    plan = (
        execution.Execution.model_validate(current.data)
        if current
        else execution.Execution()
    )
    wanted = {n.casefold() for n in names} if names else None
    have = {t.title for t in plan.tasks}
    added = []
    for item in saved.items if saved else []:
        name = item.name.strip()
        title = f"Buy {name}"[:120]
        if not name or title in have or (wanted and name.casefold() not in wanted):
            continue
        plan.tasks.append(
            execution.Task(
                id=execution.new_id(plan, "tasks"),
                title=title,
                detail=f"Quantity {item.quantity:g}"
                + ("" if item.essential else " (optional)")
                + ". From the procurement plan.",
                priority="high" if item.essential else "medium",
            )
        )
        have.add(title)
        added.append(name)
    if added:
        documents.save(
            db,
            startup_id,
            "execution",
            plan.model_dump(mode="json"),
            "Purchase tasks from procurement",
            user.id,
            base=current.version if current else 0,
        )
        audit(db, "procurement.purchase_tasks", user.id, "startup", startup_id)
    return added


def apply(
    db: Session,
    startup_id: uuid.UUID,
    user: User,
    procurement_version: int,
    names: list[str] | None,
    source: Source = "space",
    purchase_tasks: bool = False,
) -> dict:
    """Save the chosen changes as a new procurement version (all of them if none chosen)."""
    if procurement_version != _version(db, startup_id):
        raise StaleProcurement(
            "The procurement plan changed after this proposal; review it again."
        )
    saved = planning.load_procurement(db, startup_id)
    made = proposal(_lines(db, startup_id, source), saved, source)
    wanted = {n.casefold() for n in names} if names else None
    chosen = [
        c
        for c in made["changes"]
        if c["action"] != "unchanged"
        and (wanted is None or c["item"].casefold() in wanted)
    ]
    if not chosen:
        raise ValueError("There is nothing to apply.")
    applied = {c["item"].casefold() for c in chosen}
    base = (saved or ProcurementDocument()).model_copy(deep=True)
    gone = {c["item"].casefold() for c in chosen if c["action"] == "remove"}
    base.items = [i for i in base.items if i.name.casefold() not in gone]
    applied -= gone
    index = {i.name.strip().casefold(): i for i in base.items}
    for item in made["document"].items:
        key = item.name.strip().casefold()
        if key in applied:
            if key in index:
                index[key].quantity = item.quantity
                index[key].specification = item.specification
            else:
                base.items.append(item)
    documents.save(
        db,
        startup_id,
        "procurement",
        base.model_dump(mode="json"),
        procurement.summarize(planning.procurement_result(base)),
        user.id,
        base=procurement_version,
    )
    audit(db, "procurement.from_design", user.id, "startup", startup_id)
    added = (
        add_purchase_tasks(db, startup_id, user, list(applied))
        if purchase_tasks
        else []
    )
    return {**view(db, startup_id, source), "tasks_added": added}

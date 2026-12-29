"""The non-spatial design modes (software screens, physical products) share one workflow: a
versioned document, suggestions held as proposals, and approval only if nothing changed since.
Each mode supplies its model, checks and typed operations; this module supplies the rest."""

import json
import uuid
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.analysis import design_product as product
from app.analysis import design_software as software
from app.analysis import execution
from app.assistant.llm import ChatModel, ModelUnavailable
from app.models.startup import Startup
from app.models.user import User
from app.services import documents, planning
from app.services.design import StaleProposal, known_facts_text


@dataclass(frozen=True)
class Mode:
    name: str
    doc_model: type[BaseModel]
    brief_model: type[BaseModel]
    check: Callable
    apply: Callable
    starter: Callable
    describe: Callable
    brief_prompt: str
    edit_prompt: str
    operation_list: type[BaseModel]
    extra: Callable = field(default=lambda doc, db, startup_id: {})
    # Checks a model-written brief against the person's own words.
    ground: Callable = field(default=lambda brief, text: brief)
    # What a brief left out that is worth asking for once more.
    missing: Callable = field(default=lambda brief: [])
    # The stored document kind, when it is not design_<name>.
    kind: str = ""

    @property
    def doc_kind(self) -> str:
        return self.kind or f"design_{self.name}"

    @property
    def proposal_kind(self) -> str:
        return f"{self.doc_kind}_proposal"


def _software_extra(doc: software.SoftwareDoc, db: Session, startup_id) -> dict:
    return {"needs": software.needs(doc, db.get(Startup, startup_id).description)}


SOFTWARE = Mode(
    name="software",
    doc_model=software.SoftwareDoc,
    brief_model=software.Brief,
    check=software.check,
    apply=software.apply_operations,
    starter=software.starter,
    describe=software.describe,
    extra=_software_extra,
    ground=software.keep_stated_platform,
    missing=software.bare_screens,
    operation_list=software.OperationList,
    brief_prompt=(
        "Fill in a software product brief from what the person wrote. Use only what they "
        "stated or the confirmed facts. kind is the closest of: marketplace, booking, "
        "dashboard, content, generic. features are things people do in the app, each a short "
        "action (at most 6). summary is one sentence on what the app does for a person. "
        "sample_entries are up to three realistic example rows for its lists, in the app's "
        "own subject (a tutoring app: 'Algebra revision, 45 min'); never invent people, "
        "prices or statistics. records are the things the app keeps (at most 4, the main one "
        "first), each a singular name with 2 to 6 short field names a person would fill in "
        "('Appointment': patient name, phone, date, time).\n"
        "screens are 6 to 10 screens that together let people do every feature, designed for "
        "this app and nobody else's. role is who uses the screen, in one or two words, "
        "singular; when two kinds of people use the app (a customer and the staff who serve "
        "them) give each their own screens, the public first. Each role's first screen is "
        "what that person needs most when they open the app, never a list of links. shows: "
        "status for where one thing stands now, list to pick from, form to fill in, record "
        "for one item in full, figures for totals. facts are 'Label: value' with a "
        "believable example value, most important first (a clinic patient: 'Your place: 4th "
        "in line', 'Expected wait: about 25 min', 'Now seeing: token 17'). entries are 3 to 5 "
        "example rows 'title, detail, detail', with days such as 'Tue' and no years. columns and rows make a table, cells split by "
        "|. fields are what a person types or picks, a pick as 'Doctor: Dr Rao, Dr Iyer'; "
        "never ask for something the app already knows or decides, such as a status. actions "
        "are 1 to 3 buttons with goes_to naming another screen of the same role; a form's "
        "first action sends it. when_empty, when_it_fails and when_done are the exact words "
        "shown: what happened and what to do now. Give a form a when_done with the details "
        "it confirms. Never leave a status, record or figures screen without facts, a list "
        "without entries or rows, or a form without fields.\n"
        "Example of three screens for a bicycle repair shop. {name: My repair, role: "
        "customer, shows: status, facts: ['Status: waiting for a brake cable', 'Ready by: "
        "Thu, 5 pm', 'Cost so far: Rs 450'], entries: ['Mon, bike received', 'Tue, brakes "
        "checked'], actions: [Ask a question]}. {name: Book a repair, role: customer, shows: "
        "form, fields: ['What is wrong: Brakes, Puncture, Gears, Not sure', 'Drop-off day', "
        "'Phone'], when_done: 'Repair booked. Bring the bike on Tuesday before 6 pm; your "
        "job number is 214.', when_it_fails: 'That day just filled up. Pick another day.'}. "
        "{name: Job card, role: mechanic, shows: record, facts: ['Job: 214', 'Bike: red "
        "roadster', 'Problem: brakes', 'Promised: Thu, 5 pm'], entries: ['Tue, new cable "
        "ordered'], actions: [Mark as ready]}.\n"
        "All example values are invented placeholders; use short names like "
        "'Meena R.'."
    ),
    edit_prompt=(
        "Turn the request into editing operations on the app design. Use only screen and "
        "component ids that appear below. To make a button open a screen, add it with a "
        "target or use link_component. state 'empty' or 'error' is only for words shown when "
        "there is nothing yet or something failed. Return no operation for something you cannot do.\n\n"
    ),
)


def _prices(db: Session, startup_id: uuid.UUID) -> dict[str, dict]:
    """The price each on the purchase list, by lower-case name, where one is bought."""
    saved = planning.load_procurement(db, startup_id)
    found = {}
    for item in planning.procurement_result(saved)["items"] if saved else []:
        chosen = item["chosen"]
        if chosen and chosen["kind"] != "rent" and chosen["goods"]:
            found[item["name"].strip().casefold()] = {
                "name": item["name"],
                "quantity": item["quantity"],
                "price": chosen["goods"] / item["quantity"],
                "source": "quote" if chosen["source"] == "quote" else "estimate",
            }
    return found


def product_extra(doc: product.Product, db: Session, startup_id: uuid.UUID) -> dict:
    saved = planning.load_procurement(db, startup_id)
    needs = product.needs(
        doc,
        [i.name for i in saved.items] if saved else [],
        db.get(Startup, startup_id).description,
    )
    prices = _prices(db, startup_id)
    shown = product.priced(doc, prices)
    listed = {n["name"].casefold() for n in needs if n["state"] == "on_list"}
    return {
        "bill": product.bill(shown, [prices[n] for n in prices if n in listed]),
        "needs": needs,
        "issues": [i.model_dump() for i in product.check(shown)],
    }


PRODUCT = Mode(
    name="product",
    doc_model=product.Product,
    brief_model=product.Brief,
    check=product.check,
    apply=product.apply_operations,
    starter=product.draft,
    ground=product.keep_stated,
    describe=product.describe,
    operation_list=product.OperationList,
    extra=product_extra,
    brief_prompt=(
        "Design the requested physical product as a concept assembly of simple shapes: box, "
        "cylinder, sphere, cone, tray (an open-topped round pot, planter, bowl or bin), ring "
        "(a round frame or hoop) and plant (greenery growing in a pot). name is a short product name. stated_width, stated_depth and "
        "stated_height are the overall sizes in millimetres the person gave, else null. List "
        "2 to 8 kinds of part that make the product recognisable from outside, including "
        "every part the person named, under the name they used; leave out "
        "screws, threads, gaskets and labels. The main body or base comes first with "
        "attached_to null. Every other part names an earlier part in attached_to and the side "
        "of it that it touches: top, bottom, left, right, front, back, or inside for shelves. "
        "placement is where on that side: center, corners (four copies), left_and_right (two "
        "copies), left, right, front or back edge of a top or bottom, upper or lower on an "
        "upright side, row or stack with count. width runs left to right, depth front to "
        "back, height upward. For a cylinder or cone, width and depth are its diameter and "
        "height is its length along axis: upright, left_right for wheels and axles of "
        "something that rolls forward, front_back for a lens or a pipe pointing at the "
        "viewer. bottom_diameter is null unless the cylinder tapers. A shade, cup or bowl is a "
        "tapered cylinder or a tray; use cone only for something that ends in a point. A flat panel on the "
        "front has a small depth. color is a hex colour that suits the part, so that "
        "neighbouring parts can be told apart and the whole looks like one product. Tilt, in degrees, only parts that lean. Parts on a "
        "repeated part repeat with it. needs lists 3 to 8 things this product must have to do "
        "its job that the outside shape does not show: kind component for what is bought or "
        "made (a battery, a hinge spring, a filter), kind check for what must be tested or "
        "calculated (load, heat, leaks). why is one short plain reason for this product.\n"
        "Examples. Chair: seat box 420x420x40; leg 40x40x430 on seat bottom, corners; "
        "backrest box 420x30x450 on seat top, back. Desk lamp: base cylinder 160x160x20; stem "
        "cylinder 15x15x300 on base top; arm cylinder 12x12x200 on stem top, tilt_sideways "
        "60; shade cylinder 60x60x110 with bottom_diameter 150 on arm top. Cabinet: body box "
        "800x400x1800; door box 390x18x1750 on body front, left_and_right; handle 12x20x150 "
        "on door front, center; shelf box 760x360x18 inside body, stack, count 3. Garden "
        "tower: base tray 360x360x180; post cylinder 60x60x900 on base top; planter tray "
        "340x340x110 on post, inside, stack, count 3; plant 200x200x140 on planter top; lamp "
        "ring 320x320x25, material light, on post top. Bottle: "
        "body cylinder 75x75x200; neck cylinder 28x28x25 on body top; cap cylinder 32x32x20 "
        "on neck top. Toy car: body box 80x180x40; axle cylinder 6x6x90 left_right on body "
        "bottom, front; wheel cylinder 30x30x12 left_right on axle left and on axle right.\n"
        "Choose sensible sizes, style and materials yourself; do not ask about them. Never "
        "draw a different or simpler product in place of the one asked for. "
        "names_a_physical_object is true whenever the request names something that can be "
        "held, worn, sat on or placed somewhere, however unusual. It is false for software, "
        "for services, and for requests like 'something nice' or 'a cool gadget' that do not "
        "say what the thing is; then leave parts empty and ask in question what it is."
    ),
    edit_prompt=(
        "Turn the request into editing operations on the product. Sizes are millimetres and "
        "may be an expression over the parameters. Use only part ids that appear below. A "
        "part with a side is mated to that face of its parent, slide moves it across the "
        "face from -1 to 1, rotate is degrees about x, y, z. Give a new part a parent and a "
        "side. "
        "set_cost only with an amount the person gave, and say whether it is a quote or an "
        "estimate. Return no operation for something you cannot do.\n\n"
    ),
)


def _execution_extra(doc, db, startup_id) -> dict:
    from app.services import planning

    finance = documents.current(db, startup_id, "finance")
    months: list[dict] = []
    if finance is not None:
        document = planning.FinanceDocument.model_validate(finance.data)
        result = planning.finance_result(
            document, planning.load_procurement(db, startup_id)
        )
        # An incomplete finance plan has no cash flow yet; the launch plan still opens.
        months = (result.get("cash_flow") or {}).get("expected", {}).get("months", [])
    return {"summary": execution.summary(doc, months)}


EXECUTION = Mode(
    name="execution",
    kind="execution",
    doc_model=execution.Execution,
    brief_model=execution.Brief,
    check=execution.check,
    apply=execution.apply_operations,
    starter=execution.starter,
    describe=execution.describe,
    operation_list=execution.OperationList,
    extra=_execution_extra,
    brief_prompt=(
        "Plan from what the person wrote and the confirmed venture facts. goals are the "
        "outcomes they said they want, in their words. For each goal give 2 to 5 concrete "
        "steps that carry it out for this venture, in the order they are done; the person "
        "reviews them before anything is saved. after lists the numbers, starting at 1, of "
        "earlier goals that must be finished before this goal can start. risks are only "
        "those the person named. Never invent dates, amounts, names or completed work."
    ),
    edit_prompt=(
        "Turn the request into editing operations on the execution record. Example: "
        '{"operations":[{"op":"add_item","collection":"tasks","item":{"title":"Sign the '
        'lease","due":"2027-01-31","priority":"high"}}]}. The item holds the fields of that '
        "collection (tasks: title, detail, status todo|doing|blocked|done, priority "
        "low|medium|high, due YYYY-MM-DD, assignee, milestone id, depends_on ids, evidence). "
        "update_item and remove_item use an id that appears below. Never invent dates, "
        "amounts or completion evidence the person did not give. Return no operation for "
        "something you cannot do.\n\n"
    ),
)
MODES = {m.name: m for m in (SOFTWARE, PRODUCT)}


def _info(row) -> dict:
    return {
        "version": row.version,
        "created_at": row.created_at,
        "summary": row.summary,
    }


def current(mode: Mode, db: Session, startup_id: uuid.UUID):
    row = documents.current(db, startup_id, mode.doc_kind)
    return (mode.doc_model.model_validate(row.data), row.version) if row else None


def pending(mode: Mode, db: Session, startup_id: uuid.UUID) -> dict | None:
    row = documents.current(db, startup_id, mode.proposal_kind)
    if row is None or row.data.get("status") != "pending":
        return None
    return {**row.data, "version": row.version}


def view(mode: Mode, db: Session, startup_id: uuid.UUID) -> dict:
    saved = documents.current(db, startup_id, mode.doc_kind)
    doc = mode.doc_model.model_validate(saved.data) if saved else None
    return {
        "saved": _info(saved) if saved else None,
        "document": doc.model_dump(mode="json") if doc else None,
        "issues": [i.model_dump() for i in mode.check(doc)] if doc else [],
        "versions": [
            _info(r) for r in documents.history(db, startup_id, mode.doc_kind)
        ],
        "proposal": pending(mode, db, startup_id),
        **(mode.extra(doc, db, startup_id) if doc else {}),
    }


def save(
    mode: Mode, db, startup_id, user: User, doc, summary: str, base: int | None = None
) -> dict:
    documents.save(
        db, startup_id, mode.doc_kind, doc.model_dump(mode="json"), summary, user.id,
        base=base,
    )  # fmt: skip
    return view(mode, db, startup_id)


def restore(mode: Mode, db, startup_id, user: User, version: int) -> dict | None:
    old = next(
        (
            r
            for r in documents.history(db, startup_id, mode.doc_kind)
            if r.version == version
        ),
        None,
    )
    if old is None:
        return None
    doc = mode.doc_model.model_validate(old.data)
    return save(mode, db, startup_id, user, doc, f"Restored version {version}")


def _store(
    mode: Mode, db, startup_id, user, doc, *, kind, instruction, applied, refused
) -> dict:
    saved = current(mode, db, startup_id)
    data = {
        "status": "pending",
        "kind": kind,
        "instruction": instruction,
        "base_version": saved[1] if saved else 0,
        "document": doc.model_dump(mode="json"),
        "applied": applied,
        "refused": refused,
        "issues": [i.model_dump() for i in mode.check(doc)],
    }
    documents.save(db, startup_id, mode.proposal_kind, data, instruction[:100], user.id)
    return pending(mode, db, startup_id) or {}


def propose_operations(
    mode: Mode, db, startup_id, user, operations: list, instruction: str
) -> dict:
    saved = current(mode, db, startup_id)
    if saved is None and mode.name != "execution":
        raise ValueError(
            f"There is no saved {mode.name} design to change yet. Ask me to draft one, or approve the draft waiting in the design studio."
        )
    # A launch plan is lists of tasks and the like, so the first ones go into an empty one.
    outcome = mode.apply(saved[0] if saved else mode.doc_model(), operations)
    if not outcome.applied:
        reasons = (
            "; ".join(r["reason"] for r in outcome.refused) or "nothing was understood"
        )
        raise ValueError(f"Nothing could be changed: {reasons}")
    return _store(
        mode, db, startup_id, user, outcome.document, kind="edit",
        instruction=instruction, applied=outcome.applied, refused=outcome.refused,
    )  # fmt: skip


def propose_start(mode: Mode, db, startup_id, user, brief, instruction: str) -> dict:
    if mode.name == "software" and brief.name == software.Brief().name:
        # The model gave no name: an app is called what its venture is called.
        startup = db.get(Startup, startup_id)
        brief = brief.model_copy(update={"name": startup.name[:80]})
    doc = mode.starter(brief)
    if mode.name == "execution":
        applied = ["Drafted a first execution record"]
        saved = current(mode, db, startup_id)
        kept = saved[0] if saved else execution.Execution()
        if not kept.tasks and not kept.milestones:
            # A test result or a remark may be saved before there is any plan: keep it.
            drafted = ("tasks", "milestones", "risks", "legal")
            doc = kept.model_copy(
                update={n: getattr(doc, n) for n in drafted if not getattr(kept, n)}
            )
    else:
        label, items = (
            ("Screens", doc.screens)
            if mode.name == "software"
            else ("Parts", doc.parts)
        )
        applied = [
            f"Drafted {doc.name}",
            f"{label}: "
            + ", ".join(
                f"{name} ×{n}" if n > 1 else name
                for name, n in Counter(i.name for i in items).items()
            ),
        ]
    return _store(
        mode, db, startup_id, user, doc, kind="starter", instruction=instruction,
        applied=applied, refused=[],
    )  # fmt: skip


def approve(mode: Mode, db, startup_id, user: User, base_version: int) -> dict:
    proposal = pending(mode, db, startup_id)
    if proposal is None:
        raise ValueError("There is no pending design change.")
    saved = current(mode, db, startup_id)
    if proposal["base_version"] != (saved[1] if saved else 0) or (
        base_version != proposal["base_version"]
    ):
        raise StaleProposal(
            "The saved design changed after this suggestion was made; ask again."
        )
    documents.save(
        db, startup_id, mode.doc_kind, proposal["document"],
        f"Approved: {proposal['instruction'][:80]}", user.id, base=base_version,
    )  # fmt: skip
    _close(mode, db, startup_id, user, proposal, "approved")
    return view(mode, db, startup_id)


def reject(mode: Mode, db, startup_id, user: User) -> dict:
    proposal = pending(mode, db, startup_id)
    if proposal is not None:
        _close(mode, db, startup_id, user, proposal, "rejected")
    return view(mode, db, startup_id)


def _close(mode: Mode, db, startup_id, user, proposal: dict, status: str) -> None:
    data = {k: v for k, v in proposal.items() if k != "version"}
    documents.save(
        db, startup_id, mode.proposal_kind, {**data, "status": status},
        f"{status}: {data['instruction'][:80]}", user.id,
    )  # fmt: skip


# ---- asking the model: it fills in a brief or lists operations; code does the rest -------


async def brief_from_text(mode: Mode, model: ChatModel, text: str, known: str):
    messages = [
        {"role": "system", "content": mode.brief_prompt},
        {
            "role": "user",
            "content": f"Confirmed facts:\n{known}\n\nRequest: {text}",
        },
    ]
    brief, raw = await _brief(mode, model, messages)
    left_out = mode.missing(brief) if brief else []
    if left_out:
        messages += [
            {"role": "assistant", "content": raw},
            {
                "role": "user",
                "content": "Return the whole answer again with these filled in: "
                + "; ".join(left_out),
            },
        ]
        try:
            fuller, _ = await _brief(mode, model, messages)
        except ModelUnavailable:
            fuller = None
        if fuller and len(mode.missing(fuller)) < len(left_out):
            brief = fuller
    return mode.ground(brief, text) if brief else None


async def _brief(mode: Mode, model: ChatModel, messages: list[dict]):
    raw = await model.complete_json(messages, mode.brief_model.model_json_schema())
    try:
        return mode.brief_model.model_validate(json.loads(raw)), raw
    except (ValueError, ValidationError):
        return None, raw


async def operations_from_text(
    mode: Mode, model: ChatModel, doc, instruction: str
) -> list | None:
    raw = await model.complete_json(
        [
            {"role": "system", "content": mode.edit_prompt + mode.describe(doc)},
            {"role": "user", "content": instruction},
        ],
        mode.operation_list.model_json_schema(),
    )
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    ops = data.get("operations") if isinstance(data, dict) else None
    return ops if isinstance(ops, list) else None


known_facts = known_facts_text

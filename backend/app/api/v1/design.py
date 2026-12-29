"""The design studio: a venture's 3D scene, versions, suggestions awaiting approval, and the
bill of materials. Reading needs view access; anything that changes a design needs edit access."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.analysis import design_layouts, design_product, design_scene, design_software
from app.analysis.design_scene import Scene
from app.api.deps import Access, base_version, current_user, require_startup
from app.api.v1.modes import (
    ApproveRequest,
    InstructionRequest,
    ModeSave,
    OperationsRequest,
    _unavailable,
    add_mode_routes,
)
from app.assistant.llm import (
    AssistantBusy,
    ChatModel,
    ModelUnavailable,
    get_chat_model,
    inference_slot,
)
from app.database.session import get_db
from app.models.user import User
from app.services import (
    design,
    design_modes,
    design_procurement,
    documents,
    rate_limit,
)

router = APIRouter(prefix="/startups/{startup_id}/design", tags=["design"])


class SaveRequest(BaseModel):
    scene: Scene
    summary: str = Field(default="Saved", max_length=200)


class CheckRequest(BaseModel):
    scene: Scene


class GenerateRequest(BaseModel):
    text: str | None = Field(default=None, max_length=1000)
    brief: design.Brief | None = None


@router.get("")
def get_design(
    startup_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    require_startup(db, startup_id, user, Access.VIEWER)
    return design.view(db, startup_id)


@router.get("/catalogue")
def catalogue(
    startup_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    require_startup(db, startup_id, user, Access.VIEWER)
    return {
        "venues": list(design_layouts.KNOWN_VENUES),
        "assets": [
            {
                "id": a.id,
                "label": a.label,
                "kind": a.kind,
                "w": a.w,
                "d": a.d,
                "h": a.h,
                "elevation": a.elevation,
                "color": a.color,
                "material": a.material,
            }
            for a in design_layouts.CATALOGUE.values()
        ],
        "note": (
            "Sizes are ordinary real-world defaults you can change. The shapes are drawn "
            "from simple geometry, not scanned or modelled products, and no prices are included."
        ),
    }


@router.put("")
def save(
    startup_id: uuid.UUID,
    body: SaveRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
    base: int | None = Depends(base_version),
) -> dict:
    require_startup(db, startup_id, user, Access.EDITOR)
    return design.save_scene(db, startup_id, user, body.scene, body.summary, base)


@router.post("/restore/{version}")
def restore(
    startup_id: uuid.UUID,
    version: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    require_startup(db, startup_id, user, Access.EDITOR)
    result = design.restore(db, startup_id, user, version)
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such version")
    return result


@router.post("/check")
def check(
    startup_id: uuid.UUID,
    body: CheckRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    require_startup(db, startup_id, user, Access.VIEWER)
    return {"issues": [i.model_dump() for i in design_scene.check(body.scene)]}


@router.post("/generate")
async def generate(
    startup_id: uuid.UUID,
    body: GenerateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
    model: ChatModel = Depends(get_chat_model),
) -> dict:
    require_startup(db, startup_id, user, Access.EDITOR)
    rate_limit.enforce(db, "design", f"user:{user.id}")
    brief, text = body.brief, body.text or "Generate a layout"
    if brief is None:
        if not body.text:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY, "Give a description or a brief."
            )
        try:
            async with inference_slot():
                brief = await design.brief_from_text(
                    model, body.text, design.known_facts_text(db, startup_id)
                )
        except (ModelUnavailable, AssistantBusy) as exc:
            raise _unavailable(exc) from exc
        if brief is None:
            raise HTTPException(
                status.HTTP_502_BAD_GATEWAY,
                "The model's answer could not be used. Try again.",
            )
    try:
        return await run_in_threadpool(
            design.propose_layout, db, startup_id, user, brief, text
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc


@router.post("/arrange")
def arrange(
    startup_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    require_startup(db, startup_id, user, Access.EDITOR)
    rate_limit.enforce(db, "design", f"user:{user.id}")
    try:
        return design.propose_arrangement(db, startup_id, user)
    except ValueError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc


@router.post("/edit")
async def edit(
    startup_id: uuid.UUID,
    body: InstructionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
    model: ChatModel = Depends(get_chat_model),
) -> dict:
    require_startup(db, startup_id, user, Access.EDITOR)
    rate_limit.enforce(db, "design", f"user:{user.id}")
    current = design.current_scene(db, startup_id)
    if current is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "There is no saved design to change yet. Generate a layout first.",
        )
    try:
        async with inference_slot():
            operations = await design.operations_from_text(
                model, current[0], body.instruction
            )
    except (ModelUnavailable, AssistantBusy) as exc:
        raise _unavailable(exc) from exc
    if operations is None:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "The model's answer could not be used. Try again.",
        )
    try:
        return await run_in_threadpool(
            design.propose_operations,
            db,
            startup_id,
            user,
            operations,
            body.instruction,
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc


@router.post("/operations")
def operations(
    startup_id: uuid.UUID,
    body: OperationsRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    require_startup(db, startup_id, user, Access.EDITOR)
    try:
        return design.propose_operations(
            db, startup_id, user, body.operations, body.instruction
        )
    except (ValueError, ValidationError) as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc


@router.post("/proposal/approve")
def approve(
    startup_id: uuid.UUID,
    body: ApproveRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    require_startup(db, startup_id, user, Access.EDITOR)
    try:
        return design.approve(db, startup_id, user, body.base_version)
    except design.StaleProposal as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc


class ProcurementApply(BaseModel):
    procurement_version: int = Field(ge=0)
    items: list[str] | None = Field(default=None, max_length=200)
    source: design_procurement.Source = "space"
    purchase_tasks: bool = False


@router.get("/procurement")
def procurement_proposal(
    startup_id: uuid.UUID,
    source: design_procurement.Source = "space",
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    """What the saved design would add to or change in the procurement plan. Changes nothing."""
    require_startup(db, startup_id, user, Access.VIEWER)
    try:
        return design_procurement.view(db, startup_id, source)
    except ValueError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc


@router.post("/procurement/apply")
def procurement_apply(
    startup_id: uuid.UUID,
    body: ProcurementApply,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    """Apply the chosen changes as a new procurement version; refused if it changed since."""
    require_startup(db, startup_id, user, Access.EDITOR)
    try:
        return design_procurement.apply(
            db,
            startup_id,
            user,
            body.procurement_version,
            body.items,
            body.source,
            body.purchase_tasks,
        )
    except design_procurement.StaleProcurement as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc


@router.post("/proposal/reject")
def reject(
    startup_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    require_startup(db, startup_id, user, Access.EDITOR)
    return design.reject(db, startup_id, user)


class BuildPlanRequest(BaseModel):
    hourly_rate: float | None = Field(default=None, gt=0, le=100000)


@router.get("/software/plan")
def software_plan(
    startup_id: uuid.UUID,
    hourly_rate: float | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    """Milestones, effort and cost read from the saved software design. Changes nothing."""
    require_startup(db, startup_id, user, Access.VIEWER)
    saved = design_modes.current(design_modes.SOFTWARE, db, startup_id)
    if saved is None or not saved[0].screens:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "There is no saved software design."
        )
    return design_software.build_plan(saved[0], hourly_rate)


@router.post("/software/plan/to-execution")
def software_plan_to_execution(
    startup_id: uuid.UUID,
    body: BuildPlanRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    """Propose the build plan's milestones and tasks for the execution record; the person
    approves it on the Execution page like any other suggestion."""
    require_startup(db, startup_id, user, Access.EDITOR)
    saved = design_modes.current(design_modes.SOFTWARE, db, startup_id)
    if saved is None or not saved[0].screens:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "There is no saved software design."
        )
    plan = design_software.build_plan(saved[0], body.hourly_rate)
    try:
        return design_modes.propose_operations(
            design_modes.EXECUTION, db, startup_id, user,
            design_software.plan_operations(plan), "Build plan from the software design",
        )  # fmt: skip
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc


for _mode in (design_modes.SOFTWARE, design_modes.PRODUCT):
    add_mode_routes(router, _mode)


# ---- product variants: other versions of the same product, each saved and edited on its own ----

VARIANT_KIND = "design_product_variant"


class VariantCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    copy_of: str | None = None  # a variant key; None copies the main saved design


def _variant_key(name: str) -> str:
    key = "".join(c if c.isalnum() else "-" for c in name.strip().lower()).strip("-")
    key = "-".join(part for part in key.split("-") if part)
    if not key or key == "main":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Choose another name")
    return key[:60]


def _figures(doc: design_product.Product, db: Session, startup_id: uuid.UUID) -> dict:
    """What a person compares between variants: size, parts, materials, cost, open problems.
    The cost is the studio's own bill, so the two never show different totals."""
    bill = design_modes.product_extra(doc, db, startup_id)["bill"]
    return {
        "parts": sum(p.quantity for p in doc.parts),
        "materials": sorted({p.material for p in doc.parts}),
        "overall": [round(v) for v in design_product.overall(doc)] if doc.parts else [],
        "total": bill["total"],
        "missing_prices": bill["missing"],
        "problems": sum(
            1 for i in design_modes.PRODUCT.check(doc) if i.severity == "error"
        ),
    }


def _variant_doc(db, startup_id, key: str):
    row = documents.current(db, startup_id, VARIANT_KIND, key)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such variant")
    return row, design_product.Product.model_validate(row.data)


@router.get("/product/variants")
def list_variants(
    startup_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    require_startup(db, startup_id, user, Access.VIEWER)
    main = design_modes.current(design_modes.PRODUCT, db, startup_id)
    variants = []
    for key in documents.keys(db, startup_id, VARIANT_KIND):
        row, doc = _variant_doc(db, startup_id, key)
        variants.append(
            {"key": key, "version": row.version, **_figures(doc, db, startup_id)}
        )
    return {
        "main": {"name": main[0].name, **_figures(main[0], db, startup_id)}
        if main
        else None,
        "variants": variants,
    }


@router.post("/product/variants", status_code=status.HTTP_201_CREATED)
def create_variant(
    startup_id: uuid.UUID,
    body: VariantCreate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    require_startup(db, startup_id, user, Access.EDITOR)
    key = _variant_key(body.name)
    if documents.current(db, startup_id, VARIANT_KIND, key):
        raise HTTPException(status.HTTP_409_CONFLICT, "A variant has this name")
    if body.copy_of:
        source = _variant_doc(db, startup_id, body.copy_of)[1]
    else:
        main = design_modes.current(design_modes.PRODUCT, db, startup_id)
        if main is None:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, "Save a product design first"
            )
        source = main[0]
    documents.save(
        db, startup_id, VARIANT_KIND, source.model_dump(mode="json"),
        f"Copied from {body.copy_of or 'the main design'}", user.id, key,
    )  # fmt: skip
    return {"key": key}


@router.get("/product/variants/{key}")
def get_variant(
    startup_id: uuid.UUID,
    key: str,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    require_startup(db, startup_id, user, Access.VIEWER)
    row, doc = _variant_doc(db, startup_id, key)
    return {
        "key": key,
        "version": row.version,
        "document": doc.model_dump(mode="json"),
        **design_modes.product_extra(doc, db, startup_id),
    }


@router.put("/product/variants/{key}")
def save_variant(
    startup_id: uuid.UUID,
    key: str,
    body: ModeSave,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
    base: int | None = Depends(base_version),
) -> dict:
    require_startup(db, startup_id, user, Access.EDITOR)
    _variant_doc(db, startup_id, key)
    try:
        doc = design_product.Product.model_validate(body.document)
    except ValidationError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, exc.errors()[0]["msg"]
        ) from exc
    documents.save(
        db, startup_id, VARIANT_KIND, doc.model_dump(mode="json"), body.summary, user.id, key,
        base,
    )  # fmt: skip
    return get_variant(startup_id, key, db, user)


@router.post("/product/variants/{key}/use")
def use_variant(
    startup_id: uuid.UUID,
    key: str,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    """Make a variant the main design. The earlier main design stays in its history."""
    require_startup(db, startup_id, user, Access.EDITOR)
    doc = _variant_doc(db, startup_id, key)[1]
    return design_modes.save(
        design_modes.PRODUCT,
        db,
        startup_id,
        user,
        doc,
        f"Made variant {key} the main design",
    )

"""Routes shared by every versioned, approval-controlled document mode (software design, product
design, execution): read, save, check, restore, start, edit, operations, approve, reject."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.api.deps import Access, base_version, current_user, require_startup
from app.assistant.llm import (
    AssistantBusy,
    ChatModel,
    ModelUnavailable,
    get_chat_model,
    inference_slot,
)
from app.database.session import get_db
from app.models.user import User
from app.services import design, design_modes, rate_limit


class InstructionRequest(BaseModel):
    instruction: str = Field(min_length=2, max_length=500)


class OperationsRequest(BaseModel):
    operations: list[dict[str, Any]] = Field(max_length=40)
    instruction: str = Field(default="Edit", max_length=200)


class ApproveRequest(BaseModel):
    base_version: int = Field(ge=0)


def _unavailable(exc: Exception) -> HTTPException:
    return HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc))


class ModeSave(BaseModel):
    document: dict[str, Any]
    summary: str = Field(default="Saved", max_length=200)


class ModeStart(BaseModel):
    text: str | None = Field(default=None, max_length=1000)
    brief: dict[str, Any] | None = None


def add_mode_routes(
    router: APIRouter, mode: design_modes.Mode, prefix: str | None = None
) -> None:
    base = f"/{mode.name}" if prefix is None else prefix

    def parse(document: dict):
        try:
            return mode.doc_model.model_validate(document)
        except ValidationError as exc:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY, exc.errors()[0]["msg"]
            ) from exc

    @router.get(base, name=f"get_{mode.name}")
    def get_doc(
        startup_id: uuid.UUID,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ) -> dict:
        require_startup(db, startup_id, user, Access.VIEWER)
        return design_modes.view(mode, db, startup_id)

    @router.put(base, name=f"save_{mode.name}")
    def save_doc(
        startup_id: uuid.UUID,
        body: ModeSave,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
        since: int | None = Depends(base_version),
    ) -> dict:
        require_startup(db, startup_id, user, Access.EDITOR)
        return design_modes.save(
            mode, db, startup_id, user, parse(body.document), body.summary, since
        )

    @router.post(f"{base}/check", name=f"check_{mode.name}")
    def check_doc(
        startup_id: uuid.UUID,
        body: ModeSave,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ) -> dict:
        require_startup(db, startup_id, user, Access.VIEWER)
        return {"issues": [i.model_dump() for i in mode.check(parse(body.document))]}

    @router.post(f"{base}/restore/{{version}}", name=f"restore_{mode.name}")
    def restore_doc(
        startup_id: uuid.UUID,
        version: int,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ) -> dict:
        require_startup(db, startup_id, user, Access.EDITOR)
        result = design_modes.restore(mode, db, startup_id, user, version)
        if result is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "No such version")
        return result

    @router.post(f"{base}/start", name=f"start_{mode.name}")
    async def start_doc(
        startup_id: uuid.UUID, body: ModeStart, db: Session = Depends(get_db),
        user: User = Depends(current_user), model: ChatModel = Depends(get_chat_model),
    ) -> dict:  # fmt: skip
        """Propose a first structure, from a brief or from a description."""
        require_startup(db, startup_id, user, Access.EDITOR)
        rate_limit.enforce(db, "design", f"user:{user.id}")
        text = body.text or "Draft a first version"
        if body.brief is not None:
            try:
                brief = mode.brief_model.model_validate(body.brief)
            except ValidationError as exc:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY, exc.errors()[0]["msg"]
                ) from exc
        elif body.text:
            try:
                async with inference_slot():
                    brief = await design_modes.brief_from_text(
                        mode, model, body.text, design_modes.known_facts(db, startup_id)
                    )
            except (ModelUnavailable, AssistantBusy) as exc:
                raise _unavailable(exc) from exc
            if brief is None:
                raise HTTPException(
                    status.HTTP_502_BAD_GATEWAY,
                    "The model's answer could not be used. Try again.",
                )
        else:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY, "Give a description or a brief."
            )
        try:
            return await run_in_threadpool(
                design_modes.propose_start, mode, db, startup_id, user, brief, text
            )
        except ValueError as exc:  # the request needs rewording; nothing was drawn
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc

    @router.post(f"{base}/edit", name=f"edit_{mode.name}")
    async def edit_doc(
        startup_id: uuid.UUID, body: InstructionRequest, db: Session = Depends(get_db),
        user: User = Depends(current_user), model: ChatModel = Depends(get_chat_model),
    ) -> dict:  # fmt: skip
        require_startup(db, startup_id, user, Access.EDITOR)
        rate_limit.enforce(db, "design", f"user:{user.id}")
        saved = design_modes.current(mode, db, startup_id)
        if saved is None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "There is no saved design to change yet. Start one first.",
            )
        try:
            async with inference_slot():
                operations = await design_modes.operations_from_text(
                    mode, model, saved[0], body.instruction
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
                design_modes.propose_operations,
                mode,
                db,
                startup_id,
                user,
                operations,
                body.instruction,
            )
        except ValueError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc

    @router.post(f"{base}/operations", name=f"operations_{mode.name}")
    def operations_doc(
        startup_id: uuid.UUID,
        body: OperationsRequest,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ) -> dict:
        require_startup(db, startup_id, user, Access.EDITOR)
        try:
            return design_modes.propose_operations(
                mode, db, startup_id, user, body.operations, body.instruction
            )
        except ValueError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc

    @router.post(f"{base}/proposal/approve", name=f"approve_{mode.name}")
    def approve_doc(
        startup_id: uuid.UUID,
        body: ApproveRequest,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ) -> dict:
        require_startup(db, startup_id, user, Access.EDITOR)
        try:
            return design_modes.approve(mode, db, startup_id, user, body.base_version)
        except design.StaleProposal as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc

    @router.post(f"{base}/proposal/reject", name=f"reject_{mode.name}")
    def reject_doc(
        startup_id: uuid.UUID,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ) -> dict:
        require_startup(db, startup_id, user, Access.EDITOR)
        return design_modes.reject(mode, db, startup_id, user)

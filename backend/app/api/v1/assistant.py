"""The conversational assistant and the venture memory behind it.

Memory belongs to a venture and follows its sharing rules (viewers read, editors write).
A conversation belongs to the person who started it: nobody else can read it, even the
venture owner, and it stops being reachable if that person loses access to the venture.
"""

import json
import uuid
from collections.abc import AsyncIterator, Callable

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import Access, current_user, require_startup
from app.assistant import chat, memory, orchestrator, purge, tools
from app.assistant.llm import (
    ChatModel,
    get_chat_model,
    model_available,
    unavailable_reason,
)
from app.core.config import settings
from app.database.session import get_db, get_session_factory
from app.models.assistant import Conversation, Message, Run
from app.models.user import User
from app.schemas.assistant import (
    ApprovalDecision,
    AssistantStatus,
    CapabilityResponse,
    ConversationDetail,
    ConversationResponse,
    FactResponse,
    FactWrite,
    MessageResponse,
    Preferences,
    ProposalResponse,
    RunResponse,
    SendMessage,
)
from app.services import documents, rate_limit
from app.services.auth_service import audit, utcnow

router = APIRouter(tags=["assistant"])


def _valid_key(raw: str) -> str:
    try:
        return memory.normalize_key(raw)
    except memory.InvalidMemory as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc


def _own_conversation(
    db: Session, conversation_id: uuid.UUID, user: User, minimum: Access
) -> Conversation:
    conversation = db.get(Conversation, conversation_id)
    if conversation is None or conversation.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    require_startup(db, conversation.startup_id, user, minimum)
    return conversation


# --- status and preferences -----------------------------------------------------------------


@router.get("/assistant/status", response_model=AssistantStatus)
async def assistant_status(_: User = Depends(current_user)) -> AssistantStatus:
    available = await model_available()
    return AssistantStatus(
        available=available,
        reason=None if available else unavailable_reason(),
        model=settings.ai_model,
        hosted=settings.ai_provider == "hosted",
    )


@router.get("/assistant/capabilities", response_model=list[CapabilityResponse])
def capabilities(_: User = Depends(current_user)) -> list[CapabilityResponse]:
    return [
        CapabilityResponse(
            key=c.key,
            title=c.title,
            summary=c.summary,
            available=c.available,
            unavailable_reason=c.unavailable_reason,
        )
        for c in orchestrator.CAPABILITIES.values()
    ]


@router.get("/assistant/preferences", response_model=Preferences)
def get_preferences(user: User = Depends(current_user)) -> Preferences:
    return Preferences(**(user.preferences or {}))


@router.put("/assistant/preferences", response_model=Preferences)
def put_preferences(
    body: Preferences,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> Preferences:
    user.preferences = body.model_dump(exclude_none=True)
    user.updated_at = utcnow()
    db.commit()
    return body


# --- venture memory -------------------------------------------------------------------------


@router.get("/startups/{startup_id}/memory", response_model=list[FactResponse])
def list_memory(
    startup_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_startup(db, startup_id, user, Access.VIEWER)
    return memory.current_facts(db, startup_id)


@router.put("/startups/{startup_id}/memory/{key}", response_model=FactResponse)
def put_memory(
    startup_id: uuid.UUID,
    key: str,
    body: FactWrite,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """The user states or corrects something. This creates a new version."""
    require_startup(db, startup_id, user, Access.EDITOR)
    try:
        result = memory.write_fact(
            db,
            startup_id,
            _valid_key(key),
            body.value,
            provenance="user_provided",
            kind=body.kind,
            user_id=user.id,
            source="memory screen",
        )
    except memory.InvalidMemory as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    db.commit()
    return result.fact


@router.post("/startups/{startup_id}/memory/{key}/confirm", response_model=FactResponse)
def confirm_memory(
    startup_id: uuid.UUID,
    key: str,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_startup(db, startup_id, user, Access.EDITOR)
    fact = memory.confirm_fact(db, startup_id, _valid_key(key), user.id)
    if fact is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "Nothing is stored under that key"
        )
    db.commit()
    return fact


@router.get(
    "/startups/{startup_id}/memory-changes", response_model=list[ProposalResponse]
)
def list_memory_changes(
    startup_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """Changes the assistant held back because the user had not said they were corrections."""
    require_startup(db, startup_id, user, Access.VIEWER)
    return memory.pending_proposals(db, startup_id)


def _proposal_or_404(db: Session, startup_id: uuid.UUID, proposal_id: uuid.UUID):
    proposal = memory.get_proposal(db, startup_id, proposal_id)
    if proposal is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such change")
    return proposal


@router.post(
    "/startups/{startup_id}/memory-changes/{proposal_id}/apply",
    response_model=FactResponse,
)
def apply_memory_change(
    startup_id: uuid.UUID,
    proposal_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_startup(db, startup_id, user, Access.EDITOR)
    proposal = _proposal_or_404(db, startup_id, proposal_id)
    try:
        fact = memory.apply_proposal(db, proposal, user.id)
    except memory.StaleProposal as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except memory.InvalidMemory as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    audit(db, "memory.change_applied", user.id, "startup", startup_id)
    db.commit()
    return fact


@router.post(
    "/startups/{startup_id}/memory-changes/{proposal_id}/dismiss", status_code=204
)
def dismiss_memory_change(
    startup_id: uuid.UUID,
    proposal_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> None:
    require_startup(db, startup_id, user, Access.EDITOR)
    proposal = _proposal_or_404(db, startup_id, proposal_id)
    try:
        memory.dismiss_proposal(db, proposal)
    except memory.InvalidMemory as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    db.commit()


@router.post(
    "/startups/{startup_id}/memory/{key}/restore/{version}",
    response_model=FactResponse,
)
def restore_memory(
    startup_id: uuid.UUID,
    key: str,
    version: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """Roll back by writing an earlier version's value as a new version."""
    require_startup(db, startup_id, user, Access.EDITOR)
    fact = memory.restore_version(db, startup_id, _valid_key(key), version, user.id)
    if fact is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such version")
    audit(db, "memory.restored", user.id, "startup", startup_id)
    db.commit()
    return fact


@router.get(
    "/startups/{startup_id}/memory/{key}/history", response_model=list[FactResponse]
)
def memory_history(
    startup_id: uuid.UUID,
    key: str,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_startup(db, startup_id, user, Access.VIEWER)
    return memory.history(db, startup_id, _valid_key(key))


@router.delete("/startups/{startup_id}/memory/{key}", status_code=204)
def delete_memory(
    startup_id: uuid.UUID,
    key: str,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> None:
    """Permanently remove an item and its version history."""
    require_startup(db, startup_id, user, Access.EDITOR)
    removed = memory.delete_key(db, startup_id, _valid_key(key))
    if not removed:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "Nothing is stored under that key"
        )
    audit(db, "memory.deleted", user.id, "startup", startup_id)
    db.commit()


# --- conversations --------------------------------------------------------------------------


@router.post(
    "/startups/{startup_id}/conversations",
    response_model=ConversationResponse,
    status_code=201,
)
def create_conversation(
    startup_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_startup(db, startup_id, user, Access.EDITOR)
    now = utcnow()
    conversation = Conversation(
        startup_id=startup_id,
        user_id=user.id,
        title="New conversation",
        summary="",
        summarized_through=0,
        skipped_topics=[],
        created_at=now,
        updated_at=now,
    )
    db.add(conversation)
    db.commit()
    return conversation


@router.get(
    "/startups/{startup_id}/conversations", response_model=list[ConversationResponse]
)
def list_conversations(
    startup_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_startup(db, startup_id, user, Access.VIEWER)
    return list(
        db.scalars(
            select(Conversation)
            .where(
                Conversation.startup_id == startup_id, Conversation.user_id == user.id
            )
            .order_by(Conversation.updated_at.desc())
            .limit(100)
        )
    )


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(
    conversation_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    conversation = _own_conversation(db, conversation_id, user, Access.VIEWER)
    messages = list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.seq)
        )
    )
    runs = {
        r.assistant_message_id: r
        for r in db.scalars(select(Run).where(Run.conversation_id == conversation.id))
        if r.assistant_message_id is not None
    }
    out = []
    for m in messages:
        item = MessageResponse.model_validate(m)
        if m.id in runs:
            item.run = RunResponse.model_validate(runs[m.id])
        out.append(item)
    return ConversationDetail(
        **ConversationResponse.model_validate(conversation).model_dump(),
        summary=conversation.summary,
        messages=out,
        records_changed_at=documents.last_saved(db, conversation.startup_id),
    )


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(
    conversation_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> None:
    conversation = _own_conversation(db, conversation_id, user, Access.VIEWER)
    purge.delete_conversation(db, conversation.id)
    db.commit()


def _sse(event: dict) -> str:
    return f"event: {event['type']}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"


@router.post("/conversations/{conversation_id}/messages")
async def send_message(
    conversation_id: uuid.UUID,
    body: SendMessage,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
    factory: Callable[[], Session] = Depends(get_session_factory),
    model: ChatModel = Depends(get_chat_model),
) -> StreamingResponse:
    """Send a message and stream the reply as server-sent events."""
    conversation = _own_conversation(db, conversation_id, user, Access.EDITOR)
    rate_limit.enforce(db, "assistant", str(user.id))
    turn = chat.TurnInput(
        conversation_id=conversation.id,
        user_id=user.id,
        text=body.text.strip(),
        can_write=True,
    )

    async def stream() -> AsyncIterator[str]:
        async for event in chat.run_turn(factory, model, turn):
            yield _sse(event)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@router.post("/conversations/{conversation_id}/runs/{run_id}/resume")
async def resume_run(
    conversation_id: uuid.UUID,
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
    factory: Callable[[], Session] = Depends(get_session_factory),
    model: ChatModel = Depends(get_chat_model),
) -> StreamingResponse:
    """Continue a turn that was interrupted or failed, without sending the message again.

    Tool calls that already finished are reused, not run again. A turn the person cancelled
    is not resumed, and a run can be resumed only once."""
    conversation = _own_conversation(db, conversation_id, user, Access.EDITOR)
    run = db.get(Run, run_id)
    if run is None or run.conversation_id != conversation.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such run")
    if run.status not in orchestrator.RESUMABLE:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Only an interrupted or failed reply can be resumed.",
        )
    already = db.scalar(
        select(Run.id).where(
            Run.resumed_from == run.id,
            Run.status.in_(
                ("pending", "running", "waiting_for_confirmation", "completed")
            ),
        )
    )
    if already is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This reply was already resumed.")
    user_message = db.get(Message, run.user_message_id) if run.user_message_id else None
    if user_message is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "The message is no longer there.")
    rate_limit.enforce(db, "assistant", str(user.id))
    turn = chat.TurnInput(
        conversation_id=conversation.id,
        user_id=user.id,
        text=user_message.content,
        can_write=True,
        resume_run_id=run.id,
    )

    async def stream() -> AsyncIterator[str]:
        async for event in chat.run_turn(factory, model, turn):
            yield _sse(event)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@router.post("/conversations/{conversation_id}/cancel", status_code=204)
def cancel_turn(
    conversation_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> None:
    conversation = _own_conversation(db, conversation_id, user, Access.VIEWER)
    event = chat.ACTIVE_TURNS.get(conversation.id)
    if event is not None:
        event.set()


@router.post(
    "/conversations/{conversation_id}/approvals/{call_id}",
    response_model=MessageResponse,
)
async def decide_approval(
    conversation_id: uuid.UUID,
    call_id: str,
    body: ApprovalDecision,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """Approve or decline an action the assistant asked permission for."""
    conversation = _own_conversation(db, conversation_id, user, Access.EDITOR)
    for message in db.scalars(
        select(Message).where(
            Message.conversation_id == conversation.id,
            Message.status == "awaiting_approval",
        )
    ):
        records = [dict(r) for r in message.tool_calls]
        pending = next(
            (
                r
                for r in records
                if r.get("call_id") == call_id and r.get("status") == "needs_approval"
            ),
            None,
        )
        if pending is None:
            continue
        if body.approve:
            ctx = tools.ToolContext(
                db=db, startup_id=conversation.startup_id, user=user, can_write=True
            )
            result = await tools.execute(
                ctx, pending["name"], pending["arguments"], approved=True
            )
            pending.update(result.to_record())
            pending["call_id"] = call_id
            reply = (
                result.output.summary
                if result.status == "ok" and result.output
                else f"That did not work: {result.error}"
            )
        else:
            pending["status"] = "declined"
            reply = "Okay, I left it as it was."
        message.tool_calls = records
        message.status = "complete"
        db.commit()
        return MessageResponse.model_validate(
            chat.add_message(db, conversation, "assistant", reply)
        )
    raise HTTPException(status.HTTP_404_NOT_FOUND, "No pending approval with that id")

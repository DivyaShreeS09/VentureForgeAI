import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.assistant import FACT_KINDS


class FactResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    key: str
    kind: str
    value: str
    provenance: str
    source: str | None
    quote: str | None
    version: int
    is_current: bool
    created_at: datetime


class ProposalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    key: str
    proposed_value: str
    current_value: str
    current_version: int
    quote: str | None
    status: str
    created_at: datetime
    resolved_at: datetime | None


class FactWrite(BaseModel):
    value: str = Field(min_length=1, max_length=2000)
    kind: Literal[FACT_KINDS] = "fact"  # type: ignore[valid-type]


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    startup_id: uuid.UUID
    title: str
    skipped_topics: list[str]
    created_at: datetime
    updated_at: datetime


class RunResponse(BaseModel):
    """How an assistant message was produced: the plan, each step and any checks."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str
    plan: dict
    steps: list
    notes: list[str]
    resumed_from: uuid.UUID | None = None
    started_at: datetime
    finished_at: datetime | None


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    seq: int
    role: str
    content: str
    status: str
    tool_calls: list
    created_at: datetime
    run: RunResponse | None = None


class CapabilityResponse(BaseModel):
    key: str
    title: str
    summary: str
    available: bool
    # Why it is not available, for the ones that are not built yet.
    unavailable_reason: str


class ConversationDetail(ConversationResponse):
    summary: str
    messages: list[MessageResponse]
    # When a plan, budget or design was last saved: answers from before may be out of date.
    records_changed_at: datetime | None = None


class SendMessage(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class ApprovalDecision(BaseModel):
    approve: bool


class Preferences(BaseModel):
    experience: Literal["beginner", "experienced"] | None = None
    length: Literal["concise", "detailed"] | None = None


class AssistantStatus(BaseModel):
    available: bool
    model: str
    hosted: bool = False  # messages leave this server for a hosted model
    # Why it cannot answer: switched off by whoever runs the site, its free allowance is
    # spent, or it cannot be reached. None while it can answer.
    reason: Literal["off", "used_up", "unreachable"] | None = None

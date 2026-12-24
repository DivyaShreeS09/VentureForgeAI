import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.auth import Email


class StartupSummary(BaseModel):
    id: uuid.UUID
    name: str
    created_at: datetime
    # "owner", "editor" or "viewer": the caller's access to this venture.
    access: Literal["owner", "editor", "viewer"]


class MemberRequest(BaseModel):
    email: Email
    access: Literal["viewer", "editor"] = Field(default="viewer")


class MemberResponse(BaseModel):
    user_id: uuid.UUID
    email: str
    display_name: str
    primary_role: str
    access: Literal["viewer", "editor"]
    created_at: datetime

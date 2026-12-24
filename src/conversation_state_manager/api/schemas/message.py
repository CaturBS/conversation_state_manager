from enum import Enum
from uuid import UUID

from pydantic import BaseModel, Field


class MessageCreate(BaseModel):
    """Incoming user message from Chat Backend."""

    conversation_id: UUID
    chat_id: int = Field(ge=0)
    content: str = Field(min_length=1)


class MessageAccepted(BaseModel):
    """Acknowledgement after accepting an incoming message."""

    reply_path: str


class ReplyStatus(Enum):
    PENDING = "PENDING"
    READY = "READY"


class ReplyResponse(BaseModel):
    """Response returned when Chat Backend polls for a reply."""

    status: ReplyStatus
    message: str | None = None
    reply_path: str | None = None
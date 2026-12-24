from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel


class ExecutionHistoryItem(BaseModel):
    id: UUID
    sequence_no: int
    event_type: str
    origin: str
    status: str | None
    state_id: str | None
    source_history_id: UUID | None
    context_before: dict[str, Any] | None
    context_after: dict[str, Any] | None
    result: Any
    next_state_id: str | None
    event_data: dict[str, Any] | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


class ExecutionHistoryResponse(BaseModel):
    conversation_id: UUID
    limit: int | None
    offset: int
    count: int
    history: list[ExecutionHistoryItem]
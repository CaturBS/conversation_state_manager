import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from conversation_state_manager.models.base import Base


class ConversationHistory(Base):
    __tablename__ = "conversation_history"

    __table_args__ = (
        UniqueConstraint(
            "conversation_id",
            "sequence_no",
            name="uq_conversation_history_sequence",
        ),
        CheckConstraint(
            "event_type IN ('STATE_EXECUTION', 'CONTEXT_INTERVENTION')",
            name="ck_history_event_type",
        ),
        CheckConstraint(
            "origin IN ('EXECUTED', 'COPIED', 'MANUAL')",
            name="ck_history_origin",
        ),
        CheckConstraint(
            "status IS NULL OR status IN ('SUCCESS', 'SUSPEND', 'FAILED')",
            name="ck_history_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("conversation_states.conversation_id"),
        nullable=False,
    )

    sequence_no: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    event_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    origin: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    status: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
    )

    state_id: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    source_history_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("conversation_history.id"),
        nullable=True,
        index=True,
    )

    context_before: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    context_after: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    result: Mapped[Any | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    next_state_id: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    # Nama service REST yang dipanggil step ini, disalin dari
    # event_data api_call supaya saringan api-calls tidak perlu
    # menyentuh JSONB tiap baris.
    api_service_name: Mapped[str | None] = mapped_column(
        String(100), nullable=True, index=True
    )

    event_data: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
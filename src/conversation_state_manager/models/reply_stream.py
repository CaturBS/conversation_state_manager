import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    BigInteger,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from conversation_state_manager.models.base import Base


class ReplyStream(Base):
    __tablename__ = "reply_streams"

    __table_args__ = (
        CheckConstraint(
            "status IN ('OPEN', 'PENDING', 'COMPLETED', 'FAILED')",
            name="ck_reply_streams_status",
        ),
        UniqueConstraint(
            "request_id",
            name="uq_reply_streams_request_id",
        ),
        UniqueConstraint(
            "reply_token",
            name="uq_reply_streams_reply_token",
        ),
        UniqueConstraint(
            "conversation_id",
            "chat_id",
            name="uq_reply_streams_conversation_chat",
        ),
        ForeignKeyConstraint(
            ["conversation_id", "chat_id"],
            ["messages.conversation_id", "messages.chat_id"],
            name="fk_reply_streams_message",
        ),
        UniqueConstraint(
            "message_id",
            name="uq_reply_streams_message_id",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
    )

    # Koneksi langsung ke pesan user yang dibalas stream ini.
    message_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("messages.message_id"),
        nullable=False,
        index=True,
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
        index=True,
    )

    chat_id: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )

    reply_token: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="OPEN",
        server_default="OPEN",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
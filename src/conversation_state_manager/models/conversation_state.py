import uuid

from sqlalchemy import DateTime, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import Enum as SAEnum
from conversation_state_manager.enums import ConversationStatus

from .base import Base


class ConversationState(Base):

    __tablename__ = "conversation_states"

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True
    )

    # Judul dari pesan pertama user, diisi sekali saat pesan
    # pertama masuk; daftar conversation tidak perlu query lagi.
    title: Mapped[str | None] = mapped_column(Text, nullable=True)

    current_state_id: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )


    status: Mapped[ConversationStatus] = mapped_column(
        SAEnum(
            ConversationStatus,
            name="conversation_status",
            native_enum=False,
            length=20,
        ),
        nullable=False,
        default=ConversationStatus.RUNNING,
        server_default=ConversationStatus.RUNNING.value,
    )

    context: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        default=dict
    )

    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1
    )

    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )

    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now()
    )

    expires_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    last_message_received_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

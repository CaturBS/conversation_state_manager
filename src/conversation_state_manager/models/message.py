import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    DateTime,
    Identity,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class Message(Base):

    __tablename__ = "messages"

    __table_args__ = (
        UniqueConstraint(
            "conversation_id",
            "chat_id",
            name="uq_messages_conversation_chat",
        ),
        UniqueConstraint(
            "seq",
            name="uq_messages_seq",
        ),
    )

    message_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
    )

    chat_id: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )

    # Global arrival order, assigned by Postgres at INSERT time.
    # This is the coordinator's ordering key: it is monotonic across
    # all conversations, unlike chat_id which restarts at 1 for every
    # conversation_id. Gaps are allowed (rolled-back inserts) and the
    # application must never set this value itself.
    seq: Mapped[int] = mapped_column(
        BigInteger,
        Identity(start=1, increment=1, always=True),
        nullable=False,
    )

    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

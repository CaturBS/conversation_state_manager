import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from conversation_state_manager.models import ReplyMessage


class ReplyMessageRepository:

    def __init__(self, session: Session):
        self.session = session

    def create(
        self,
        stream_id: uuid.UUID,
        type: str = "TEXT",
        text: str | None = None,
        payload: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ReplyMessage:

        sequence_no = self.get_next_sequence(stream_id)

        message = ReplyMessage(
            stream_id=stream_id,
            sequence_no=sequence_no,
            type=type,
            text=text,
            payload=payload,
            metadata_=metadata,
        )

        self.session.add(message)
        self.session.flush()

        return message

    def get(
        self,
        message_id: uuid.UUID,
    ) -> ReplyMessage | None:
        statement = select(ReplyMessage).where(
            ReplyMessage.id == message_id
        )

        return self.session.scalar(statement)

    def get_next_sequence(
        self,
        stream_id: uuid.UUID,
    ) -> int:
        statement = select(
            func.coalesce(func.max(ReplyMessage.sequence_no), 0) + 1
        ).where(
            ReplyMessage.stream_id == stream_id
        )

        return self.session.scalar(statement)

    def get_after_sequence(
        self,
        stream_id: uuid.UUID,
        sequence_no: int = 0,
        limit: int | None = None,
    ) -> list[ReplyMessage]:

        statement = (
            select(ReplyMessage)
            .where(
                ReplyMessage.stream_id == stream_id,
                ReplyMessage.sequence_no > sequence_no,
            )
            .order_by(ReplyMessage.sequence_no.asc())
        )

        if limit is not None:
            statement = statement.limit(limit)

        return list(self.session.scalars(statement).all())

    def get_all(
        self,
        stream_id: uuid.UUID,
    ) -> list[ReplyMessage]:

        statement = (
            select(ReplyMessage)
            .where(ReplyMessage.stream_id == stream_id)
            .order_by(ReplyMessage.sequence_no.asc())
        )

        return list(self.session.scalars(statement).all())
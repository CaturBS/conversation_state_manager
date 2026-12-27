import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from conversation_state_manager.models import ReplyStream


class ReplyStreamRepository:

    def __init__(self, session: Session):
        self.session = session

    def create(
        self,
        request_id: uuid.UUID,
        message_id: uuid.UUID,
        conversation_id: uuid.UUID,
        chat_id: int,
        reply_token: str,
    ) -> ReplyStream:
        stream = ReplyStream(
            request_id=request_id,
            message_id=message_id,
            conversation_id=conversation_id,
            chat_id=chat_id,
            reply_token=reply_token,
        )

        self.session.add(stream)
        self.session.flush()

        return stream

    def get(self, stream_id: uuid.UUID) -> ReplyStream | None:
        statement = select(ReplyStream).where(
            ReplyStream.id == stream_id
        )

        return self.session.scalar(statement)

    def get_by_request_id(
        self,
        request_id: uuid.UUID,
    ) -> ReplyStream | None:
        statement = select(ReplyStream).where(
            ReplyStream.request_id == request_id
        )

        return self.session.scalar(statement)


    def get_by_conversation_chat_id(
        self,
        conversation_id: uuid.UUID,
        chat_id: int,
    ) -> ReplyStream | None:
        statement = select(ReplyStream).where(
            ReplyStream.conversation_id == conversation_id,
            ReplyStream.chat_id == chat_id,
        )

        return self.session.scalar(statement)

    def get_pending_by_conversation(self, conversation_id):
        statement = select(ReplyStream).where(
            ReplyStream.conversation_id == conversation_id,
            ReplyStream.status == "PENDING",
        )
        return self.session.scalar(statement)

    def get_by_reply_token(
        self,
        reply_token: str,
    ) -> ReplyStream | None:
        statement = select(ReplyStream).where(
            ReplyStream.reply_token == reply_token
        )

        return self.session.scalar(statement)

    def complete(
        self,
        stream_id: uuid.UUID,
    ) -> ReplyStream | None:
        stream = self.get(stream_id)

        if stream is None:
            return None

        stream.status = "COMPLETED"
        stream.completed_at = self.session.execute(
            select(__import__("sqlalchemy").func.now())
        ).scalar_one()

        self.session.flush()

        return stream

    def set_status(self, stream_id, status: str) -> None:
        stream = self.session.get(ReplyStream, stream_id)
        if stream is not None:
            stream.status = status

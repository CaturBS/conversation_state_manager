import secrets
import uuid

from sqlalchemy.orm import sessionmaker

from conversation_state_manager.repositories import (
    ReplyMessageRepository,
    ReplyStreamRepository,
)
from conversation_state_manager.repositories.message_repository import (
    MessageRepository,
)


class ReplyStreamNotFoundError(Exception):
    pass


class ReplyStoreService:
    def __init__(self, session_factory: sessionmaker):
        self.session_factory = session_factory

    def create_stream(
        self,
        request_id: uuid.UUID,
        conversation_id: uuid.UUID,
        chat_id: int,
    ):
        with self.session_factory() as session:
            with session.begin():
                repository = ReplyStreamRepository(session)
                message = MessageRepository(session).get_by_chat_id(
                    conversation_id=conversation_id,
                    chat_id=chat_id,
                )
                if message is None:
                    raise ReplyStreamNotFoundError(
                        "Message for reply stream not found."
                    )

                stream = repository.create(
                    request_id=request_id,
                    message_id=message.message_id,
                    conversation_id=conversation_id,
                    chat_id=chat_id,
                    reply_token=secrets.token_urlsafe(48),
                )

                return {
                    "id": stream.id,
                    "request_id": stream.request_id,
                    "reply_token": stream.reply_token,
                    "status": stream.status,
                }

    def send_message(
            self,
            stream_id: uuid.UUID,
            text: str,
            message_type: str = "TEXT",
            payload: dict | None = None,
            metadata: dict | None = None,
    ):
        with self.session_factory() as session:
            with session.begin():
                stream_repository = ReplyStreamRepository(session)
                message_repository = ReplyMessageRepository(session)

                stream = stream_repository.get(stream_id)

                if stream is None:
                    raise ReplyStreamNotFoundError(
                        f"Reply stream '{stream_id}' not found."
                    )

                if stream.status != "OPEN":
                    raise RuntimeError(
                        f"Cannot send message to stream with status "
                        f"'{stream.status}'."
                    )

                message = message_repository.create(
                    stream_id=stream_id,
                    type=message_type,
                    text=text,
                    payload=payload,
                    metadata=metadata,
                )

                return {
                    "id": message.id,
                    "stream_id": message.stream_id,
                    "sequence_no": message.sequence_no,
                    "type": message.type,
                    "text": message.text,
                    "payload": message.payload,
                    "metadata": message.metadata_,
                    "created_at": message.created_at,
                }

    def complete_stream(self, stream_id: uuid.UUID):
        with self.session_factory() as session:
            with session.begin():
                repository = ReplyStreamRepository(session)

                stream = repository.get(stream_id)

                if stream is None:
                    raise ReplyStreamNotFoundError(
                        f"Reply stream '{stream_id}' not found."
                    )

                if stream.status == "COMPLETED":
                    return stream

                stream = repository.complete(stream_id)

                return {
                    "id": stream.id,
                    "status": stream.status,
                    "completed_at": stream.completed_at,
                }

    def get_replies(
            self,
            reply_token: str,
            after: int = 0,
            limit: int = 50,
    ):
        with self.session_factory() as session:
            stream_repository = ReplyStreamRepository(session)
            message_repository = ReplyMessageRepository(session)

            stream = stream_repository.get_by_reply_token(reply_token)

            if stream is None:
                raise ReplyStreamNotFoundError(
                    "Reply stream not found."
                )

            messages = message_repository.get_after_sequence(
                stream_id=stream.id,
                sequence_no=after,
                limit=limit,
            )

            next_cursor = (
                messages[-1].sequence_no
                if messages
                else after
            )

            if stream.status == "COMPLETED":
                response_status = "COMPLETED"
            elif messages:
                response_status = "OPEN"
            else:
                response_status = "PENDING"

            return {
                "status": response_status,
                "messages": [
                    {
                        "id": message.id,
                        "sequence_no": message.sequence_no,
                        "type": message.type,
                        "text": message.text,
                        "payload": message.payload,
                        "metadata": message.metadata_,
                        "created_at": message.created_at,
                    }
                    for message in messages
                ],
                "next_cursor": next_cursor,
            }

    def get_stream(self, reply_token: str):
        with self.session_factory() as session:
            repository = ReplyStreamRepository(session)

            stream = repository.get_by_reply_token(reply_token)

            if stream is None:
                raise ReplyStreamNotFoundError(
                    "Reply stream not found."
                )

            return {
                "id": stream.id,
                "request_id": stream.request_id,
                "conversation_id": stream.conversation_id,
                "chat_id": stream.chat_id,
                "status": stream.status,
                "created_at": stream.created_at,
                "completed_at": stream.completed_at,
            }
import secrets
import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from conversation_state_manager.api.schemas.message import MessageAccepted
from conversation_state_manager.repositories import reply_stream_repository
from conversation_state_manager.repositories.message_repository import MessageRepository
from conversation_state_manager.repositories.reply_stream_repository import ReplyStreamRepository


class MessageConflictError(Exception):
    """Raised when a chat_id is reused with different message content."""


class MessagePersistenceError(Exception):
    """Raised when persisted message and reply-stream data are inconsistent."""


class ConversationTerminalError(Exception):
    """dsl"""


class MessageIngestionService:
    """Persist an incoming message and its reply stream atomically."""

    def __init__(self, session_factory: sessionmaker):
        self.session_factory = session_factory

    @staticmethod
    def _accepted_response(reply_token):
        return {
            "reply_path": f"/replies/{reply_token}",
        }


    def _existing_response(self, conversation_id, chat_id, content):
        """Resolve an idempotent retry using a fresh database session."""
        with self.session_factory() as session:
            message_repository = MessageRepository(session)
            stream_repository = ReplyStreamRepository(session)

            message = message_repository.get_by_chat_id(
                conversation_id=conversation_id,
                chat_id=chat_id,
            )

            if message is None:
                return None

            if message.content != content:
                raise MessageConflictError(
                    "chat_id already exists with different message content."
                )

            stream = stream_repository.get_by_conversation_chat_id(
                conversation_id=conversation_id,
                chat_id=chat_id,
            )

            if stream is None:
                raise MessagePersistenceError(
                    "Message exists but its reply stream is missing."
                )

            return self._accepted_response(stream.reply_token)


    def accept_message(self, message_data):
        """Store a message and create its reply stream in one transaction.

        Repeated requests with the same conversation_id, chat_id, and content
        return the original reply path. Reusing the same chat_id with different
        content is rejected.
        """
        conversation_id = message_data.conversation_id
        chat_id = message_data.chat_id
        content = message_data.content

        try:
            with self.session_factory() as session:
                with session.begin():
                    message_repository = MessageRepository(session)
                    stream_repository = ReplyStreamRepository(session)

                    existing_message = message_repository.get_by_chat_id(
                        conversation_id=conversation_id,
                        chat_id=chat_id,
                    )

                    if existing_message is not None:
                        if existing_message.content != content:
                            raise MessageConflictError(
                                "chat_id already exists with different message content."
                            )

                        existing_stream = stream_repository.get_by_conversation_chat_id(
                            conversation_id=conversation_id,
                            chat_id=chat_id,
                        )

                        if existing_stream is None:
                            raise MessagePersistenceError(
                                "Message exists but its reply stream is missing."
                            )

                        return self._accepted_response(existing_stream.reply_token)
                    else:
                        message = message_repository.create(
                            conversation_id=conversation_id,
                            chat_id=chat_id,
                            content=content
                        )

                        reply_token = str(uuid.uuid4())
                        stream_repository.create(
                            request_id=uuid.uuid4(),
                            message_id=message.message_id,
                            conversation_id=conversation_id,
                            chat_id=chat_id,
                            reply_token=reply_token,
                        )

                        return self._accepted_response(reply_token)



        except IntegrityError as exc:

            constraint_name = getattr(
                getattr(exc.orig, "diag", None),
                "constraint_name",
                None,
            )

            if constraint_name != "uq_messages_conversation_chat":
                raise

            existing_response = self._existing_response(
                conversation_id=conversation_id,
                chat_id=chat_id,
                content=content,
            )

            if existing_response is not None:
                return existing_response

            raise

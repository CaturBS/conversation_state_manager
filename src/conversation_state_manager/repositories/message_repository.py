import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from conversation_state_manager.models import Message


def title_from_text(text: str | None, limit: int = 40) -> str | None:
    """Judul conversation dari pesan pertama, dipotong + "..."."""
    if not text:
        return None
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + " ..."


class MessageRepository:

    def __init__(self, session: Session):
        self.session = session

    def get(self, message_id: uuid.UUID) -> Message | None:
        return self.session.get(Message, message_id)

    def get_by_chat_id(
        self,
        conversation_id: uuid.UUID,
        chat_id: int,
    ) -> Message | None:
        statement = select(Message).where(
            Message.conversation_id == conversation_id,
            Message.chat_id == chat_id,
        )

        return self.session.scalar(statement)

    def create(
        self,
        conversation_id: uuid.UUID,
        chat_id: int,
        content: str,
    ) -> Message:
        message = Message(
            conversation_id=conversation_id,
            chat_id=chat_id,
            content=content,
        )

        self.session.add(message)
        self.session.flush()

        return message

    def list_after_seq(
        self,
        last_seq: int | None = None,
        limit: int | None = None,
    ) -> list[Message]:
        """Return messages across all conversations in arrival order.

        This replaces the old ``list_after_received_at``: ordering is by
        the global ``Message.seq`` (assigned by Postgres at INSERT time),
        not by a timestamp, so two messages can never tie and a message
        can never be skipped because it shares a ``received_at`` value
        with the previous one. Gaps in ``seq`` are allowed, so callers
        must use ``seq > last_seq``, never ``seq = last_seq + 1``.
        """
        statement = select(Message)

        if last_seq is not None:
            statement = statement.where(Message.seq > last_seq)

        statement = statement.order_by(Message.seq)

        if limit is not None:
            statement = statement.limit(limit)

        return list(self.session.scalars(statement).all())

    def list_after(
        self,
        conversation_id: uuid.UUID,
        last_processed_message_id: uuid.UUID | None = None,
    ) -> list[Message]:
        """Return the messages of one conversation after the cursor.

        Ordering is by the global ``Message.seq``, not by ``chat_id``:
        ``chat_id`` restarts at 1 for every conversation and says nothing
        about arrival order, while ``seq`` is monotonic across all
        conversations. The cursor is still a message ID (as stored in
        ``ConversationWaitingState``); it is translated to its ``seq``
        here, so existing callers do not change.
        """
        statement = select(Message).where(
            Message.conversation_id == conversation_id
        )

        if last_processed_message_id is not None:
            cursor_statement = select(Message.seq).where(
                Message.message_id == last_processed_message_id,
                Message.conversation_id == conversation_id,
            )

            cursor_seq = self.session.scalar(cursor_statement)

            if cursor_seq is None:
                raise ValueError(
                    "Cursor message does not exist "
                    "in the specified conversation."
                )

            statement = statement.where(Message.seq > cursor_seq)

        statement = statement.order_by(Message.seq)

        return list(self.session.scalars(statement).all())

    def list_by_conversation(
        self, conversation_id: uuid.UUID
    ) -> list[Message]:
        """Return all messages of one conversation in arrival order."""
        statement = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.seq)
        )
        return list(self.session.scalars(statement).all())

    def max_chat_id(self, conversation_id: uuid.UUID) -> int | None:
        """Return the largest chat_id in a conversation, or None.

        The viewer uses this to suggest the next chat_id; the user may
        override it manually.
        """
        statement = select(func.max(Message.chat_id)).where(
            Message.conversation_id == conversation_id
        )
        return self.session.scalar(statement)

    def first_message_text(
        self, conversation_id: uuid.UUID
    ) -> str | None:
        """Return the first user message text, for viewer titles."""
        statement = (
            select(Message.content)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.seq)
            .limit(1)
        )
        return self.session.scalar(statement)

    def conversation_ids_with_messages(self) -> list[uuid.UUID]:
        """Return distinct conversation IDs that have messages.

        The viewer unions this with the conversation-state rows so a
        conversation whose messages arrived but whose state row has
        not been created yet is still visible.
        """
        statement = select(Message.conversation_id).distinct()
        return list(self.session.scalars(statement).all())

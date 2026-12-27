import uuid

from sqlalchemy import func, update, select, DateTime
from sqlalchemy.orm import Session
from datetime import datetime,timezone

from conversation_state_manager.enums import ConversationStatus
from conversation_state_manager.models import ConversationState


class ConcurrentUpdateError(Exception):
    """Raised when conversation state was modified by another process."""


class ConversationStateRepository:

    def __init__(self, session: Session):
        self.session = session

    def get(self, conversation_id: uuid.UUID):
        return self.session.get(
            ConversationState,
            conversation_id
        )

    def list_all(self, limit: int = 100) -> list[ConversationState]:
        """Return conversations, most recently updated first.

        Used by the state-machine viewer; the coordinator never lists
        conversations this way.
        """
        statement = (
            select(ConversationState)
            .order_by(ConversationState.updated_at.desc())
            .limit(limit)
        )
        return list(self.session.scalars(statement).all())

    def list_running_ids(self) -> list[uuid.UUID]:
        """Return IDs of conversations whose status is RUNNING.

        The coordinator uses this as a safety net: a RUNNING
        conversation must be driven until it stops, even when no new
        message arrived for it -- for example when it needed more
        steps than one pass allows. The message scan window alone
        cannot find it then, because its messages are already behind
        the window.
        """
        statement = select(ConversationState.conversation_id).where(
            ConversationState.status == ConversationStatus.RUNNING
        )
        return list(self.session.scalars(statement).all())

    def list_waiting_ids(self) -> list[uuid.UUID]:
        """Return IDs of conversations whose status is WAITING.

        Coordinator safety net, same reason as list_running_ids:
        a WAITING conversation whose new message already fell
        behind the scan window (the scan saw it while the
        conversation was still RUNNING and advanced the
        watermark past it) would otherwise never be found again.
        The coordinator checks each one's cursor before driving.
        """
        statement = select(ConversationState.conversation_id).where(
            ConversationState.status == ConversationStatus.WAITING
        )
        return list(self.session.scalars(statement).all())

    def list_failed(self) -> list[ConversationState]:
        statement = select(ConversationState).where(
            ConversationState.status == ConversationStatus.FAILED
        )
        return list(self.session.scalars(statement).all())

    def create(
        self,
        conversation_id: uuid.UUID,
        initial_state_id: str,
        context: dict,
        expires_at=None,
        title: str | None = None
    ):
        conversation_state = ConversationState(
            conversation_id=conversation_id,
            title=title,
            current_state_id=initial_state_id,
            context=context,
            version=1,
            expires_at=expires_at,
            last_message_received_at= datetime.now(timezone.utc)
        )

        self.session.add(conversation_state)
        self.session.flush()

        return conversation_state

    def update_received_at(
            self,
            conversation_id: uuid.UUID,
            last_message_received_at: datetime,
            version: int = 1
    ):
        statement = (
            update(ConversationState)
                .where(
                ConversationState.conversation_id == conversation_id,
                ConversationState.version == version
            )
                .values(
                last_message_received_at=last_message_received_at,
                updated_at=func.now()
            )
        )

        result = self.session.execute(statement)

        if result.rowcount != 1:
            raise ConcurrentUpdateError(
                f"Conversation '{conversation_id}' "
                "was modified or does not exist."
            )

        self.session.flush()

        return self.get(conversation_id)

    def update(
            self,
            conversation_id: uuid.UUID,
            current_state_id: str | None,
            context: dict,
            status: str,
            expected_version: int = 1
    ):
        statement = (
            update(ConversationState)
                .where(
                ConversationState.conversation_id == conversation_id,
                ConversationState.version == expected_version
            )
                .values(
                current_state_id=current_state_id,
                context=context,
                status=status,
                # Optimistic locking: the row's version advances by
                # one on every successful update, so the execution
                # service's response (version + 1) matches what is
                # actually stored, and the next step expects the new
                # version. Without this increment the version would
                # stay at 1 forever and the response would lie.
                version=ConversationState.version + 1,
                updated_at=func.now()
            )
        )

        result = self.session.execute(statement)

        if result.rowcount != 1:
            raise ConcurrentUpdateError(
                f"Conversation '{conversation_id}' "
                "was modified or does not exist."
            )

        self.session.flush()

        return self.get(conversation_id)

    def get_for_update(self, conversation_id: uuid.UUID):
        statement = (
            select(ConversationState)
            .where(
                ConversationState.conversation_id == conversation_id
            )
            .with_for_update()
        )

        return self.session.scalar(statement)
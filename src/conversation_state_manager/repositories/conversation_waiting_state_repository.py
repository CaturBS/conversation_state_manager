import uuid

from sqlalchemy.orm import Session
from conversation_state_manager.models import ConversationWaitingState


class ConversationWaitingStateRepository:

    def __init__(self, session: Session):
        self.session = session

    def get(
        self,
        conversation_id: uuid.UUID,
    ) -> ConversationWaitingState | None:
        return self.session.get(
            ConversationWaitingState,
            conversation_id,
        )

    def create(
        self,
        conversation_id: uuid.UUID,
        last_processed_message_id: uuid.UUID | None = None,
    ) -> ConversationWaitingState:
        waiting_state = ConversationWaitingState(
            conversation_id=conversation_id,
            last_processed_message_id=last_processed_message_id,
        )

        self.session.add(waiting_state)
        self.session.flush()

        return waiting_state

    def update_cursor(
        self,
        conversation_id: uuid.UUID,
        last_processed_message_id: uuid.UUID | None,
    ) -> ConversationWaitingState | None:
        waiting_state = self.get(conversation_id)

        if waiting_state is None:
            return None

        waiting_state.last_processed_message_id = (
            last_processed_message_id
        )

        self.session.flush()

        return waiting_state

    def delete(self, conversation_id: uuid.UUID) -> bool:
        waiting_state = self.get(conversation_id)

        if waiting_state is None:
            return False

        self.session.delete(waiting_state)
        self.session.flush()

        return True

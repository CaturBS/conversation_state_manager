import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from conversation_state_manager.models import ConversationHistory


class ConversationHistoryRepository:
    def __init__(self, session: Session):
        self.session = session

    def create(
        self,
        conversation_id: uuid.UUID,
        sequence_no: int,
        event_type: str,
        origin: str,
        status: str | None = None,
        state_id: str | None = None,
        source_history_id: uuid.UUID | None = None,
        context_before: dict | None = None,
        context_after: dict | None = None,
        result: Any | None = None,
        next_state_id: str | None = None,
        event_data: dict | None = None,
        api_service_name: str | None = None,
        started_at=None,
        completed_at=None,
    ) -> ConversationHistory:
        history = ConversationHistory(
            conversation_id=conversation_id,
            sequence_no=sequence_no,
            event_type=event_type,
            origin=origin,
            status=status,
            state_id=state_id,
            source_history_id=source_history_id,
            context_before=context_before,
            context_after=context_after,
            result=result,
            next_state_id=next_state_id,
            event_data=event_data,
            api_service_name=api_service_name,
            started_at=started_at,
            completed_at=completed_at,
        )

        self.session.add(history)
        self.session.flush()

        return history

    def get(
        self,
        history_id: uuid.UUID,
    ) -> ConversationHistory | None:
        return self.session.get(ConversationHistory, history_id)

    def get_by_sequence(
        self,
        conversation_id: uuid.UUID,
        sequence_no: int,
    ) -> ConversationHistory | None:
        statement = select(ConversationHistory).where(
            ConversationHistory.conversation_id == conversation_id,
            ConversationHistory.sequence_no == sequence_no,
        )

        return self.session.scalar(statement)

    def get_next_sequence(
            self,
            conversation_id: uuid.UUID,
    ) -> int:
        statement = select(
            func.coalesce(
                func.max(ConversationHistory.sequence_no),
                0,
            ) + 1
        ).where(
            ConversationHistory.conversation_id == conversation_id
        )

        return self.session.scalar(statement)

    def get_all(
        self,
        conversation_id: uuid.UUID,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[ConversationHistory]:
        statement = (
            select(ConversationHistory)
            .where(
                ConversationHistory.conversation_id == conversation_id
            )
            .order_by(ConversationHistory.sequence_no.asc())
            .offset(offset)
        )

        if limit is not None:
            statement = statement.limit(limit)

        return list(self.session.scalars(statement).all())

    def get_after_sequence(
        self,
        conversation_id: uuid.UUID,
        sequence_no: int,
        limit: int | None = None,
    ) -> list[ConversationHistory]:
        statement = (
            select(ConversationHistory)
            .where(
                ConversationHistory.conversation_id == conversation_id,
                ConversationHistory.sequence_no > sequence_no,
            )
            .order_by(ConversationHistory.sequence_no.asc())
        )

        if limit is not None:
            statement = statement.limit(limit)

        return list(self.session.scalars(statement).all())

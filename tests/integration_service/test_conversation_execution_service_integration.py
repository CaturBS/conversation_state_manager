"""Integration tests for ConversationExecutionService using PostgreSQL.

These tests use the application's existing DATABASE_URL. They do not create,
truncate, or drop tables. Each test inserts rows with a fresh conversation UUID
and removes only rows belonging to that UUID during teardown.

Run with::

    pytest tests/integration/test_conversation_execution_service_integration.py -v
"""

from __future__ import annotations

import os
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, delete, inspect, text
from sqlalchemy.orm import sessionmaker

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - optional convenience for local development
    load_dotenv = None

if load_dotenv is not None:
    load_dotenv()

from conversation_state_manager.engine.state_registry import StateRegistry
from conversation_state_manager.enums.conversation_status import ConversationStatus
from conversation_state_manager.enums.execution_result import ExecutionResult
from conversation_state_manager.models import (
    ConversationHistory,
    ConversationState,
    ConversationWaitingState,
    Message,
)
from conversation_state_manager.repositories.conversation_state_repository import (
    ConversationStateRepository,
)
from conversation_state_manager.repositories.conversation_waiting_state_repository import (
    ConversationWaitingStateRepository,
)
from conversation_state_manager.repositories.message_repository import MessageRepository
from conversation_state_manager.services.conversation_execution_service import (
    ConversationExecutionService,
)
from conversation_state_manager.states import BaseState


@pytest.fixture(scope="session")
def db_engine():
    """Connect to the configured development PostgreSQL database."""
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip(
            "DATABASE_URL is not set; configure it for the development PostgreSQL database."
        )

    engine = create_engine(database_url, pool_pre_ping=True)

    if engine.dialect.name != "postgresql":
        engine.dispose()
        pytest.fail(
            "These integration tests require PostgreSQL; "
            f"received dialect {engine.dialect.name!r}."
        )

    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))

    required_tables = {
        "conversation_states",
        "conversation_history",
        "conversation_waiting_states",
        "messages",
    }
    existing_tables = set(inspect(engine).get_table_names())
    missing_tables = sorted(required_tables - existing_tables)

    if missing_tables:
        engine.dispose()
        pytest.fail(
            "Required tables are missing from the development database: "
            f"{', '.join(missing_tables)}. Apply the project's Alembic migrations first."
        )

    yield engine
    engine.dispose()


@pytest.fixture
def suspend_history_status_supported(db_engine):
    """Skip the SUSPEND test until PostgreSQL allows SUSPEND history rows."""
    statement = text(
        """
        SELECT pg_get_constraintdef(oid)
        FROM pg_constraint
        WHERE conname = 'ck_history_status'
          AND conrelid = 'conversation_history'::regclass
        """
    )
    with db_engine.connect() as connection:
        constraint_definition = connection.execute(statement).scalar_one_or_none()

    if not constraint_definition or "SUSPEND" not in constraint_definition.upper():
        pytest.skip(
            "The database constraint ck_history_status does not yet allow "
            "SUSPEND. Apply conversation_history_status_constraint.sql first."
        )


@pytest.fixture(scope="session")
def db_session_factory(db_engine):
    """Provide SQLAlchemy sessions for the real repositories and service."""
    return sessionmaker(bind=db_engine, expire_on_commit=False)


@pytest.fixture

def conversation_id(db_session_factory):
    """Create a unique conversation ID and clean up only its test rows."""
    identifier = uuid4()
    yield identifier

    with db_session_factory.begin() as session:
        # Remove dependent rows before their referenced records.
        session.execute(
            delete(ConversationWaitingState).where(
                ConversationWaitingState.conversation_id == identifier
            )
        )
        session.execute(
            delete(ConversationHistory).where(
                ConversationHistory.conversation_id == identifier
            )
        )
        session.execute(
            delete(Message).where(Message.conversation_id == identifier)
        )
        session.execute(
            delete(ConversationState).where(
                ConversationState.conversation_id == identifier
            )
        )


def _seed_conversation(
    session_factory: sessionmaker,
    conversation_id: UUID,
    initial_state_id: str,
    *,
    status: ConversationStatus = ConversationStatus.RUNNING,
    context: dict | None = None,
) -> None:
    """Insert one conversation using the real ConversationStateRepository."""
    with session_factory.begin() as session:
        repository = ConversationStateRepository(session)
        conversation = repository.create(
            conversation_id=conversation_id,
            initial_state_id=initial_state_id,
            context=context or {},
        )
        conversation.status = status
        session.flush()


def _create_registry(*state_classes: type[BaseState]) -> StateRegistry:
    """Register concrete test states in a real StateRegistry."""
    registry = StateRegistry()
    for state_class in state_classes:
        registry.register(state_class)
    return registry


def _load_conversation(session_factory: sessionmaker, conversation_id: UUID):
    """Read persisted conversation fields without returning a detached ORM row."""
    with session_factory() as session:
        conversation = session.get(ConversationState, conversation_id)
        if conversation is None:
            return None
        return {
            "current_state_id": conversation.current_state_id,
            "status": conversation.status,
            "context": conversation.context,
            "version": conversation.version,
        }


def _load_history(session_factory: sessionmaker, conversation_id: UUID):
    """Return persisted history rows in sequence order."""
    with session_factory() as session:
        return list(
            session.query(ConversationHistory)
            .filter(ConversationHistory.conversation_id == conversation_id)
            .order_by(ConversationHistory.sequence_no.asc())
            .all()
        )


class SuccessTransitionState(BaseState):
    state_id = "integration.success_transition"
    name = "Integration success transition"
    description = "Mutates context and transitions to a registered state."

    def execute(self, execution_context):
        execution_context.context["transition_executed"] = True
        return {"message": "transition completed"}

    def next(self, execution_context, result):
        return {
            "status": ExecutionResult.SUCCESS,
            "next_state": SuccessTargetState.state_id,
        }


class SuccessTargetState(BaseState):
    state_id = "integration.success_target"
    name = "Integration target"
    description = "Registered target state; not executed by the single-step test."

    def execute(self, execution_context):
        return None

    def next(self, execution_context, result):
        return {
            "status": ExecutionResult.SUCCESS,
            "next_state": None,
        }


class SuccessTerminalState(BaseState):
    state_id = "integration.success_terminal"
    name = "Integration terminal state"
    description = "Completes the conversation."

    def execute(self, execution_context):
        execution_context.context["terminal_executed"] = True
        return {"completed": True}

    def next(self, execution_context, result):
        return {
            "status": ExecutionResult.SUCCESS,
            "next_state": None,
        }


def _build_suspend_state(cursor_message_id: UUID) -> type[BaseState]:
    """Build a state that persists a real message cursor before suspending."""

    class SuspendState(BaseState):
        state_id = "integration.suspend"
        name = "Integration suspend state"
        description = "Stores a processed-message cursor and suspends."

        def execute(self, execution_context):
            execution_context.context["messages_processed"] = 2
            return {"messages_processed": 2}

        def next(self, execution_context, result):
            waiting_repository = execution_context.repositories[
                "conversation_waiting_state"
            ]
            waiting_repository.create(
                conversation_id=execution_context.conversation_id,
                last_processed_message_id=cursor_message_id,
            )
            return {
                "status": ExecutionResult.SUSPEND,
                "next_state": None,
            }

    return SuspendState


def _build_resume_state() -> type[BaseState]:
    """Build a state that restores its cursor and reads only later messages."""

    class ResumeState(BaseState):
        state_id = "integration.resume"
        name = "Integration resume state"
        description = "Restores a waiting cursor and reads later messages."
        observed_chat_ids: list[int] = []
        observed_cursor_id: UUID | None = None

        def on_enter(self, execution_context):
            waiting_repository = execution_context.repositories[
                "conversation_waiting_state"
            ]
            waiting_state = waiting_repository.get(
                execution_context.conversation_id
            )
            if waiting_state is None:
                raise RuntimeError("Expected a waiting-state record on resume.")

            self.last_processed_message_id = (
                waiting_state.last_processed_message_id
            )
            type(self).observed_cursor_id = self.last_processed_message_id
            waiting_repository.delete(execution_context.conversation_id)

        def execute(self, execution_context):
            message_repository = execution_context.repositories["message"]
            messages = message_repository.list_after(
                conversation_id=execution_context.conversation_id,
                last_processed_message_id=self.last_processed_message_id,
            )
            chat_ids = [message.chat_id for message in messages]
            type(self).observed_chat_ids = chat_ids
            execution_context.context["resumed_chat_ids"] = chat_ids
            return {"chat_ids": chat_ids}

        def next(self, execution_context, result):
            return {
                "status": ExecutionResult.SUCCESS,
                "next_state": None,
            }

    return ResumeState


class FailingState(BaseState):
    state_id = "integration.failure"
    name = "Integration failure state"
    description = "Mutates context and raises to verify rollback semantics."

    def execute(self, execution_context):
        execution_context.context["partial_change"] = "must be rolled back"
        raise ValueError("integration test failure")

    def next(self, execution_context, result):
        raise AssertionError("next() must not run after execute() raises")



def test_success_transition_persists_conversation_and_history(
    db_session_factory,
    conversation_id,
):
    _seed_conversation(
        db_session_factory,
        conversation_id,
        SuccessTransitionState.state_id,
        context={"initial": "value"},
    )
    registry = _create_registry(SuccessTransitionState, SuccessTargetState)
    service = ConversationExecutionService(db_session_factory, registry)

    response = service.execute_step(conversation_id)

    persisted = _load_conversation(db_session_factory, conversation_id)
    history = _load_history(db_session_factory, conversation_id)

    assert response["status"] == ConversationStatus.RUNNING.value
    assert persisted["current_state_id"] == SuccessTargetState.state_id
    assert persisted["status"] is ConversationStatus.RUNNING
    assert persisted["context"] == {
        "initial": "value",
        "transition_executed": True,
    }
    assert persisted["version"] == 2

    assert len(history) == 1
    assert history[0].sequence_no == 1
    assert history[0].status == ExecutionResult.SUCCESS.value
    assert history[0].state_id == SuccessTransitionState.state_id
    assert history[0].next_state_id == SuccessTargetState.state_id
    assert history[0].context_before == {"initial": "value"}
    assert history[0].context_after["transition_executed"] is True


def test_success_terminal_persists_completed_conversation(
    db_session_factory,
    conversation_id,
):
    _seed_conversation(
        db_session_factory,
        conversation_id,
        SuccessTerminalState.state_id,
    )
    service = ConversationExecutionService(
        db_session_factory,
        _create_registry(SuccessTerminalState),
    )

    response = service.execute_step(conversation_id)

    persisted = _load_conversation(db_session_factory, conversation_id)
    history = _load_history(db_session_factory, conversation_id)

    assert response["status"] == ConversationStatus.COMPLETED.value
    assert response["current_state_id"] is None
    assert persisted["status"] is ConversationStatus.COMPLETED
    assert persisted["current_state_id"] is None
    assert persisted["context"]["terminal_executed"] is True
    assert len(history) == 1
    assert history[0].status == ExecutionResult.SUCCESS.value
    assert history[0].next_state_id is None


def test_suspend_persists_waiting_status_and_message_cursor(
    db_session_factory,
    conversation_id,
    suspend_history_status_supported,
):
    _seed_conversation(
        db_session_factory,
        conversation_id,
        "integration.suspend",
    )

    with db_session_factory.begin() as session:
        message = MessageRepository(session).create(
            conversation_id=conversation_id,
            chat_id=2,
            content="processed message",
        )
        cursor_message_id = message.message_id

    suspend_state = _build_suspend_state(cursor_message_id)
    service = ConversationExecutionService(
        db_session_factory,
        _create_registry(suspend_state),
    )

    response = service.execute_step(conversation_id)

    persisted = _load_conversation(db_session_factory, conversation_id)
    history = _load_history(db_session_factory, conversation_id)

    with db_session_factory() as session:
        waiting_state = session.get(ConversationWaitingState, conversation_id)
        assert waiting_state is not None
        assert waiting_state.last_processed_message_id == cursor_message_id

    assert response["status"] == ConversationStatus.WAITING.value
    assert response["current_state_id"] == suspend_state.state_id
    assert persisted["status"] is ConversationStatus.WAITING
    assert persisted["current_state_id"] == suspend_state.state_id
    assert persisted["context"]["messages_processed"] == 2
    assert len(history) == 1
    assert history[0].status == ExecutionResult.SUSPEND.value


def test_resume_waiting_conversation_restores_cursor_and_deletes_waiting_record(
    db_session_factory,
    conversation_id,
):
    _seed_conversation(
        db_session_factory,
        conversation_id,
        "integration.resume",
        status=ConversationStatus.WAITING,
        context={"before_resume": True},
    )

    with db_session_factory.begin() as session:
        message_repository = MessageRepository(session)
        message_repository.create(conversation_id, 1, "first message")
        cursor_message = message_repository.create(
            conversation_id,
            2,
            "last processed message",
        )
        message_repository.create(conversation_id, 3, "new message")
        message_repository.create(conversation_id, 4, "another new message")

        ConversationWaitingStateRepository(session).create(
            conversation_id=conversation_id,
            last_processed_message_id=cursor_message.message_id,
        )

    resume_state = _build_resume_state()
    service = ConversationExecutionService(
        db_session_factory,
        _create_registry(resume_state),
    )

    response = service.execute_step(conversation_id)

    persisted = _load_conversation(db_session_factory, conversation_id)
    history = _load_history(db_session_factory, conversation_id)

    with db_session_factory() as session:
        waiting_state = session.get(ConversationWaitingState, conversation_id)

    assert response["status"] == ConversationStatus.COMPLETED.value
    assert persisted["status"] is ConversationStatus.COMPLETED
    assert persisted["current_state_id"] is None
    assert persisted["context"]["resumed_chat_ids"] == [3, 4]
    assert resume_state.observed_cursor_id == cursor_message.message_id
    assert resume_state.observed_chat_ids == [3, 4]
    assert waiting_state is None
    assert len(history) == 1
    assert history[0].status == ExecutionResult.SUCCESS.value


def test_failed_execution_rolls_back_context_but_commits_failure_history(
    db_session_factory,
    conversation_id,
):
    initial_context = {"stable": "keep this"}
    _seed_conversation(
        db_session_factory,
        conversation_id,
        FailingState.state_id,
        context=initial_context,
    )
    service = ConversationExecutionService(
        db_session_factory,
        _create_registry(FailingState),
    )

    with pytest.raises(ValueError, match="integration test failure"):
        service.execute_step(conversation_id)

    persisted = _load_conversation(db_session_factory, conversation_id)
    history = _load_history(db_session_factory, conversation_id)

    assert persisted["status"] is ConversationStatus.FAILED
    assert persisted["current_state_id"] == FailingState.state_id
    assert persisted["context"] == initial_context
    assert persisted["version"] == 2

    assert len(history) == 1
    assert history[0].status == ExecutionResult.FAILED.value
    assert history[0].state_id == FailingState.state_id
    assert history[0].event_data == {
        "error": "integration test failure"
    }
    assert history[0].context_before == initial_context
    assert history[0].context_after == initial_context


def test_get_execution_history_reads_records_from_postgresql(
    db_session_factory,
    conversation_id,
):
    _seed_conversation(
        db_session_factory,
        conversation_id,
        SuccessTerminalState.state_id,
    )
    service = ConversationExecutionService(
        db_session_factory,
        _create_registry(SuccessTerminalState),
    )
    service.execute_step(conversation_id)

    records = service.get_execution_history(
        conversation_id=conversation_id,
        limit=1,
        offset=0,
    )

    assert len(records) == 1
    assert records[0]["sequence_no"] == 1
    assert records[0]["event_type"] == "STATE_EXECUTION"
    assert records[0]["status"] == ExecutionResult.SUCCESS.value
    assert records[0]["state_id"] == SuccessTerminalState.state_id

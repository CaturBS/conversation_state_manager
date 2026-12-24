"""Unit tests for :class:`ConversationExecutionService`.

The tests isolate the service from SQLAlchemy and the state engine by mocking
its repository constructors and the ``StateEngine`` dependency.
"""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest

import conversation_state_manager.services.conversation_execution_service as service_module
from conversation_state_manager.enums.conversation_status import ConversationStatus
from conversation_state_manager.enums.execution_result import ExecutionResult
from conversation_state_manager.services.conversation_execution_service import (
    ConversationExecutionService,
    ConversationNotFoundError,
)


# ---------------------------------------------------------------------------
# Test constants
# ---------------------------------------------------------------------------

INITIAL_STATE_ID = "initial_state"
NEXT_STATE_ID = "next_state"


# ---------------------------------------------------------------------------
# Fixtures: identifiers and persisted conversation
# ---------------------------------------------------------------------------

@pytest.fixture

def conversation_id() -> UUID:
    """Return a unique conversation identifier."""
    return uuid4()


@pytest.fixture

def request_id() -> UUID:
    """Return a unique request identifier."""
    return uuid4()


@pytest.fixture

def reply_stream_id() -> UUID:
    """Return a unique reply-stream identifier."""
    return uuid4()


@pytest.fixture

def conversation(conversation_id: UUID) -> SimpleNamespace:
    """Create the default persisted conversation used by service tests."""
    return SimpleNamespace(
        conversation_id=conversation_id,
        current_state_id=INITIAL_STATE_ID,
        status=ConversationStatus.RUNNING,
        context={"initial_value": "before"},
        version=1,
    )


# ---------------------------------------------------------------------------
# Fixtures: SQLAlchemy session and repositories
# ---------------------------------------------------------------------------

@pytest.fixture

def session() -> MagicMock:
    """Provide a mocked session with context-manager transaction support."""
    mocked_session = MagicMock(name="session")
    mocked_session.__enter__.return_value = mocked_session
    mocked_session.begin.return_value.__enter__.return_value = None
    return mocked_session


@pytest.fixture

def session_factory(session: MagicMock) -> MagicMock:
    """Return a session factory that yields the mocked session."""
    return MagicMock(name="session_factory", return_value=session)


@pytest.fixture

def repository_mocks(
    monkeypatch: pytest.MonkeyPatch,
    conversation: SimpleNamespace,
) -> SimpleNamespace:
    """Patch repository constructors and return the four repository mocks.

    :param monkeypatch: Pytest helper used to replace repository constructors.
    :param conversation: Default persisted conversation returned by the state
        repository.
    :returns: A namespace exposing all repository mocks used by the service.
    :rtype: types.SimpleNamespace
    """
    state_repository = MagicMock(name="conversation_state_repository")
    state_repository.get_for_update.return_value = conversation

    history_repository = MagicMock(name="conversation_history_repository")
    history_repository.get_next_sequence.return_value = 1
    history_repository.create.return_value = SimpleNamespace(
        id=uuid4(),
        sequence_no=1,
    )
    history_repository.get_all.return_value = []

    message_repository = MagicMock(name="message_repository")

    waiting_state_repository = MagicMock(
        name="conversation_waiting_state_repository"
    )
    waiting_state_repository.get.return_value = None

    monkeypatch.setattr(
        service_module,
        "ConversationStateRepository",
        lambda db_session: state_repository,
    )
    monkeypatch.setattr(
        service_module,
        "ConversationHistoryRepository",
        lambda db_session: history_repository,
    )
    monkeypatch.setattr(
        service_module,
        "MessageRepository",
        lambda db_session: message_repository,
    )
    monkeypatch.setattr(
        service_module,
        "ConversationWaitingStateRepository",
        lambda db_session: waiting_state_repository,
    )

    return SimpleNamespace(
        conversation_state=state_repository,
        conversation_history=history_repository,
        message=message_repository,
        conversation_waiting_state=waiting_state_repository,
    )


# ---------------------------------------------------------------------------
# Fixtures: StateEngine and service
# ---------------------------------------------------------------------------

@pytest.fixture

def execution_record() -> dict:
    """Return a default successful execution record."""
    return {
        "state_id": INITIAL_STATE_ID,
        "status": ExecutionResult.SUCCESS.value,
        "result": {"processed": True},
        "next_state_id": NEXT_STATE_ID,
        "error": None,
    }


@pytest.fixture

def state_engine_factory(
    monkeypatch: pytest.MonkeyPatch,
    execution_record: dict,
) -> SimpleNamespace:
    """Patch ``StateEngine`` and expose its instance and constructor mock.

    Keeping the constructor mock allows tests to inspect the actual
    ``ExecutionContext`` passed by the service to the engine.
    """
    engine = MagicMock(name="state_engine")
    engine.current_state_id = NEXT_STATE_ID
    engine.status = ConversationStatus.RUNNING
    engine.execution_history = [execution_record]
    engine.step.return_value = execution_record

    engine_constructor = MagicMock(
        name="StateEngine",
        return_value=engine,
    )
    monkeypatch.setattr(service_module, "StateEngine", engine_constructor)

    return SimpleNamespace(
        engine=engine,
        constructor=engine_constructor,
    )


@pytest.fixture

def services() -> dict:
    """Provide application services injected into the execution context."""
    return {"example_service": MagicMock(name="example_service")}


@pytest.fixture

def execution_service(
    session_factory: MagicMock,
    services: dict,
) -> ConversationExecutionService:
    """Build the service under test using the mocked session factory."""
    registry = MagicMock(name="state_registry")
    return ConversationExecutionService(
        session_factory=session_factory,
        registry=registry,
        services=services,
    )


# ---------------------------------------------------------------------------
# execute_step tests
# ---------------------------------------------------------------------------

def test_execute_step_success(
    execution_service: ConversationExecutionService,
    conversation: SimpleNamespace,
    conversation_id: UUID,
    request_id: UUID,
    reply_stream_id: UUID,
    repository_mocks: SimpleNamespace,
    state_engine_factory: SimpleNamespace,
    execution_record: dict,
    services: dict,
):
    """Persist a successful execution and pass all repositories to the state."""
    response = execution_service.execute_step(
        conversation_id=conversation_id,
        request_id=request_id,
        reply_stream_id=reply_stream_id,
    )

    repository_mocks.conversation_state.get_for_update.assert_called_once_with(
        conversation_id
    )
    state_engine_factory.constructor.assert_called_once()
    state_engine_factory.engine.step.assert_called_once_with()

    engine_context = state_engine_factory.constructor.call_args.kwargs[
        "execution_context"
    ]
    assert engine_context.conversation_id == conversation_id
    assert engine_context.request_id == request_id
    assert engine_context.reply_stream_id == reply_stream_id
    assert engine_context.context == conversation.context
    assert engine_context.services is services
    assert engine_context.repositories == {
        "conversation_state": repository_mocks.conversation_state,
        "message": repository_mocks.message,
        "conversation_waiting_state": (
            repository_mocks.conversation_waiting_state
        ),
    }

    repository_mocks.conversation_state.update.assert_called_once_with(
        conversation_id=conversation_id,
        current_state_id=NEXT_STATE_ID,
        context=conversation.context,
        status=ConversationStatus.RUNNING,
        expected_version=conversation.version,
    )
    repository_mocks.conversation_history.create.assert_called_once()
    history_kwargs = repository_mocks.conversation_history.create.call_args.kwargs
    assert history_kwargs["conversation_id"] == conversation_id
    assert history_kwargs["sequence_no"] == 1
    assert history_kwargs["status"] == ExecutionResult.SUCCESS.value
    assert history_kwargs["state_id"] == INITIAL_STATE_ID
    assert history_kwargs["result"] == execution_record["result"]
    assert history_kwargs["next_state_id"] == NEXT_STATE_ID
    assert history_kwargs["event_data"] is None

    assert response == {
        "conversation_id": str(conversation_id),
        "current_state_id": NEXT_STATE_ID,
        "status": ConversationStatus.RUNNING.value,
        "version": conversation.version + 1,
        "history_id": str(
            repository_mocks.conversation_history.create.return_value.id
        ),
        "sequence_no": 1,
        "execution": execution_record,
    }


def test_execute_step_suspend_creates_waiting_record(
    execution_service: ConversationExecutionService,
    conversation: SimpleNamespace,
    conversation_id: UUID,
    repository_mocks: SimpleNamespace,
    state_engine_factory: SimpleNamespace,
):
    """Persist WAITING and create a waiting record when the state omitted one."""
    suspend_record = {
        "state_id": INITIAL_STATE_ID,
        "status": ExecutionResult.SUSPEND.value,
        "result": {"processed_count": 3},
        "next_state_id": None,
        "error": None,
    }
    state_engine_factory.engine.current_state_id = INITIAL_STATE_ID
    state_engine_factory.engine.status = ConversationStatus.WAITING
    state_engine_factory.engine.execution_history = [suspend_record]
    state_engine_factory.engine.step.return_value = suspend_record

    response = execution_service.execute_step(conversation_id)

    repository_mocks.conversation_waiting_state.get.assert_called_once_with(
        conversation_id
    )
    repository_mocks.conversation_waiting_state.create.assert_called_once_with(
        conversation_id=conversation_id
    )
    repository_mocks.conversation_state.update.assert_called_once_with(
        conversation_id=conversation_id,
        current_state_id=INITIAL_STATE_ID,
        context=conversation.context,
        status=ConversationStatus.WAITING,
        expected_version=conversation.version,
    )

    history_kwargs = repository_mocks.conversation_history.create.call_args.kwargs
    assert history_kwargs["status"] == ExecutionResult.SUSPEND.value
    assert history_kwargs["next_state_id"] is None
    assert response["status"] == ConversationStatus.WAITING.value
    assert response["current_state_id"] == INITIAL_STATE_ID


def test_execute_step_failed_persists_failure_then_reraises(
    execution_service: ConversationExecutionService,
    conversation: SimpleNamespace,
    conversation_id: UUID,
    repository_mocks: SimpleNamespace,
    state_engine_factory: SimpleNamespace,
):
    """Discard partial context while committing FAILED status and history."""
    execution_error = RuntimeError("State execution failed")
    failed_record = {
        "state_id": INITIAL_STATE_ID,
        "status": ExecutionResult.FAILED.value,
        "result": None,
        "next_state_id": None,
        "error": str(execution_error),
    }
    state_engine_factory.engine.current_state_id = INITIAL_STATE_ID
    state_engine_factory.engine.status = ConversationStatus.FAILED
    state_engine_factory.engine.execution_history = [failed_record]

    def fail_after_context_mutation():
        """Simulate a state mutating context before it raises an error."""
        execution_context = state_engine_factory.constructor.call_args.kwargs[
            "execution_context"
        ]
        execution_context.context["partial_change"] = "must be discarded"
        raise execution_error

    state_engine_factory.engine.step.side_effect = fail_after_context_mutation

    with pytest.raises(RuntimeError, match="State execution failed") as exc_info:
        execution_service.execute_step(conversation_id)

    assert exc_info.value is execution_error
    repository_mocks.conversation_state.update.assert_called_once_with(
        conversation_id=conversation_id,
        current_state_id=INITIAL_STATE_ID,
        context=conversation.context,
        status=ConversationStatus.FAILED,
        expected_version=conversation.version,
    )

    history_kwargs = repository_mocks.conversation_history.create.call_args.kwargs
    assert history_kwargs["status"] == ExecutionResult.FAILED.value
    assert history_kwargs["context_before"] == conversation.context
    assert history_kwargs["context_after"] == conversation.context
    assert history_kwargs["event_data"] == {
        "error": str(execution_error)
    }


def test_execute_step_raises_when_conversation_does_not_exist(
    execution_service: ConversationExecutionService,
    conversation_id: UUID,
    repository_mocks: SimpleNamespace,
    state_engine_factory: SimpleNamespace,
):
    """Raise ConversationNotFoundError without starting state execution."""
    repository_mocks.conversation_state.get_for_update.return_value = None

    with pytest.raises(ConversationNotFoundError, match="not found"):
        execution_service.execute_step(conversation_id)

    state_engine_factory.constructor.assert_not_called()
    repository_mocks.conversation_state.update.assert_not_called()
    repository_mocks.conversation_history.create.assert_not_called()


@pytest.mark.parametrize(
    "terminal_status",
    [ConversationStatus.COMPLETED, ConversationStatus.FAILED],
)
def test_execute_step_rejects_terminal_conversation(
    terminal_status: ConversationStatus,
    execution_service: ConversationExecutionService,
    conversation: SimpleNamespace,
    conversation_id: UUID,
    repository_mocks: SimpleNamespace,
    state_engine_factory: SimpleNamespace,
):
    """Reject conversations that have already reached a terminal status."""
    conversation.status = terminal_status

    with pytest.raises(RuntimeError, match="cannot execute"):
        execution_service.execute_step(conversation_id)

    state_engine_factory.constructor.assert_not_called()
    repository_mocks.conversation_state.update.assert_not_called()
    repository_mocks.conversation_history.create.assert_not_called()


def test_execute_step_waiting_requires_waiting_record(
    execution_service: ConversationExecutionService,
    conversation: SimpleNamespace,
    conversation_id: UUID,
    repository_mocks: SimpleNamespace,
    state_engine_factory: SimpleNamespace,
):
    """Reject a WAITING conversation when its waiting record is missing."""
    conversation.status = ConversationStatus.WAITING
    repository_mocks.conversation_waiting_state.get.return_value = None

    with pytest.raises(RuntimeError, match="waiting-state record"):
        execution_service.execute_step(conversation_id)

    repository_mocks.conversation_waiting_state.get.assert_called_once_with(
        conversation_id
    )
    repository_mocks.conversation_waiting_state.create.assert_not_called()
    state_engine_factory.constructor.assert_not_called()
    repository_mocks.conversation_state.update.assert_not_called()


# ---------------------------------------------------------------------------
# get_execution_history tests
# ---------------------------------------------------------------------------

def test_get_execution_history(
    execution_service: ConversationExecutionService,
    conversation_id: UUID,
    repository_mocks: SimpleNamespace,
    session_factory: MagicMock,
):
    """Map history model records to dictionaries and forward pagination."""
    history_id = uuid4()
    source_history_id = uuid4()
    created_at = datetime.now(timezone.utc)
    started_at = datetime.now(timezone.utc)
    completed_at = datetime.now(timezone.utc)

    record = SimpleNamespace(
        id=history_id,
        sequence_no=7,
        event_type="STATE_EXECUTION",
        origin="EXECUTED",
        status=ExecutionResult.SUCCESS.value,
        state_id=INITIAL_STATE_ID,
        source_history_id=source_history_id,
        context_before={"step": 1},
        context_after={"step": 2},
        result={"processed": True},
        next_state_id=NEXT_STATE_ID,
        event_data={"metadata": "value"},
        started_at=started_at,
        completed_at=completed_at,
        created_at=created_at,
    )
    repository_mocks.conversation_history.get_all.return_value = [record]

    result = execution_service.get_execution_history(
        conversation_id=conversation_id,
        limit=10,
        offset=5,
    )

    repository_mocks.conversation_history.get_all.assert_called_once_with(
        conversation_id=conversation_id,
        limit=10,
        offset=5,
    )
    assert result == [
        {
            "id": str(history_id),
            "sequence_no": 7,
            "event_type": "STATE_EXECUTION",
            "origin": "EXECUTED",
            "status": ExecutionResult.SUCCESS.value,
            "state_id": INITIAL_STATE_ID,
            "source_history_id": str(source_history_id),
            "context_before": {"step": 1},
            "context_after": {"step": 2},
            "result": {"processed": True},
            "next_state_id": NEXT_STATE_ID,
            "event_data": {"metadata": "value"},
            "started_at": started_at,
            "completed_at": completed_at,
            "created_at": created_at,
        }
    ]
    session_factory.assert_called_once_with()

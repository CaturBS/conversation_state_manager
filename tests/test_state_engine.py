"""Unit tests for the conversation StateEngine.

The tests exercise the StateEngine outcome contract using small in-memory
state and registry test doubles. No database or external service is required.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest

from conversation_state_manager.engine.execution_context import ExecutionContext
from conversation_state_manager.engine.state_engine import StateEngine
from conversation_state_manager.enums.conversation_status import ConversationStatus
from conversation_state_manager.enums.execution_result import ExecutionResult


# ---------------------------------------------------------------------------
# Test state IDs
# ---------------------------------------------------------------------------

TRANSITION_STATE_ID = "transition_state"
TERMINAL_STATE_ID = "terminal_state"
SUSPENDING_STATE_ID = "suspending_state"
FAILED_STATE_ID = "failed_state"
INVALID_NEXT_STATE_ID = "invalid_next_state"
UNREGISTERED_STATE_ID = "unregistered_state"


# ---------------------------------------------------------------------------
# Test doubles
# ---------------------------------------------------------------------------

class _TestStateRegistry:
    """Minimal in-memory registry implementing the StateEngine interface."""

    def __init__(self, states: dict[str, type]):
        """Initialize the registry with state classes.

        :param states: Mapping of state IDs to concrete state classes.
        :type states: dict[str, type]
        """
        self._states = states

    def exists(self, state_id: str) -> bool:
        """Return whether a state ID is registered.

        :param state_id: State identifier to look up.
        :type state_id: str
        :returns: Whether the state is registered.
        :rtype: bool
        """
        return state_id in self._states

    def get(self, state_id: str) -> type:
        """Return the state class registered for the given ID.

        :param state_id: State identifier to look up.
        :type state_id: str
        :returns: Registered state class.
        :rtype: type
        :raises KeyError: If the state ID is not registered.
        """
        return self._states[state_id]


class _DummyState:
    """Reusable state test double with a configurable outcome."""

    state_id = "dummy_state"
    outcome_status = ExecutionResult.SUCCESS
    next_state_id: str | None = None
    execution_result: Any = "dummy-result"

    def _record_event(
        self,
        execution_context: ExecutionContext,
        event: str,
    ) -> None:
        """Append a lifecycle event to the execution context.

        :param execution_context: Context shared with the StateEngine.
        :type execution_context: ExecutionContext
        :param event: Lifecycle method name being recorded.
        :type event: str
        :returns: None
        :rtype: None
        """
        execution_context.context.setdefault("events", []).append(
            f"{self.state_id}.{event}"
        )

    def on_enter(self, execution_context: ExecutionContext) -> None:
        """Record entry into the state."""
        self._record_event(execution_context, "on_enter")

    def validate(self, execution_context: ExecutionContext) -> bool:
        """Record validation and allow the state to execute."""
        self._record_event(execution_context, "validate")
        return True

    def execute(self, execution_context: ExecutionContext) -> Any:
        """Record execution and return the configured result."""
        self._record_event(execution_context, "execute")
        return self.execution_result

    def next(self, execution_context: ExecutionContext, result: Any) -> dict:
        """Record outcome determination and return the configured outcome."""
        self._record_event(execution_context, "next")
        return {
            "status": self.outcome_status,
            "next_state": self.next_state_id,
        }

    def on_exit(self, execution_context: ExecutionContext) -> None:
        """Record exit from the state."""
        self._record_event(execution_context, "on_exit")

    def on_error(
        self,
        execution_context: ExecutionContext,
        error: Exception,
    ) -> None:
        """Record invocation of the error hook."""
        self._record_event(execution_context, "on_error")


class TransitionState(_DummyState):
    """Dummy state that transitions to the terminal state."""

    state_id = TRANSITION_STATE_ID
    outcome_status = ExecutionResult.SUCCESS
    next_state_id = TERMINAL_STATE_ID


class TerminalState(_DummyState):
    """Dummy state that completes the conversation."""

    state_id = TERMINAL_STATE_ID
    outcome_status = ExecutionResult.SUCCESS
    next_state_id = None


class SuspendingState(_DummyState):
    """Dummy state that suspends and waits for further input."""

    state_id = SUSPENDING_STATE_ID
    outcome_status = ExecutionResult.SUSPEND
    next_state_id = None


class FailedState(_DummyState):
    """Dummy state that explicitly returns a FAILED outcome."""

    state_id = FAILED_STATE_ID
    outcome_status = ExecutionResult.FAILED
    next_state_id = None


class InvalidNextState(_DummyState):
    """Dummy state that points to an unregistered next state."""

    state_id = INVALID_NEXT_STATE_ID
    outcome_status = ExecutionResult.SUCCESS
    next_state_id = UNREGISTERED_STATE_ID


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def conversation_id() -> UUID:
    """Provide a conversation ID for one test case."""
    return uuid4()


@pytest.fixture
def request_id() -> UUID:
    """Provide a request ID for one test case."""
    return uuid4()


@pytest.fixture
def reply_stream_id() -> UUID:
    """Provide a reply-stream ID for one test case."""
    return uuid4()


@pytest.fixture
def execution_context(
    conversation_id: UUID,
    request_id: UUID,
    reply_stream_id: UUID,
) -> ExecutionContext:
    """Build the execution context used by the StateEngine tests.

    :param conversation_id: ID identifying the test conversation.
    :type conversation_id: UUID
    :param request_id: ID identifying the execution request.
    :type request_id: UUID
    :param reply_stream_id: ID identifying the reply stream.
    :type reply_stream_id: UUID
    :returns: Initialized execution context with empty service and repository
        mappings and an event log in its context dictionary.
    :rtype: ExecutionContext
    """
    return ExecutionContext(
        conversation_id=conversation_id,
        context={"events": []},
        request_id=request_id,
        reply_stream_id=reply_stream_id,
        services={},
        repositories={},
    )


@pytest.fixture
def state_registry() -> _TestStateRegistry:
    """Build an in-memory registry containing all dummy test states."""
    return _TestStateRegistry(
        {
            TransitionState.state_id: TransitionState,
            TerminalState.state_id: TerminalState,
            SuspendingState.state_id: SuspendingState,
            FailedState.state_id: FailedState,
            InvalidNextState.state_id: InvalidNextState,
        }
    )


@pytest.fixture
def state_engine_factory(state_registry, execution_context):
    """Return a factory for engines using the shared test fixtures.

    :returns: Callable accepting an initial state ID and returning a
        configured StateEngine.
    """

    def _create_engine(initial_state_id: str = TRANSITION_STATE_ID) -> StateEngine:
        return StateEngine(
            registry=state_registry,
            execution_context=execution_context,
            initial_state_id=initial_state_id,
        )

    return _create_engine


# ---------------------------------------------------------------------------
# Test cases
# ---------------------------------------------------------------------------

def test_success_with_next_state(state_engine_factory, execution_context):
    """Verify SUCCESS moves the engine to the registered next state.

    The engine should execute only the current state in one ``step`` call.
    It should update ``current_state_id`` to the next state and remain in
    ``ConversationStatus.RUNNING`` so the next state can execute afterward.

    :param state_engine_factory: Factory that creates a configured StateEngine.
    :param execution_context: Shared execution context containing the event log.
    """
    state_engine = state_engine_factory(TRANSITION_STATE_ID)
    expected_next_state_id = TERMINAL_STATE_ID

    execution_record = state_engine.step()

    assert execution_record["state_id"] == TRANSITION_STATE_ID
    assert execution_record["status"] == ExecutionResult.SUCCESS.value
    assert execution_record["result"] == "dummy-result"
    assert execution_record["next_state_id"] == expected_next_state_id
    assert execution_record["error"] is None

    assert state_engine.current_state_id == expected_next_state_id
    assert state_engine.status is ConversationStatus.RUNNING
    assert state_engine.get_current_state() is TerminalState

    assert execution_context.context["events"] == [
        f"{TRANSITION_STATE_ID}.on_enter",
        f"{TRANSITION_STATE_ID}.validate",
        f"{TRANSITION_STATE_ID}.execute",
        f"{TRANSITION_STATE_ID}.next",
        f"{TRANSITION_STATE_ID}.on_exit",
    ]
    assert state_engine.execution_history == [execution_record]


def test_success_without_next_state(state_engine_factory, execution_context):
    """Verify SUCCESS without a next state completes the conversation.

    :param state_engine_factory: Factory that creates a configured StateEngine.
    :param execution_context: Shared execution context containing the event log.
    """
    state_engine = state_engine_factory(TERMINAL_STATE_ID)

    execution_record = state_engine.step()

    assert execution_record["state_id"] == TERMINAL_STATE_ID
    assert execution_record["status"] == ExecutionResult.SUCCESS.value
    assert execution_record["result"] == "dummy-result"
    assert execution_record["next_state_id"] is None
    assert execution_record["error"] is None

    assert state_engine.current_state_id is None
    assert state_engine.status is ConversationStatus.COMPLETED
    assert state_engine.get_current_state() is None

    assert execution_context.context["events"] == [
        f"{TERMINAL_STATE_ID}.on_enter",
        f"{TERMINAL_STATE_ID}.validate",
        f"{TERMINAL_STATE_ID}.execute",
        f"{TERMINAL_STATE_ID}.next",
        f"{TERMINAL_STATE_ID}.on_exit",
    ]
    assert state_engine.execution_history == [execution_record]


def test_suspend_waits_without_changing_current_state(
    state_engine_factory,
    execution_context,
):
    """Verify SUSPEND retains the current state and marks it WAITING.

    The state cycle should still call ``on_exit`` after ``next`` returns
    SUSPEND. The engine must not transition to another state.

    :param state_engine_factory: Factory that creates a configured StateEngine.
    :param execution_context: Shared execution context containing the event log.
    """
    state_engine = state_engine_factory(SUSPENDING_STATE_ID)

    execution_record = state_engine.step()

    assert execution_record["state_id"] == SUSPENDING_STATE_ID
    assert execution_record["status"] == ExecutionResult.SUSPEND.value
    assert execution_record["result"] == "dummy-result"
    assert execution_record["next_state_id"] is None
    assert execution_record["error"] is None

    assert state_engine.current_state_id == SUSPENDING_STATE_ID
    assert state_engine.status is ConversationStatus.WAITING
    assert state_engine.get_current_state() is SuspendingState

    assert execution_context.context["events"] == [
        f"{SUSPENDING_STATE_ID}.on_enter",
        f"{SUSPENDING_STATE_ID}.validate",
        f"{SUSPENDING_STATE_ID}.execute",
        f"{SUSPENDING_STATE_ID}.next",
        f"{SUSPENDING_STATE_ID}.on_exit",
    ]
    assert state_engine.execution_history == [execution_record]


def test_failed_outcome_marks_engine_failed(
    state_engine_factory,
    execution_context,
):
    """Verify an explicit FAILED outcome stops the engine and raises.

    The state lifecycle should call ``on_exit`` after determining the outcome,
    then call ``on_error`` when the engine turns FAILED into an exception.

    :param state_engine_factory: Factory that creates a configured StateEngine.
    :param execution_context: Shared execution context containing the event log.
    """
    state_engine = state_engine_factory(FAILED_STATE_ID)

    with pytest.raises(RuntimeError, match="reported FAILED"):
        state_engine.step()

    assert state_engine.current_state_id == FAILED_STATE_ID
    assert state_engine.status is ConversationStatus.FAILED
    assert len(state_engine.execution_history) == 1

    execution_record = state_engine.execution_history[0]
    assert execution_record["state_id"] == FAILED_STATE_ID
    assert execution_record["status"] == ExecutionResult.FAILED.value
    assert execution_record["result"] == "dummy-result"
    assert execution_record["next_state_id"] is None
    assert "reported FAILED" in execution_record["error"]

    assert execution_context.context["events"] == [
        f"{FAILED_STATE_ID}.on_enter",
        f"{FAILED_STATE_ID}.validate",
        f"{FAILED_STATE_ID}.execute",
        f"{FAILED_STATE_ID}.next",
        f"{FAILED_STATE_ID}.on_exit",
        f"{FAILED_STATE_ID}.on_error",
    ]


def test_unregistered_next_state_is_rejected(
    state_engine_factory,
    execution_context,
):
    """Verify a transition to an unregistered state is treated as failure.

    Because the next-state ID is invalid, ``on_exit`` should not run. The
    engine should call ``on_error``, preserve the current state ID, and raise.

    :param state_engine_factory: Factory that creates a configured StateEngine.
    :param execution_context: Shared execution context containing the event log.
    """
    state_engine = state_engine_factory(INVALID_NEXT_STATE_ID)

    with pytest.raises(ValueError, match="not registered"):
        state_engine.step()

    assert state_engine.current_state_id == INVALID_NEXT_STATE_ID
    assert state_engine.status is ConversationStatus.FAILED
    assert len(state_engine.execution_history) == 1

    execution_record = state_engine.execution_history[0]
    assert execution_record["state_id"] == INVALID_NEXT_STATE_ID
    assert execution_record["status"] == ExecutionResult.FAILED.value
    assert execution_record["result"] == "dummy-result"
    assert execution_record["next_state_id"] is None
    assert UNREGISTERED_STATE_ID in execution_record["error"]

    assert execution_context.context["events"] == [
        f"{INVALID_NEXT_STATE_ID}.on_enter",
        f"{INVALID_NEXT_STATE_ID}.validate",
        f"{INVALID_NEXT_STATE_ID}.execute",
        f"{INVALID_NEXT_STATE_ID}.next",
        f"{INVALID_NEXT_STATE_ID}.on_error",
    ]
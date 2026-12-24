"""Unit tests for the BaseState contract and default lifecycle hooks."""

from uuid import uuid4

import pytest

from conversation_state_manager.engine.execution_context import ExecutionContext
from conversation_state_manager.enums.execution_result import ExecutionResult
from conversation_state_manager.states.base import BaseState


class _MissingExecuteState(BaseState):
    """Concrete state intentionally missing the execute implementation."""

    def next(self, execution_context, result):
        return {
            "status": ExecutionResult.SUCCESS,
            "next_state": None,
        }


class _MissingNextState(BaseState):
    """Concrete state intentionally missing the next implementation."""

    def execute(self, execution_context):
        return None


class _MinimalConcreteState(BaseState):
    """Minimal concrete state implementing the required abstract methods."""

    state_id = "minimal_concrete_state"
    name = "Minimal Concrete State"
    description = "A minimal state used to test the BaseState contract."

    def execute(self, execution_context):
        return "execution-result"

    def next(self, execution_context, result):
        return {
            "status": ExecutionResult.SUCCESS,
            "next_state": None,
        }


@pytest.fixture

def execution_context():
    """Create a minimal execution context for BaseState method calls.

    :returns: An execution context with an empty conversation context.
    :rtype: ExecutionContext
    """
    return ExecutionContext(
        conversation_id=uuid4(),
        context={},
    )


def test_base_state_requires_execute_and_next_methods():
    """Verify that both abstract methods are required by BaseState.

    :raises TypeError: If either incomplete concrete state is instantiated.
    """
    with pytest.raises(TypeError, match="execute"):
        _MissingExecuteState()

    with pytest.raises(TypeError, match="next"):
        _MissingNextState()


def test_base_state_default_lifecycle_hooks(execution_context):
    """Verify a minimal concrete state inherits usable default hooks.

    The default validator allows execution, while the optional lifecycle
    hooks complete without requiring an implementation in the concrete state.

    :param execution_context: Context passed to the BaseState methods.
    :type execution_context: ExecutionContext
    """
    state = _MinimalConcreteState()

    assert state.validate(execution_context) is True
    assert state.on_enter(execution_context) is None
    assert state.execute(execution_context) == "execution-result"
    assert state.next(execution_context, "execution-result") == {
        "status": ExecutionResult.SUCCESS,
        "next_state": None,
    }
    assert state.on_exit(execution_context) is None
    assert state.on_error(
        execution_context,
        RuntimeError("test error"),
    ) is None

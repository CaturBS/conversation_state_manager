from abc import ABC, abstractmethod
from typing import Any, ClassVar, TypedDict

from conversation_state_manager.engine.execution_context import ExecutionContext
from conversation_state_manager.enums.execution_result import ExecutionResult


class StateOutcome(TypedDict):
    """Describe the outcome returned by a state's ``next`` method.

    :ivar status: Result of the state execution.
    :vartype status: ExecutionResult
    :ivar next_state: Identifier of the next state. Must be ``None`` when
        the result is ``SUSPEND`` or ``FAILED``.
    :vartype next_state: str | None
    """

    status: ExecutionResult
    next_state: str | None


class BaseState(ABC):
    """Base class for all conversation states.

    Concrete states must implement :meth:`execute` and :meth:`next`.
    Lifecycle hooks may be overridden when a state needs initialization,
    validation, cleanup, or error-specific behavior.

    State instances are single-use: the engine creates a state with no
    arguments (``state_class()``), runs
    ``on_enter -> validate -> execute -> next -> on_exit`` once, then
    discards the instance. A state must therefore never keep durable
    data in ``self`` -- what must survive a step lives in the
    database (``ConversationState.context``, ``ConversationWaitingState``)
    or is re-loaded on the next step.

    Data exchange between states goes through ``ExecutionContext``:

    * ``current_message`` is read from
      ``execution_context.current_message`` -- a plain dict, or ``None``
      when no message has been loaded for this run. It is stored
      separately from ``context`` and is never persisted as part of it.
      It is filled in by ``AcceptMessageState`` and read by the states
      after it.
    * ``context`` (the conversation's durable memory) is changed with
      the helpers on ``ExecutionContext`` -- ``set_context_value``,
      ``delete_context_value``, ``remove_context_list_value`` -- using
      dot-separated paths such as ``"filled_slots.location"``. Each
      state first translates its own micro-service's response format,
      then applies the result with those helpers, in memory only.
      The execution service persists ``context`` after the step.
    """

    # State metadata. Concrete states should define these on their own class.
    state_id: ClassVar[str]
    name: ClassVar[str]
    description: ClassVar[str]

    # Mark the conversation's initial state (for example
    # ``AcceptMessageState``). At most one registered state should set
    # this to ``True``; the registry/coordinator use it to find the
    # initial state without hardcoding its ID.
    is_initial: ClassVar[bool] = False

    # Visualization metadata. Override these in a concrete state rather than
    # mutating the inherited lists.
    possible_next_states: ClassVar[list[str]] = []
    # Pengelompokan subsistem untuk bagan viewer: parent adalah
    # subsistem induk (kotak besar di belakang anggotanya),
    # is_interface menandai pintu keluar-masuk subsistem, dan
    # interface_to menyebut subsistem tujuan gateway keluar.
    # Murni metadata visualisasi; engine tidak memakainya.
    parent: ClassVar[str | None] = None
    is_interface: ClassVar[bool] = False
    interface_to: ClassVar[str | None] = None
    context_operations: ClassVar[list[dict[str, Any]]] = []

    def __init__(self) -> None:
        """Create a state instance.

        The engine always instantiates states with no arguments, so a
        concrete state must not require ``__init__`` arguments. See
        the class docstring: instances are discarded after one step,
        so keep nothing durable in ``self``.
        """
        pass

    @abstractmethod
    def execute(self, execution_context: ExecutionContext) -> None:
        """Execute the action performed by this state.

        Returns nothing. Keep anything :meth:`next` needs in an
        instance variable.
        """
        raise NotImplementedError

    @abstractmethod
    def next(
        self,
        execution_context: ExecutionContext,
    ) -> StateOutcome:
        """Determine the outcome of this state and its next transition.

        Return a mapping containing ``status`` and ``next_state``. Use
        ``ExecutionResult.SUCCESS`` to continue or complete, and
        ``ExecutionResult.SUSPEND`` to wait for further input. For ``SUSPEND``
        and ``FAILED``, ``next_state`` must be ``None``. A ``FAILED`` outcome
        is treated by the engine as a failed execution and stops the V1 flow.

        :param execution_context: Runtime context for the current conversation.
        :type execution_context: ExecutionContext
        :returns: Outcome containing the execution status and next state ID.
        :rtype: StateOutcome
        :raises ValueError: If the returned outcome is invalid.
        """
        raise NotImplementedError

    def validate(self, execution_context: ExecutionContext) -> bool:
        """Validate whether this state can execute.

        Return ``False`` to reject execution. Return ``True`` to allow it.
        The default implementation allows execution.

        :param execution_context: Runtime context for the current conversation.
        :type execution_context: ExecutionContext
        :returns: Whether the state is valid for execution.
        :rtype: bool
        """
        return True

    def on_enter(self, execution_context: ExecutionContext) -> None:
        """Run initialization logic when this state becomes active.

        A state resuming from ``WAITING`` can read its
        ``ConversationWaitingState`` record here, restore its message cursor
        into the new state instance, and then delete the waiting record.

        :param execution_context: Runtime context containing the step
            session and conversation data.
        :type execution_context: ExecutionContext
        :returns: None
        :rtype: None
        """
        pass

    def on_exit(self, execution_context: ExecutionContext) -> None:
        """Run cleanup logic after the state has determined its outcome.

        The engine calls this hook after ``next`` returns an outcome,
        including ``SUCCESS``, ``SUSPEND``, and an explicit ``FAILED`` result.
        It is not called when an earlier lifecycle operation raises an error.

        :param execution_context: Runtime context for the current conversation.
        :type execution_context: ExecutionContext
        :returns: None
        :rtype: None
        """
        pass

    def on_error(
        self,
        execution_context: ExecutionContext,
        error: Exception,
    ) -> None:
        """Handle an exception raised while this state is being executed.

        Exceptions raised by this hook are ignored by the engine so the
        original execution error remains the reported failure.

        :param execution_context: Runtime context for the current conversation.
        :type execution_context: ExecutionContext
        :param error: Original exception raised during state execution.
        :type error: Exception
        :returns: None
        :rtype: None
        """
        pass
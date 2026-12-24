from conversation_state_manager.engine.execution_context import ExecutionContext
from conversation_state_manager.engine.state_registry import StateRegistry
from conversation_state_manager.enums.conversation_status import ConversationStatus
from conversation_state_manager.enums.execution_result import ExecutionResult


class StateEngine:
    """Execute conversation states and manage their transitions."""

    def __init__(
        self,
        registry: StateRegistry,
        execution_context: ExecutionContext,
        initial_state_id: str,
    ):
        if not registry.exists(initial_state_id):
            raise ValueError(
                f"Initial state '{initial_state_id}' is not registered."
            )

        self.registry = registry
        self.execution_context = execution_context

        self.initial_state_id = initial_state_id
        self.current_state_id = initial_state_id

        # The engine starts when it is created for an execution request.
        self.status = ConversationStatus.RUNNING
        self.execution_history = []

    def _execute_step(self):
        """Execute the current state once and apply its declared outcome."""
        if self.current_state_id is None:
            raise RuntimeError("Cannot execute a state: no current state is set.")

        state_id = self.current_state_id
        state_class = self.registry.get(state_id)
        state = state_class()

        record = {
            "state_id": state_id,
            "status": None,
            "result": None,
            "next_state_id": None,
            "error": None,
        }

        try:
            state.on_enter(self.execution_context)

            validation_result = state.validate(self.execution_context)
            if validation_result is False:
                raise RuntimeError(
                    f"Validation failed for state '{state_id}'."
                )

            state.execute(self.execution_context)

            outcome = state.next(self.execution_context)
            if not isinstance(outcome, dict):
                raise TypeError(
                    f"State '{state_id}' next() must return a dict."
                )

            if "status" not in outcome or "next_state" not in outcome:
                raise ValueError(
                    f"State '{state_id}' next() must return both "
                    "'status' and 'next_state'."
                )

            try:
                execution_result = ExecutionResult(outcome["status"])
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"State '{state_id}' returned an invalid execution status: "
                    f"{outcome['status']!r}."
                ) from error

            next_state_id = outcome["next_state"]

            if execution_result is ExecutionResult.SUCCESS:
                if next_state_id is not None:
                    if not isinstance(next_state_id, str):
                        raise TypeError(
                            f"Next state for '{state_id}' must be a string "
                            "or None."
                        )
                    if not self.registry.exists(next_state_id):
                        raise ValueError(
                            f"Next state '{next_state_id}' is not registered."
                        )
            elif next_state_id is not None:
                raise ValueError(
                    f"State '{state_id}' must return next_state=None "
                    f"when its execution result is {execution_result.value}."
                )

            # The state cycle ends after its outcome has been determined,
            # including when the outcome is SUSPEND or FAILED.
            state.on_exit(self.execution_context)

            record["status"] = execution_result.value
            record["next_state_id"] = next_state_id

            if execution_result is ExecutionResult.SUCCESS:
                self.current_state_id = next_state_id
                self.status = (
                    ConversationStatus.COMPLETED
                    if next_state_id is None
                    else ConversationStatus.RUNNING
                )
            elif execution_result is ExecutionResult.SUSPEND:
                # Keep the current state so it can resume after new input.
                self.status = ConversationStatus.WAITING
            else:  # ExecutionResult.FAILED
                # Use the existing exception path so the service can roll back
                # partial context changes and persist the failed execution.
                raise RuntimeError(
                    f"State '{state_id}' reported {ExecutionResult.FAILED.value}."
                )

            self.execution_history.append(record)
            return record

        except Exception as error:
            record["status"] = ExecutionResult.FAILED.value
            record["error"] = str(error)

            try:
                state.on_error(self.execution_context, error)
            except Exception:
                # Preserve the original execution error.
                pass

            self.execution_history.append(record)
            self.status = ConversationStatus.FAILED
            raise

    def step(self):
        """Execute exactly one state."""
        if self.status in (
            ConversationStatus.WAITING,
            ConversationStatus.COMPLETED,
            ConversationStatus.FAILED,
        ):
            raise RuntimeError(
                f"Cannot execute step. Engine status: {self.status.value}"
            )

        return self._execute_step()

    def play(self, max_steps: int = 100):
        """Execute states until completion, waiting, failure, or max_steps."""
        if self.status in (
            ConversationStatus.WAITING,
            ConversationStatus.COMPLETED,
            ConversationStatus.FAILED,
        ):
            raise RuntimeError(
                f"Cannot play. Engine status: {self.status.value}"
            )

        executed_steps = 0

        while self.status is ConversationStatus.RUNNING:
            if executed_steps >= max_steps:
                # No PAUSED lifecycle status exists in ConversationStatus.
                # The conversation remains RUNNING and can continue later.
                break

            self._execute_step()
            executed_steps += 1

        return self.execution_history

    def get_current_state(self):
        """Return the current state definition, if one remains."""
        if self.current_state_id is None:
            return None

        return self.registry.get(self.current_state_id)

    def get_execution_history(self):
        return self.execution_history

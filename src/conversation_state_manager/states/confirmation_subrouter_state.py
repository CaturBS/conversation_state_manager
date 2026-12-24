"""Sub-router konfirmasi: CONFIRM / REJECT.

State tujuannya (task_execute, reject_handler) belum dibuat,
jadi sementara semua ke router_reply. Tidak mengubah context.
"""

from typing import Any, ClassVar

from conversation_state_manager.engine.execution_context import (
    ExecutionContext,
)
from conversation_state_manager.enums.execution_result import (
    ExecutionResult,
)
from conversation_state_manager.states.base import BaseState, StateOutcome


class ConfirmationSubrouterState(BaseState):
    state_id: ClassVar[str] = "confirmation_subrouter"
    name: ClassVar[str] = "Confirmation Sub-router"
    description: ClassVar[str] = "Route CONFIRM and REJECT actions."
    possible_next_states: ClassVar[list[str]] = [
        "task_execute",
        "reject_handler",
        "router_reply",
    ]
    parent: ClassVar[str | None] = "routing"
    is_interface: ClassVar[bool] = True
    interface_to: ClassVar[str | None] = "task_execution"

    def execute(self, execution_context: ExecutionContext) -> None:
        context = execution_context.context or {}
        action = (context.get("dialogue_act") or {}).get("action")
        if action == "CONFIRM":
            self._destination = "task_execute"
        elif action == "REJECT":
            self._destination = "reject_handler"
        else:
            self._destination = "router_reply"

    def next(self, execution_context) -> StateOutcome:
        return {
            "status": ExecutionResult.SUCCESS,
            "next_state": self._destination,
        }

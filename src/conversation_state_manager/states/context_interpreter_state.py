"""State context_interpreter: satu state, satu panggilan REST API."""

from typing import Any, ClassVar

from conversation_state_manager.engine.execution_context import (
    ExecutionContext,
)
from conversation_state_manager.enums.execution_result import (
    ExecutionResult,
)
from conversation_state_manager.states import helpers
from conversation_state_manager.states.base import BaseState, StateOutcome
from conversation_state_manager.states.clients import context_interpreter


class ContextInterpreterState(BaseState):
    state_id: ClassVar[str] = "context_interpreter"
    name: ClassVar[str] = "Context Interpreter"
    description: ClassVar[str] = (
        "Rule-based interpretation of the current message."
    )
    possible_next_states: ClassVar[list[str]] = ["intent_classification"]
    parent: ClassVar[str | None] = "interpretation"

    def execute(self, execution_context: ExecutionContext) -> None:
        payload = helpers.build_payload(execution_context)
        try:
            result = context_interpreter.interpret(payload)
        except Exception as exc:
            # Context interpreter hanya bukti pendukung; errornya
            # tidak boleh mematikan conversation (FAILED terminal).
            # Lanjut dengan interpretasi kosong, catat errornya.
            result = {
                "method": "RULE",
                "evidence": [],
                "candidates": [],
                "dialog_acts": [],
                "detected_patterns": [],
                "interpretation_status": None,
                "error": str(exc),
            }
        execution_context.set_context_value("rule_interpretation", result)

    def next(
        self,
        execution_context: ExecutionContext,
    ) -> StateOutcome:
        return {
            "status": ExecutionResult.SUCCESS,
            "next_state": "intent_classification",
        }

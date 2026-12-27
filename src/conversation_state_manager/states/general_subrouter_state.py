"""Sub-router umum: sapaan, di luar cakupan, tidak jelas, batal.

State tujuannya (smalltalk_reply, out_of_scope_reply,
clarify_intent, cancel_handler) belum dibuat, jadi sementara
semua ke general_reply_demo. Tidak mengubah context.
"""

from typing import Any, ClassVar

from conversation_state_manager.engine.execution_context import (
    ExecutionContext,
)
from conversation_state_manager.enums.execution_result import (
    ExecutionResult,
)
from conversation_state_manager.states.base import BaseState, StateOutcome


class GeneralSubrouterState(BaseState):
    state_id: ClassVar[str] = "general_subrouter"
    name: ClassVar[str] = "General Sub-router"
    description: ClassVar[str] = (
        "Route greeting, out-of-scope, unclear and cancel actions."
    )
    possible_next_states: ClassVar[list[str]] = [
        "general_reply_demo",
        "dictionary_rescue",
    ]
    parent: ClassVar[str | None] = "routing"
    is_interface: ClassVar[bool] = True
    interface_to: ClassVar[str | None] = "reply"

    def execute(self, execution_context: ExecutionContext) -> None:
        context = execution_context.context or {}
        action = (context.get("dialogue_act") or {}).get("action")
        # Semua action jalur umum dijawab template demo dulu.
        # Nanti: GREETING -> smalltalk_reply,
        # OUT_OF_SCOPE -> out_of_scope_reply,
        # UNCLEAR -> clarify_intent,
        # CANCEL_REQUEST -> cancel_handler.
        status = (context.get("interpretation") or {}).get(
            "status"
        )
        if (
            action == "UNCLEAR"
            and status == "NEEDS_CLARIFICATION"
            and not context.get("active_intent")
        ):
            # Classifier ragu dan belum ada tugas: coba jalur
            # penyelamat kamus sebelum fallback demo.
            self._tujuan = "dictionary_rescue"
        else:
            self._tujuan = "general_reply_demo"

    def next(self, execution_context) -> StateOutcome:
        return {
            "status": ExecutionResult.SUCCESS,
            "next_state": self._tujuan,
        }

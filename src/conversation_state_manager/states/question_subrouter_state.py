"""Sub-router pertanyaan: ASK_KNOWLEDGE / ASK_STATUS.

State tujuannya (knowledge_answer, status_answer) belum dibuat,
jadi sementara ke router_reply, kecuali status permohonan yang
nomornya belum ada: itu butuh slot dulu, ke slot_extractor.
Tidak mengubah context.
"""

from typing import Any, ClassVar

from conversation_state_manager.engine.execution_context import (
    ExecutionContext,
)
from conversation_state_manager.enums.execution_result import (
    ExecutionResult,
)
from conversation_state_manager.states.base import BaseState, StateOutcome


class QuestionSubrouterState(BaseState):
    state_id: ClassVar[str] = "question_subrouter"
    name: ClassVar[str] = "Question Sub-router"
    description: ClassVar[str] = "Route question actions by intent."
    possible_next_states: ClassVar[list[str]] = [
        "slot_dictionary",
        "router_reply",
    ]
    parent: ClassVar[str | None] = "routing"
    is_interface: ClassVar[bool] = True
    interface_to: ClassVar[str | None] = "knowledge"

    def execute(self, execution_context: ExecutionContext) -> None:
        context = execution_context.context or {}
        action = (context.get("dialogue_act") or {}).get("action")
        intent = context.get("active_intent")
        filled = context.get("filled_slots") or {}

        if (
            action == "ASK_STATUS"
            and intent == "CASE_STATUS"
            and "application_number" not in filled
        ) or (
            intent == "REQUIREMENTS_INFO"
            and "activity_type" not in filled
        ):
            tujuan = "slot_dictionary"
        else:
            # knowledge_answer / status_answer belum ada.
            tujuan = "router_reply"
        self._tujuan = tujuan

    def next(self, execution_context) -> StateOutcome:
        return {
            "status": ExecutionResult.SUCCESS,
            "next_state": self._tujuan,
        }

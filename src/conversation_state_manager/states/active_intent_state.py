"""State active_intent: memutuskan intent tugas yang aktif.

Tanpa panggilan REST API. Berjalan sesudah dialogue_act, karena
keputusannya butuh action: jawaban kelengkapan slot ("di jalan
sekip") terbaca intent lain oleh classifier, tapi action-nya
ADD_INFORMATION -- user melanjutkan tugas yang sama, jadi
active_intent lama dipertahankan.
"""

from typing import ClassVar

from conversation_state_manager.engine.execution_context import (
    ExecutionContext,
)
from conversation_state_manager.enums.execution_result import (
    ExecutionResult,
)
from conversation_state_manager.states.base import BaseState, StateOutcome

# Intent yang bukan tugas: tidak pernah jadi active_intent.
NON_TASK_INTENTS = ("REQUIREMENTS_INFO", "SMALL_TALK", "OUT_OF_SCOPE")

# Action melanjutkan tugas yang sama: active_intent dipertahankan.
CONTINUING_ACTIONS = (
    "ADD_INFORMATION",
    "ANSWER_QUESTION",
    "CORRECT_INFORMATION",
)


class ActiveIntentState(BaseState):
    state_id: ClassVar[str] = "active_intent"
    name: ClassVar[str] = "Active Intent"
    description: ClassVar[str] = (
        "Decide the active task intent from intent and action."
    )
    possible_next_states: ClassVar[list[str]] = ["router"]
    parent: ClassVar[str | None] = "interpretation"
    is_interface: ClassVar[bool] = True
    interface_to: ClassVar[str | None] = "routing"

    def execute(self, execution_context: ExecutionContext) -> None:
        interpretation = execution_context.get_context_value(
            "interpretation", {}
        ) or {}
        dialogue_act = execution_context.get_context_value(
            "dialogue_act", {}
        ) or {}
        intent = interpretation.get("intent")
        action = dialogue_act.get("action")
        current = execution_context.get_context_value("active_intent")

        # Hanya intent tugas yang CLEAR yang boleh jadi aktif.
        if (
            interpretation.get("status") != "CLEAR"
            or intent in NON_TASK_INTENTS
            or not intent
        ):
            return

        if action == "NEW_REQUEST" or not current:
            execution_context.set_context_value("active_intent", intent)
            if current and intent != current:
                # Permintaan baru dengan intent tugas lain
                # membatalkan tugas lama, termasuk rangkuman
                # konfirmasi yang masih pending: slot lama
                # tidak boleh terbawa ke tugas baru.
                execution_context.set_context_value(
                    "filled_slots", {}
                )
                execution_context.set_context_value(
                    "missing_slots", []
                )
                execution_context.set_context_value(
                    "last_bot_question", None
                )
        # Action melanjutkan tugas dan action lain (GREETING,
        # CONFIRM, dan seterusnya): active_intent tidak disentuh.

    def next(
        self,
        execution_context: ExecutionContext,
    ) -> StateOutcome:
        return {
            "status": ExecutionResult.SUCCESS,
            "next_state": "router",
        }

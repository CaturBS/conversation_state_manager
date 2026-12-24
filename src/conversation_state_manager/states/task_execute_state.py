"""State task_execute: menjalankan tugas yang sudah dikonfirmasi.

Versi sederhana: belum memanggil service pemeriksaan sungguhan.
Mencatat tugas sebagai diterima di context (field bahasa Inggris),
membersihkan slot dan active_intent supaya percakapan berikutnya
mulai bersih, lalu menjawab user.
"""

from enum import Enum
from typing import ClassVar

from conversation_state_manager.engine.execution_context import (
    ExecutionContext,
)
from conversation_state_manager.enums.execution_result import (
    ExecutionResult,
)
from conversation_state_manager.states import helpers
from conversation_state_manager.states.base import BaseState, StateOutcome
from conversation_state_manager.states.task_confirm_state import (
    LABEL_INTENT,
    LABEL_SLOT,
)
from conversation_state_manager.states.slot_subrouter_state import (
    SLOT_WAJIB,
)


class TaskStatus(str, Enum):
    ACCEPTED = "ACCEPTED"


class TaskExecuteState(BaseState):
    state_id: ClassVar[str] = "task_execute"
    name: ClassVar[str] = "Task Execute"
    description: ClassVar[str] = "Execute the confirmed task."
    possible_next_states: ClassVar[list[str]] = ["accept_message"]
    parent: ClassVar[str | None] = "task_execution"
    is_interface: ClassVar[bool] = True

    def execute(self, execution_context: ExecutionContext) -> None:
        context = execution_context.context or {}
        intent = context.get("active_intent")
        filled_slots = context.get("filled_slots") or {}

        execution_context.set_context_value(
            "last_task",
            {
                "intent": intent,
                "slots": dict(filled_slots),
                "status": TaskStatus.ACCEPTED.value,
            },
        )
        # Tugas selesai diterima: bersihkan supaya permintaan
        # berikutnya tidak mewarisi slot lama.
        execution_context.set_context_value("filled_slots", {})
        execution_context.set_context_value("missing_slots", [])
        execution_context.set_context_value("active_intent", None)
        execution_context.set_context_value("last_bot_question", None)

        service_name = LABEL_INTENT.get(intent, "permintaan")
        detail_lines = [
            f"- {LABEL_SLOT.get(slot, slot)}: {filled_slots[slot]}"
            for slot in SLOT_WAJIB.get(intent, [])
            if slot in filled_slots
        ]
        reply_text = (
            f"Baik, {service_name} Anda sudah kami terima:\n"
            + "\n".join(detail_lines)
            + "\n\nPermintaan akan kami proses. "
            "Ada lagi yang bisa kami bantu?"
            + helpers.take_pending_question_note(
                execution_context
            )
        )
        helpers.send_reply(execution_context, reply_text)

    def next(
        self,
        execution_context: ExecutionContext,
    ) -> StateOutcome:
        return {
            "status": ExecutionResult.SUCCESS,
            "next_state": "accept_message",
        }

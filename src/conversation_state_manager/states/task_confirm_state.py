"""State task_confirm: merangkum slot dan meminta konfirmasi.

Tanpa panggilan REST API. Mengisi last_bot_question bertipe
confirmation supaya jawaban user berikutnya terbaca CONFIRM
atau REJECT oleh dialogue act.
"""

from typing import ClassVar

from conversation_state_manager.engine.execution_context import (
    ExecutionContext,
)
from conversation_state_manager.enums.execution_result import (
    ExecutionResult,
)
from conversation_state_manager.states import helpers
from conversation_state_manager.states.base import BaseState, StateOutcome
from conversation_state_manager.states.slot_subrouter_state import (
    SLOT_WAJIB,
)

LABEL_SLOT = {
    "location": "Lokasi",
    "activity_type": "Kegiatan",
    "road_name": "Nama jalan",
    "application_number": "Nomor permohonan",
}

LABEL_INTENT = {
    "LAND_USE_CHECK": "pemeriksaan penggunaan lahan",
    "ZONE_INFO": "informasi zona",
    "ROAD_CLASS_CHECK": "pemeriksaan kelas jalan",
    "CASE_STATUS": "status permohonan",
}


class TaskConfirmState(BaseState):
    state_id: ClassVar[str] = "task_confirm"
    name: ClassVar[str] = "Task Confirm"
    description: ClassVar[str] = (
        "Summarize the filled slots and ask for confirmation."
    )
    possible_next_states: ClassVar[list[str]] = ["accept_message"]
    parent: ClassVar[str | None] = "slot_filling"
    is_interface: ClassVar[bool] = True
    interface_to: ClassVar[str | None] = "task_execution"

    def execute(self, execution_context: ExecutionContext) -> None:
        context = execution_context.context or {}
        intent = context.get("active_intent")
        filled = context.get("filled_slots") or {}
        baris = [
            f"- {LABEL_SLOT.get(slot, slot)}: {filled[slot]}"
            for slot in SLOT_WAJIB.get(intent, [])
            if slot in filled
        ]
        layanan = LABEL_INTENT.get(intent, "permintaan")
        pertanyaan = (
            f"Baik, saya rangkum untuk {layanan}:\n"
            + "\n".join(baris)
            + "\n\nSudah benar? Jawab ya untuk melanjutkan, "
            "atau sebutkan yang perlu diubah."
            + helpers.take_pending_question_note(
                execution_context
            )
        )
        execution_context.set_context_value(
            "last_bot_question",
            {"type": "confirmation", "text": pertanyaan},
        )
        helpers.send_reply(execution_context, pertanyaan)

    def next(
        self,
        execution_context: ExecutionContext,
    ) -> StateOutcome:
        return {
            "status": ExecutionResult.SUCCESS,
            "next_state": "accept_message",
        }

"""State slot_question: menanyakan slot yang masih kurang.

Tanpa panggilan REST API. Mengisi last_bot_question supaya
giliran berikutnya terbaca sebagai jawaban, lalu kembali
menunggu pesan user.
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

PERTANYAAN_SLOT = {
    "location": "Lokasinya di mana? Sebutkan jalan atau wilayahnya.",
    "activity_type": "Kegiatan atau usaha apa yang direncanakan?",
    "road_name": "Nama jalannya apa?",
    "application_number": "Nomor permohonannya berapa?",
}


class SlotQuestionState(BaseState):
    state_id: ClassVar[str] = "slot_question"
    name: ClassVar[str] = "Slot Question"
    description: ClassVar[str] = "Ask for the missing slot."
    possible_next_states: ClassVar[list[str]] = ["accept_message"]
    parent: ClassVar[str | None] = "slot_filling"

    def execute(self, execution_context: ExecutionContext) -> None:
        context = execution_context.context or {}
        missing = context.get("missing_slots") or []
        slot = missing[0] if missing else None
        pertanyaan = PERTANYAAN_SLOT.get(
            slot, "Bisa dilengkapi informasinya?"
        )
        execution_context.set_context_value(
            "last_bot_question",
            {"type": "slot_question", "slot": slot, "text": pertanyaan},
        )
        helpers.send_reply(
            execution_context,
            pertanyaan
            + helpers.take_pending_question_note(
                execution_context
            ),
        )

    def next(
        self,
        execution_context: ExecutionContext,
    ) -> StateOutcome:
        return {
            "status": ExecutionResult.SUCCESS,
            "next_state": "accept_message",
        }

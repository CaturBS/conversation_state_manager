"""State reject_handler: user menolak rangkuman konfirmasi.

Tidak menghapus slot; bertanya bagian mana yang perlu diubah,
supaya jawaban berikutnya terbaca sebagai koreksi.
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


class RejectHandlerState(BaseState):
    state_id: ClassVar[str] = "reject_handler"
    name: ClassVar[str] = "Reject Handler"
    description: ClassVar[str] = (
        "Ask what to correct after a rejected confirmation."
    )
    possible_next_states: ClassVar[list[str]] = ["accept_message"]
    parent: ClassVar[str | None] = "task_execution"

    def execute(self, execution_context: ExecutionContext) -> None:
        question_text = (
            "Baik, bagian mana yang perlu diubah? "
            "Sebutkan lokasi atau kegiatan yang benar."
        )
        execution_context.set_context_value(
            "last_bot_question",
            {"type": "correction", "text": question_text},
        )
        helpers.send_reply(execution_context, question_text)

    def next(
        self,
        execution_context: ExecutionContext,
    ) -> StateOutcome:
        return {
            "status": ExecutionResult.SUCCESS,
            "next_state": "accept_message",
        }

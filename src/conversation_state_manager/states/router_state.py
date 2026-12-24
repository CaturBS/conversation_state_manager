"""Router utama: pilih keluarga jalur dari action saja.

Router tidak memanggil service luar, tidak membaca teks pesan,
dan tidak mengubah context. Dia hanya membaca context dan
memutuskan next state. Keputusan terlihat di history/viewer
sebagai urutan state yang dilewati.
"""

from typing import Any, ClassVar

from conversation_state_manager.engine.execution_context import (
    ExecutionContext,
)
from conversation_state_manager.enums.execution_result import (
    ExecutionResult,
)
from conversation_state_manager.states.base import BaseState, StateOutcome

ACTION_SLOT = {
    "NEW_REQUEST",
    "ADD_INFORMATION",
    "CORRECT_INFORMATION",
    "ANSWER_QUESTION",
}
ACTION_KONFIRMASI = {"CONFIRM", "REJECT"}
ACTION_PERTANYAAN = {"ASK_KNOWLEDGE", "ASK_STATUS"}


class RouterState(BaseState):
    state_id: ClassVar[str] = "router"
    name: ClassVar[str] = "Router"
    description: ClassVar[str] = "Choose the routing family from action."
    possible_next_states: ClassVar[list[str]] = [
        "slot_subrouter",
        "confirmation_subrouter",
        "question_subrouter",
        "general_subrouter",
    ]
    parent: ClassVar[str | None] = "routing"
    is_interface: ClassVar[bool] = True

    def execute(self, execution_context: ExecutionContext) -> None:
        context = execution_context.context or {}
        action = (context.get("dialogue_act") or {}).get("action")

        if action in ACTION_SLOT:
            tujuan = "slot_subrouter"
        elif action in ACTION_KONFIRMASI:
            tujuan = "confirmation_subrouter"
        elif action in ACTION_PERTANYAAN:
            tujuan = "question_subrouter"
        else:
            tujuan = "general_subrouter"
        self._tujuan = tujuan

    def next(self, execution_context) -> StateOutcome:
        return {
            "status": ExecutionResult.SUCCESS,
            "next_state": self._tujuan,
        }

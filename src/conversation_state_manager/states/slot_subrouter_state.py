"""Sub-router slot: intent tugas + kelengkapan slot.

Tidak mengubah context, tidak memanggil service. State tujuan
yang belum dibuat dilempar ke router_reply sementara.
"""

from typing import Any, ClassVar

from conversation_state_manager.engine.execution_context import (
    ExecutionContext,
)
from conversation_state_manager.enums.execution_result import (
    ExecutionResult,
)
from conversation_state_manager.states.base import BaseState, StateOutcome

SLOT_WAJIB = {
    "LAND_USE_CHECK": ["location", "activity_type"],
    "ZONE_INFO": ["location"],
    "ROAD_CLASS_CHECK": ["road_name"],
    "CASE_STATUS": ["application_number"],
    "REQUIREMENTS_INFO": ["activity_type"],
}


class SlotSubrouterState(BaseState):
    state_id: ClassVar[str] = "slot_subrouter"
    name: ClassVar[str] = "Slot Sub-router"
    description: ClassVar[str] = (
        "Route task intents by slot completeness."
    )
    possible_next_states: ClassVar[list[str]] = [
        "slot_dictionary",
        "task_confirm",
        "router_reply",
        "dictionary_rescue",
    ]
    parent: ClassVar[str | None] = "routing"
    is_interface: ClassVar[bool] = True
    interface_to: ClassVar[str | None] = "slot_filling"

    def execute(self, execution_context: ExecutionContext) -> None:
        context = execution_context.context or {}
        intent = context.get("active_intent")
        status = (context.get("interpretation") or {}).get("status")
        filled = context.get("filled_slots") or {}
        action = (context.get("dialogue_act") or {}).get("action")
        wajib = SLOT_WAJIB.get(intent, [])
        missing = [s for s in wajib if s not in filled]

        if status == "NEEDS_CLARIFICATION" and not (
            intent
            and action
            in (
                "ADD_INFORMATION",
                "ANSWER_QUESTION",
                "CORRECT_INFORMATION",
            )
        ):
            # Fragment jawaban slot ("nomer jalannya 37") wajar
            # terbaca intent lain dengan confidence rendah; selama
            # ada tugas aktif dan action-nya menambah/mengoreksi,
            # lanjutkan tugas itu, jangan minta klarifikasi.
            destination = (
                "dictionary_rescue"
                if not intent
                else "router_reply"
            )  # intent perlu klarifikasi
        elif not wajib:
            destination = "router_reply"  # intent tidak butuh slot
        elif missing or action in (
            "CORRECT_INFORMATION",
            "ADD_INFORMATION",
            "ANSWER_QUESTION",
        ):
            # Koreksi dan tambahan informasi selalu lewat extractor
            # supaya nilai barunya terbaca, walaupun slot lengkap.
            destination = "slot_dictionary"
        else:
            destination = "task_confirm"  # slot lengkap
        self._destination = destination

    def next(self, execution_context) -> StateOutcome:
        return {
            "status": ExecutionResult.SUCCESS,
            "next_state": self._destination,
        }

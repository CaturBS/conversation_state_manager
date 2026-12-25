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
}


class SlotSubrouterState(BaseState):
    state_id: ClassVar[str] = "slot_subrouter"
    name: ClassVar[str] = "Slot Sub-router"
    description: ClassVar[str] = (
        "Route task intents by slot completeness."
    )
    possible_next_states: ClassVar[list[str]] = [
        "slot_extractor",
        "task_confirm",
        "router_reply",
    ]
    parent: ClassVar[str | None] = "routing"
    is_interface: ClassVar[bool] = True
    interface_to: ClassVar[str | None] = "slot_filling"

    def execute(self, execution_context: ExecutionContext) -> None:
        context = execution_context.context or {}
        intent = context.get("active_intent")
        interpretation = context.get("interpretation") or {}
        status = interpretation.get("status")
        filled = context.get("filled_slots") or {}
        action = (context.get("dialogue_act") or {}).get("action")
        wajib = SLOT_WAJIB.get(intent, [])
        missing = [s for s in wajib if s not in filled]

        if status == "NEEDS_CLARIFICATION" and not (
            intent
            and action
            in (
                "ADD_INFORMATION",
                "CORRECT_INFORMATION",
                "ANSWER_QUESTION",
            )
        ):
            # Fragment jawaban slot ("nomer jalannya 37",
            # "Jalan Ngumban Surbakti") wajar terbaca intent lain
            # dengan confidence rendah; selama ada tugas aktif
            # dan action-nya menambah/mengoreksi/menjawab,
            # lanjutkan tugas itu, jangan minta klarifikasi.
            destination = "router_reply"  # intent perlu klarifikasi
        elif action == "NEW_REQUEST" and interpretation.get(
            "intent"
        ) in ("REQUIREMENTS_INFO", "SMALL_TALK", "OUT_OF_SCOPE"):
            # Permintaan baru yang bukan tugas slot (mis. tanya
            # syarat PBG) saat rangkuman konfirmasi pending:
            # jawab pertanyaan barunya, jangan mengulang
            # rangkuman lama. Tugas lama tetap tersimpan.
            destination = "router_reply"
        elif not wajib:
            destination = "router_reply"  # intent tidak butuh slot
        elif missing or action in (
            "CORRECT_INFORMATION",
            "ADD_INFORMATION",
            "NEW_REQUEST",
        ):
            # Koreksi, tambahan informasi, dan permintaan baru
            # selalu lewat extractor supaya nilai barunya
            # terbaca, walaupun slot lama sudah lengkap.
            destination = "slot_extractor"
        else:
            destination = "task_confirm"  # slot lengkap
        self._destination = destination

    def next(self, execution_context) -> StateOutcome:
        return {
            "status": ExecutionResult.SUCCESS,
            "next_state": self._destination,
        }

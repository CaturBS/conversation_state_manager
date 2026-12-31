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
        # Dua bagian location sejenis: minta hapus salah satu.
        loc = filled.get("location", "")
        parts = [x.strip() for x in loc.split(",") if x.strip()]
        # Heuristik kategori dari awalan nama.
        def cat(x):
            x=x.lower()
            if x.startswith(("jalan ","gang ")): return "jalan"
            if x.startswith("medan "): return "kecamatan"
            return "wilayah"
        cats=[cat(x) for x in parts]
        dup=[c for c in set(cats) if cats.count(c)>1]
        if dup:
            names=", ".join(parts)
            pertanyaan=f"Ada dua {dup[0]}: {names}. Hapus salah satu, sebutkan yang tidak jadi."
            execution_context.set_context_value("last_bot_question",{"type":"location_delete","text":pertanyaan})
            helpers.send_reply(execution_context, pertanyaan)
            return
        layanan = LABEL_INTENT.get(intent, "permintaan")
        pertanyaan = (
            f"Baik, saya rangkum untuk {layanan}:\n"
            + "\n".join(baris)
            + "\n\nSudah benar? Jawab ya untuk melanjutkan, "
            "atau sebutkan yang perlu diubah."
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

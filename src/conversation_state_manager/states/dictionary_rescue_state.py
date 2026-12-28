"""Dictionary rescue: selamatkan intent yang classifier ragu.

Berjalan hanya saat intent NEEDS_CLARIFICATION dan belum ada
tugas aktif. Kamus trigram memindai kalimat sekali: pasangan
lokasi + kegiatan skor tinggi diperlakukan sebagai kandidat
LAND_USE_CHECK dan lanjut ke ringkasan konfirmasi (user yang
membenarkan). Satu sisi saja yang ketemu: bot bertanya sisi
lainnya. Tidak ada yang ketemu: fallback seperti sebelumnya.

Satu state, maksimal satu panggilan REST ke slot-dictionary.
"""

from typing import ClassVar

from conversation_state_manager.engine.execution_context import (
    ExecutionContext,
)
from conversation_state_manager.enums.execution_result import (
    ExecutionResult,
)
from conversation_state_manager.states.base import BaseState, StateOutcome
from conversation_state_manager.states.clients import slot_dictionary

RESCUE_SCORE = 0.8


class DictionaryRescueState(BaseState):
    state_id: ClassVar[str] = "dictionary_rescue"
    name: ClassVar[str] = "Dictionary Rescue"
    description: ClassVar[str] = (
        "Rescue a low-confidence intent when the dictionary "
        "finds a strong location + activity pair."
    )
    possible_next_states: ClassVar[list[str]] = [
        "task_confirm",
        "slot_question",
        "router_reply",
    ]
    parent: ClassVar[str | None] = "slot_filling"
    is_interface: ClassVar[bool] = True

    def execute(self, execution_context: ExecutionContext) -> None:
        text = (
            (execution_context.current_message or {}).get("text")
            or ""
        )
        # Sama seperti slot_dictionary: kamus mati naik
        # sebagai FAILED pending, bukan fallback diam-diam.
        found = {}
        result = slot_dictionary.extract(
            text,
            ["location", "location_b", "activity_type"]
            if "bandingkan" in text.lower()
            else ["location", "activity_type"],
        )
        for slot, candidate in (
            result.get("results") or {}
        ).items():
            if candidate.get("score", 0) >= RESCUE_SCORE:
                found[slot] = candidate

        self._next = "router_reply"
        if not found:
            return

        filled = {
            slot: candidate["name"]
            for slot, candidate in found.items()
        }
        missing = [
            slot
            for slot in ("location", "activity_type")
            if slot not in filled
        ]
        execution_context.set_context_value(
            "active_intent", "LAND_USE_CHECK"
        )
        execution_context.set_context_value("filled_slots", filled)
        execution_context.set_context_value("missing_slots", missing)
        execution_context.set_context_value(
            "rescued_intent",
            {
                "intent": "LAND_USE_CHECK",
                "scores": {
                    slot: candidate["score"]
                    for slot, candidate in found.items()
                },
            },
        )
        self._next = "slot_question" if missing else "task_confirm"

    def next(
        self,
        execution_context: ExecutionContext,
    ) -> StateOutcome:
        return {
            "status": ExecutionResult.SUCCESS,
            "next_state": self._next,
        }

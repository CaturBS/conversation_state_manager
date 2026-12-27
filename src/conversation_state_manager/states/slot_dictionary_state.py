"""Slot dictionary: coba kamus trigram sebelum extractor Qwen.

Satu state, maksimal satu panggilan REST ke slot-dictionary
18104. Kandidat skor kuat mengisi slot; slot yang tidak
ditemukan diteruskan ke slot_extractor (Qwen) seperti sekarang.
Bila semua slot wajib terisi, langsung task_confirm.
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
from conversation_state_manager.states.clients import slot_dictionary
from conversation_state_manager.states.slot_subrouter_state import (
    SLOT_WAJIB,
)

STRONG_SCORE = 0.6


class SlotDictionaryState(BaseState):
    state_id: ClassVar[str] = "slot_dictionary"
    name: ClassVar[str] = "Slot Dictionary"
    description: ClassVar[str] = (
        "Extract slot values from the trigram dictionary "
        "before falling back to the Qwen extractor."
    )
    possible_next_states: ClassVar[list[str]] = [
        "slot_extractor",
        "task_confirm",
    ]
    parent: ClassVar[str | None] = "slot_filling"
    is_interface: ClassVar[bool] = True

    def execute(self, execution_context: ExecutionContext) -> None:
        context = execution_context.context or {}
        intent = context.get("active_intent")
        filled = dict(context.get("filled_slots") or {})
        action = (context.get("dialogue_act") or {}).get("action")
        text = (
            (execution_context.current_message or {}).get("text")
            or ""
        )
        wanted = SLOT_WAJIB.get(intent, [])

        # Kamus tidak menjawab = kegagalan infrastruktur:
        # biarkan exception naik supaya percakapan FAILED
        # dan masuk pending retry, bukan bertanya slot
        # seolah user belum menyebutnya. Kamus menjawab
        # tapi tidak ketemu tetap lanjut seperti biasa.
        found = {}
        result = slot_dictionary.extract(text, wanted)
        for slot, candidate in (
            result.get("results") or {}
        ).items():
            if candidate.get("score", 0) >= STRONG_SCORE:
                found[slot] = candidate["name"]

        for slot, value in found.items():
            if slot not in filled or action == "CORRECT_INFORMATION":
                filled[slot] = value
            elif slot == "location" and action in (
                "ADD_INFORMATION",
                "ANSWER_QUESTION",
            ):
                existing = filled[slot]
                if value.lower() not in existing.lower():
                    filled[slot] = f"{existing}, {value}"

        missing = [slot for slot in wanted if slot not in filled]
        execution_context.set_context_value("filled_slots", filled)
        execution_context.set_context_value("missing_slots", missing)
        execution_context.set_context_value(
            "dictionary_candidates", found
        )
        self._missing = missing

    def next(
        self,
        execution_context: ExecutionContext,
    ) -> StateOutcome:
        return {
            "status": ExecutionResult.SUCCESS,
            "next_state": (
                "slot_extractor" if self._missing
                else "task_confirm"
            ),
        }

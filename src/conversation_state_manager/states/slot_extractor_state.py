"""Slot extractor: ambil nilai slot lewat service ekstraksi.

Satu state satu panggilan REST ke slot-extraction (Qwen).
Nilai yang ditemukan digabung ke filled_slots; slot yang tidak
disebut user tetap kosong dan tercatat di missing_slots, bukan
kegagalan. Nilai lama hanya ditimpa bila action giliran ini
CORRECT_INFORMATION.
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
from conversation_state_manager.states.clients import slot_extraction
from conversation_state_manager.states.slot_subrouter_state import (
    SLOT_WAJIB,
)


class SlotExtractorState(BaseState):
    state_id: ClassVar[str] = "slot_extractor"
    name: ClassVar[str] = "Slot Extractor"
    description: ClassVar[str] = (
        "Extract slot values for the active intent via the "
        "slot-extraction service."
    )
    possible_next_states: ClassVar[list[str]] = [
        "slot_question",
        "task_confirm",
    ]
    parent: ClassVar[str | None] = "slot_filling"
    is_interface: ClassVar[bool] = True

    def execute(self, execution_context: ExecutionContext) -> None:
        context = execution_context.context or {}
        intent = context.get("active_intent")
        filled = dict(context.get("filled_slots") or {})
        action = (context.get("dialogue_act") or {}).get("action")

        try:
            result = slot_extraction.extract(
                helpers.build_payload(execution_context)
            )
        except Exception:
            # Service ekstraksi tidak terjangkau bukan alasan
            # menjawab error ke user; slot yang kurang tetap
            # ditanyakan lewat slot_question.
            result = {}
        found = result.get("slots") or {}
        for slot, value in found.items():
            if slot not in filled or action == "CORRECT_INFORMATION":
                filled[slot] = value
            elif slot == "location" and action in (
                "ADD_INFORMATION",
                "ANSWER_QUESTION",
            ):
                # Detail lokasi yang menyusul (jalan, nomor)
                # digabungkan dengan koma, bukan dibuang/ditimpa.
                existing = filled[slot]
                if value.lower() not in existing.lower():
                    filled[slot] = f"{existing}, {value}"

        missing = [
            slot
            for slot in SLOT_WAJIB.get(intent, [])
            if slot not in filled
        ]
        execution_context.set_context_value("filled_slots", filled)
        execution_context.set_context_value("missing_slots", missing)
        execution_context.set_context_value(
            "slot_extraction",
            {
                "status": "EXTRACTED",
                "found": found,
                "confidence": result.get("confidence"),
                "missing_slots": missing,
            },
        )
        self._missing = missing

    def next(
        self,
        execution_context: ExecutionContext,
    ) -> StateOutcome:
        return {
            "status": ExecutionResult.SUCCESS,
            "next_state": (
                "slot_question" if self._missing else "task_confirm"
            ),
        }

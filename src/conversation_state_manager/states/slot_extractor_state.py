"""Slot extractor: ambil nilai slot lewat service ekstraksi.

Satu state satu panggilan REST ke slot-extraction (Qwen).
Nilai yang ditemukan digabung ke filled_slots; slot yang tidak
disebut user tetap kosong dan tercatat di missing_slots, bukan
kegagalan. Nilai lama hanya ditimpa bila action giliran ini
CORRECT_INFORMATION.
"""

import re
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

        result = slot_extraction.extract(
            helpers.build_payload(execution_context)
        )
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

        if intent == "ROAD_CLASS_CHECK" and "road_name" not in filled:
            # Cadangan nama jalan: ekstraksi Qwen kadang
            # melewatkan road_name tergantung frasa ("kelas dan
            # fungsi Jalan X", fragmen jawaban), sehingga
            # slot_question berulang tanpa ujung. Hanya jalan
            # bila extractor kosong, tidak pernah menimpa nilai.
            road_name = self._road_name_fallback(
                execution_context, context
            )
            if road_name:
                filled["road_name"] = road_name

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
        helpers.send_reply(
            execution_context,
            "[debug slot] "
            f"ditemukan={found} missing={missing}",
            close=False,
        )
        self._missing = missing

    def _road_name_fallback(self, execution_context, context):
        text = (execution_context.current_message or {}).get(
            "text"
        ) or ""
        match = re.search(
            r"\b(?:jalan|jl)\.?\s+"
            r"([A-Za-z][A-Za-z.'-]*(?:\s+[A-Za-z][A-Za-z.'-]*)*)",
            text,
            re.IGNORECASE,
        )
        if match:
            # Potong kata sesudah nama jalan, misalnya
            # "jalan sutomo medan itu kelas jalannya apa".
            words = []
            for word in match.group(1).split():
                if word.lower().strip(".") in (
                    "medan",
                    "di",
                    "itu",
                    "apa",
                    "kelas",
                    "fungsi",
                    "jalannya",
                    "bang",
                    "kak",
                ):
                    break
                words.append(word.strip("."))
            if words:
                return "Jalan " + " ".join(words)

        # Fragmen jawaban pertanyaan road_name tanpa kata
        # "jalan", misalnya user menjawab "Ngumban Surbakti".
        question = context.get("last_bot_question") or {}
        answer = text.strip(" .?!")
        if (
            question.get("slot") == "road_name"
            and answer
            and len(answer.split()) <= 5
            and "?" not in text
        ):
            return answer
        return None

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

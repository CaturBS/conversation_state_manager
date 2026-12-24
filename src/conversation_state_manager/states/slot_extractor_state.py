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
        activity_before = filled.get("activity_type")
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

        if "activity_type" in filled:
            # Prompt extractor mengambil kata kegiatannya saja,
            # jadi detail yang disebut user ("ruko dua lantai",
            # "gudang pupuk", luas tanah, jenis usaha) hilang
            # dari rangkuman. Detail itu dipertahankan di sini
            # dari kalimat user sendiri, bukan dikarang.
            filled["activity_type"] = self._keep_activity_detail(
                filled["activity_type"],
                found.get("activity_type"),
                activity_before,
                action,
                (execution_context.current_message or {}).get(
                    "text"
                )
                or "",
            )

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

    def _keep_activity_detail(
        self, value, found_value, activity_before, action, text
    ):
        # Kata penjelas tepat sesudah kata kegiatan, hanya
        # bila nilai kegiatan baru terisi/dikoreksi giliran
        # ini: "ruko dua lantai", "gudang pupuk",
        # "bengkel motor", "hotel bintang tiga".
        just_set = found_value and (
            activity_before is None
            or action == "CORRECT_INFORMATION"
        )
        if just_set:
            match = re.search(
                r"\b" + re.escape(found_value) + r"\b",
                text,
                re.IGNORECASE,
            )
            if match:
                stop_words = {
                    "di", "ke", "dari", "untuk", "dengan",
                    "yang", "dan", "atau", "sebesar", "luas",
                    "bang", "kak", "pak", "bu", "itu", "ini",
                    "apa", "bisa", "boleh", "gimana",
                    "bagaimana", "ya", "dong", "sih", "juga",
                    "ada", "mau", "ingin", "rencana",
                    "rencananya", "nanti", "kalau", "jika",
                    "apakah", "mohon", "tolong", "saya",
                    "kami", "kita", "anda", "tersebut",
                    "dekat", "sebelah", "depan", "belakang",
                    "samping", "pinggir", "sekitar", "arah",
                    "menuju", "jalan", "jl", "kelurahan",
                    "kecamatan", "gang", "gg", "medan",
                    "saja", "aja", "dulu", "lagi", "kok",
                    "lah", "kan", "tuh", "nih", "deh",
                }
                qualifier = []
                rest = text[match.end() :]
                for word in rest.split():
                    word = word.strip(".,;:!?()\"'")
                    if (
                        not word
                        or len(qualifier) >= 3
                        or word.lower() in stop_words
                        or not re.fullmatch(
                            r"[A-Za-z][A-Za-z.'-]*|\d+", word
                        )
                    ):
                        break
                    qualifier.append(word)
                detail = " ".join(qualifier)
                if detail and detail.lower() not in value.lower():
                    value = f"{value} {detail}"

        # Detail lain yang disebut user di pesan ini, juga
        # bila menyusul di giliran berikutnya: luas tanah
        # dan jenis usaha. Ditambahkan dengan koma, tidak
        # pernah diduplikasi.
        patterns = [
            r"luas(?:nya)?\s+"
            r"(?:(?:tanah|lahan|bangunan)(?:nya)?\s+)?"
            r"[\d][\d.,]*\s*"
            r"(?:meter persegi|m2|m²|hektar|ha)\b",
            r"usaha\s+[A-Za-z][A-Za-z ]*?"
            r"(?=[.,;!?]|$|\s+(?:di|yang|dengan|untuk|bang|kak)\b)",
        ]
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if not match:
                continue
            detail = " ".join(match.group(0).split())
            if len(detail.split()) > 6:
                continue
            if detail.lower() not in value.lower():
                value = f"{value}, {detail}"
        return value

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

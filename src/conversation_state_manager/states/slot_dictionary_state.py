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
        wanted = list(SLOT_WAJIB.get(intent, []))
        if "bandingkan" in text.lower() and "location" in wanted:
            wanted.append("location_b")
        lowered = text.lower()
        # Aturan hapus paling awal: jawaban pertanyaan hapus
        # langsung menghapus, tanpa extract kamus.
        last_q0 = context.get("last_bot_question") or {}
        if last_q0.get("type") == "location_delete" and "location" in filled:
            parts=[x.strip() for x in filled["location"].split(",")]
            drop=[x for x in parts if x.lower() in lowered]
            kept=[x for x in parts if x not in drop]
            if drop and kept:
                filled["location"]=", ".join(kept)
                missing=[slot for slot in wanted if slot not in filled]
                execution_context.set_context_value("filled_slots", filled)
                execution_context.set_context_value("missing_slots", missing)
                execution_context.set_context_value("location_parts", [{"name":x} for x in kept])
                self._missing=missing
                return

        # Koreksi lokasi: bagian sesudah "bukan/hapus" sampai
        # koma atau "tapi" adalah lokasi lama yang ditolak.
        # Bagian itu jangan dikirim ke kamus, karena kamus
        # bisa memilihnya lagi (mis. "simpang selayang" lebih
        # panjang dari penggantinya "tanjung rejo"). Yang
        # dikirim hanya teks sebelum penolakan + penggantinya.
        extract_text = text
        negated = ""
        if "location" in filled:
            for marker in ("bukan ", "hapus "):
                if marker not in lowered:
                    continue
                before, _, tail = lowered.partition(marker)
                cut = len(tail)
                rest = ""
                for separator in (",", " tapi ", " melainkan "):
                    index = tail.find(separator)
                    if 0 <= index < cut:
                        cut = index
                        rest = tail[index + len(separator):]
                negated = tail[:cut]
                extract_text = (before + rest).strip()
                break

        # Kamus tidak menjawab = kegagalan infrastruktur:
        # biarkan exception naik supaya percakapan FAILED
        # dan masuk pending retry, bukan bertanya slot
        # seolah user belum menyebutnya. Kamus menjawab
        # tapi tidak ketemu tetap lanjut seperti biasa.
        found = {}
        result = slot_dictionary.extract(extract_text, wanted)
        for slot, candidate in (
            result.get("results") or {}
        ).items():
            if candidate.get("score", 0) >= STRONG_SCORE:
                found[slot] = candidate["name"]

        # Negasi lokasi: "bukan/hapus simpang selayang" membuang
        # bagian itu dari lokasi tersimpan, bukan menggabungnya.
        removed = []
        if "location" in filled and any(
            word in lowered
            for word in ("bukan", "hapus", "ralat", "tidak jadi")
        ):
            parts = [
                part.strip()
                for part in filled["location"].split(",")
            ]
            # Bagian yang disebut sesudah bukan/hapus dibuang;
            # sisanya dipertahankan.
            removed = [
                part for part in parts
                if part.lower() in negated
                or ("bukan " + part.lower()) in lowered
                or ("hapus " + part.lower()) in lowered
                or ("yang " + part.lower() + " tidak jadi") in lowered
            ]
            kept = [p for p in parts if p not in removed]
            if kept:
                filled["location"] = ", ".join(kept)
            else:
                # Semua bagian dibuang: lokasi lama harus hilang
                # walau kamus menemukan nama yang sama di kalimat
                # penolakannya. Pengganti dari kamus (kalau ada)
                # mengisi lagi di loop bawah.
                filled.pop("location", None)
            if action == "CORRECT_INFORMATION" or removed:
                action = "CORRECT_INFORMATION"

        for slot, value in found.items():
            if slot == "location" and value.lower() in [
                part.lower() for part in removed
            ]:
                continue
            if slot not in filled or action == "CORRECT_INFORMATION":
                filled[slot] = value
            elif slot == "location" and action in (
                "ADD_INFORMATION",
                "ANSWER_QUESTION",
            ):
                existing = filled[slot]
                if value.lower() not in existing.lower():
                    filled[slot] = f"{existing}, {value}"


        # "pilih X saja": simpan X, hapus bagian sejenis lain.
        # Jawaban nama saja setelah pertanyaan hapus: nama itu dihapus.
        last_q = context.get("last_bot_question") or {}
        if "location" in filled:
            parts=[x.strip() for x in filled["location"].split(",")]
            if lowered.startswith("pilih ") and " saja" in lowered:
                keep=[x for x in parts if x.lower() in lowered]
                if keep: filled["location"]=", ".join(keep)
            elif last_q.get("type")=="location_delete":
                drop=[x for x in parts if x.lower() in lowered]
                kept=[x for x in parts if x not in drop]
                if drop and kept: filled["location"]=", ".join(kept)
        missing = [slot for slot in wanted if slot not in filled]
        execution_context.set_context_value("filled_slots", filled)
        if "location" in filled:
            execution_context.set_context_value("location_parts", [{"name":x.strip()} for x in filled["location"].split(",")])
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

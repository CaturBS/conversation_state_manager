"""Contoh state penangan conversation act dialogue, sesederhana mungkin.

Memanggil service conversation_act_dialogue, menyimpan hasilnya ke
context["dialogue_act"] saja; context_updates tidak diterapkan,
lalu SUSPEND. Next state-nya None dulu — router menyusul.
"""

import os
from typing import Any, ClassVar

from conversation_state_manager.engine.execution_context import (
    ExecutionContext,
)
from conversation_state_manager.enums.execution_result import (
    ExecutionResult,
)
from conversation_state_manager.states import helpers
from conversation_state_manager.states.base import BaseState, StateOutcome
from conversation_state_manager.states.clients import (
    conversation_act_dialogue,
)


class DialogueActState(BaseState):
    state_id: ClassVar[str] = "dialogue_act"
    name: ClassVar[str] = "Dialogue Act"
    description: ClassVar[str] = (
        "Determine the user's conversational action."
    )
    possible_next_states: ClassVar[list[str]] = ["active_intent"]
    parent: ClassVar[str | None] = "interpretation"

    def execute(self, execution_context: ExecutionContext) -> None:
        payload = {
            "current_message": execution_context.current_message,
            "conversation_context": execution_context.context,
        }
        # Mode penentu action: rule (bawaan; context interpreter
        # saja, tanpa panggilan LLM), llm, compare (LLM yang
        # dipakai, action aturan dicatat untuk dibandingkan).
        mode = os.environ.get("DIALOGUE_ACT_MODE", "rule").strip().lower()
        rule_action = self._rule_action(execution_context)
        if mode == "rule":
            # Mode rule tidak pernah memanggil LLM. Kalau
            # recognizer tidak menemukan action (kalimat kasual,
            # fragmen, pertanyaan langsung), action diturunkan
            # dari intent — bukan dilempar ke LLM, karena service
            # LLM yang mati membuat giliran FAILED terminal dan
            # user hanya menerima balasan fallback generik.
            result = {
                "action": rule_action
                or self._fallback_action(execution_context),
                "intent": None,
                "confidence": 1.0,
                "reason": "rule" if rule_action else "rule_fallback",
                "context_updates": {},
            }
        else:
            try:
                result = conversation_act_dialogue.decide(payload)
            except Exception:
                # LLM tidak terjangkau/timeout bukan kegagalan
                # giliran: pakai action aturan atau turunan intent
                # supaya percakapan tetap jalan.
                result = {
                    "action": rule_action
                    or self._fallback_action(execution_context),
                    "intent": None,
                    "confidence": 1.0,
                    "reason": "llm_unavailable_fallback",
                    "context_updates": {},
                }
            if mode == "compare":
                result["rule_action"] = rule_action

        # Guardrail fragment: ada tugas aktif, action terbaca
        # UNCLEAR/OUT_OF_SCOPE, tapi intent-nya intent tugas.
        # Fragment seperti "Jalan perjuangan" sesudah rangkuman
        # adalah tambahan informasi, bukan percakapan umum.
        context = execution_context.context or {}
        interpretation = context.get("interpretation") or {}
        task_intents = {
            "LAND_USE_CHECK",
            "ZONE_INFO",
            "ROAD_CLASS_CHECK",
            "CASE_STATUS",
        }
        if (
            context.get("active_intent")
            and result.get("action") in ("UNCLEAR", "OUT_OF_SCOPE")
            and interpretation.get("intent") in task_intents
        ):
            result["action"] = "ADD_INFORMATION"
            result["reason"] = "fragment_guardrail"

        # Topik jalan buntu (biaya, petugas manusia/komplain,
        # luar Medan, kirim lokasi) belum punya intent/state
        # sendiri dan sering salah baca classifier. Arahkan
        # ke jalur pertanyaan supaya router_reply menjawabnya
        # dengan arahan demo, bukan penolakan mentah atau
        # rangkuman slot karangan. Tugas aktif tidak disentuh.
        special_topic = helpers.detect_special_topic(
            (execution_context.current_message or {}).get("text")
        )
        if special_topic and result.get("action") not in (
            "CONFIRM",
            "REJECT",
            "CANCEL_REQUEST",
            "CLOSING",
        ):
            result["action"] = "ASK_KNOWLEDGE"
            result["reason"] = f"special_topic_{special_topic}"
        # Selalu ditulis ulang supaya topik giliran lalu
        # tidak terbawa ke balasan giliran berikutnya.
        execution_context.set_context_value(
            "special_topic", special_topic
        )

        # Pesan multi-pertanyaan: classifier hanya memilih
        # satu intent. Pertanyaan kedua dicatat di context
        # supaya balasan berikutnya mengakuinya secara
        # eksplisit, bukan membuangnya diam-diam.
        text = (
            (execution_context.current_message or {}).get("text")
            or ""
        )
        lowered = text.lower()
        pending_question = None
        for marker in ("sekalian", "dan juga"):
            if marker in lowered:
                pending_question = text[
                    lowered.index(marker) + len(marker) :
                ].strip(" ,.!?")
                break
        if pending_question is None and text.count("?") >= 2:
            pending_question = text.split("?", 1)[1].strip()
        if pending_question:
            execution_context.set_context_value(
                "pending_question", pending_question
            )

        # context_updates tidak diterapkan: slot hanya diisi
        # slot_extractor, supaya satu sumber kebenaran.
        result["context_updates"] = {}
        execution_context.set_context_value("dialogue_act", result)

        # SEMENTARA (debug): tampilkan action-nya di balasan chat.
        # close=False: bagian reply, bukan penutup stream.
        debug_text = (
            "[debug dialogue act]\n"
            f"action: {result.get('action')}\n"
            f"intent: {result.get('intent')}\n"
            f"reason: {result.get('reason')}"
        )
        if "rule_action" in result:
            debug_text += f"\nrule_action: {result.get('rule_action')}"
        helpers.send_reply(
            execution_context,
            debug_text,
            close=False,
        )

    def _rule_action(self, execution_context):
        context = execution_context.context or {}
        rule = context.get("rule_interpretation") or {}
        acts = rule.get("dialog_acts") or []
        if not acts:
            return None
        # Urutan prioritas sama dengan urutan recognizer di
        # context interpreter; ambil yang pertama dikenal.
        priority = [
            "GREETING",
            "CANCEL_REQUEST",
            "CONFIRM",
            "REJECT",
            "CORRECT_INFORMATION",
            "NEW_REQUEST",
            "ASK_STATUS",
            "ADD_INFORMATION",
            "ANSWER_QUESTION",
            # Penutup paling akhir: "makasih, sekalian mau
            # bangun gudang" adalah permintaan baru yang
            # diawali terima kasih, bukan penutup.
            "CLOSING",
        ]
        found = {act.get("act") for act in acts}
        for action in priority:
            if action in found:
                return action
        return None

    def _fallback_action(self, execution_context):
        """Action turunan intent bila recognizer tidak menemukan.

        Dipakai mode rule dan saat LLM tidak terjangkau. Intent
        tugas yang CLEAR adalah permintaan yang harus masuk
        jalur slot (pertanyaan langsung seperti "jalan sutomo
        itu kelas jalannya apa ya?" juga), atau tambahan
        informasi bila tugasnya sudah berjalan. Confidence
        rendah berarti belum jelas, bukan permintaan baru.
        """
        context = execution_context.context or {}
        interpretation = context.get("interpretation") or {}
        intent = interpretation.get("intent")

        # Jawaban konfirmasi yang tidak berdiri sendiri
        # ("ya bang") tidak tertangkap recognizer; pola
        # afirmatif/negatifnya tetap terbaca context interpreter.
        question = context.get("last_bot_question") or {}
        if question.get("type") == "confirmation":
            rule = context.get("rule_interpretation") or {}
            categories = {
                pattern.get("category")
                for pattern in rule.get("detected_patterns") or []
            }
            if "AFFIRMATIVE_EXPRESSION" in categories:
                return "CONFIRM"
            if "NEGATIVE_EXPRESSION" in categories:
                return "REJECT"
            text = (
                execution_context.current_message or {}
            ).get("text") or ""
            if any(
                emoji in text
                for emoji in ("👍", "👌", "✅", "✔", "☑")
            ):
                return "CONFIRM"
            if any(
                emoji in text for emoji in ("👎", "❌", "✖")
            ):
                return "REJECT"

        if interpretation.get("status") == "NEEDS_CLARIFICATION":
            return "UNCLEAR"
        if intent in (
            "LAND_USE_CHECK",
            "ZONE_INFO",
            "ROAD_CLASS_CHECK",
            "CASE_STATUS",
        ):
            if context.get("active_intent"):
                return "ADD_INFORMATION"
            return "NEW_REQUEST"
        if intent == "REQUIREMENTS_INFO":
            return "ASK_KNOWLEDGE"
        if intent == "SMALL_TALK":
            # Terima kasih/penutup dan emoji penutup bukan
            # sapaan pembuka.
            text = (
                (execution_context.current_message or {}).get(
                    "text"
                )
                or ""
            ).lower()
            closing_words = (
                "terima kasih", "makasih", "thanks",
                "thank you", "sampai jumpa", "dadah",
            )
            if any(word in text for word in closing_words) or (
                "🙏" in text
                and not any(char.isalnum() for char in text)
            ):
                return "CLOSING"
            return "GREETING"
        if intent == "OUT_OF_SCOPE":
            return "OUT_OF_SCOPE"
        return "UNCLEAR"

    def next(
        self,
        execution_context: ExecutionContext,
    ) -> StateOutcome:
        # Lanjut ke router: dia yang memilih slot_extractor atau
        # router_reply berdasarkan context.
        return {"status": ExecutionResult.SUCCESS, "next_state": "active_intent"}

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
        # Mode penentu action: llm (default), rule (context
        # interpreter saja, tanpa panggilan LLM), compare (LLM
        # yang dipakai, action aturan dicatat untuk dibandingkan).
        mode = os.environ.get("DIALOGUE_ACT_MODE", "rule").strip().lower()
        rule_action = self._rule_action(execution_context)
        if mode == "rule" and rule_action:
            result = {
                "action": rule_action,
                "intent": None,
                "confidence": 1.0,
                "reason": "rule",
                "context_updates": {},
            }
        else:
            result = conversation_act_dialogue.decide(payload)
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
        ]
        found = {act.get("act") for act in acts}
        for action in priority:
            if action in found:
                return action
        return None

    def next(
        self,
        execution_context: ExecutionContext,
    ) -> StateOutcome:
        # Lanjut ke router: dia yang memilih slot_extractor atau
        # router_reply berdasarkan context.
        return {"status": ExecutionResult.SUCCESS, "next_state": "active_intent"}

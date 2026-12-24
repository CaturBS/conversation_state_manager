"""State intent_classification: satu state, satu panggilan REST API.

Berurutan sesudah ContextInterpreterState. Paralelnya kembali
nanti saat state bercabang (v2) masuk.
"""

from typing import Any, ClassVar

from conversation_state_manager.engine.execution_context import (
    ExecutionContext,
)
from conversation_state_manager.enums.execution_result import (
    ExecutionResult,
)
from conversation_state_manager.states import helpers
from conversation_state_manager.states.base import BaseState, StateOutcome
from conversation_state_manager.states.clients import intent_classification


class IntentClassificationState(BaseState):
    state_id: ClassVar[str] = "intent_classification"
    name: ClassVar[str] = "Intent Classification"
    description: ClassVar[str] = "Classify the intent of the message."
    possible_next_states: ClassVar[list[str]] = ["dialogue_act"]
    parent: ClassVar[str | None] = "interpretation"

    CONFIDENCE_THRESHOLD: ClassVar[float] = 0.70

    def execute(self, execution_context: ExecutionContext) -> None:
        payload = helpers.build_payload(execution_context)
        result = intent_classification.classify(payload)
        execution_context.set_context_value(
            "intent_classification", result
        )

        intent, confidence = self._read_intent(
            result,
            message_id=payload["current_message"].get("message_id"),
        )

        rule = execution_context.get_context_value(
            "rule_interpretation", {}
        ) or {}
        # SEMENTARA (debug): tampilkan hasil interpretasi di chat.
        # close=False: ini baru bagian pertama reply giliran ini;
        # yang menutup stream state terakhir (router_reply).
        helpers.send_reply(
            execution_context,
            "[debug interpretasi]\n"
            f"intent: {intent} (confidence {confidence:.2f})\n"
            f"interpretation_status: "
            f"{rule.get('interpretation_status')}\n"
            f"candidates: {rule.get('candidates') or []}\n"
            f"detected_patterns: "
            f"{rule.get('detected_patterns') or []}",
            close=False,
        )

        # Confidence rendah bukan kegagalan: intent_clarification
        # belum ada, dan FAILED itu terminal -- conversation mati
        # hanya karena classifier ragu. Tandai statusnya dan tetap
        # lanjut; dialogue_act/router yang memutuskan langkah
        # berikutnya (klarifikasi, tanya ulang, atau jalan terus).
        status = (
            "CLEAR"
            if confidence >= self.CONFIDENCE_THRESHOLD
            else "NEEDS_CLARIFICATION"
        )
        execution_context.set_context_value(
            "interpretation",
            {
                "intent": intent,
                "confidence": confidence,
                "status": status,
            },
        )
        # active_intent diputuskan state active_intent sesudah
        # dialogue_act, karena keputusannya butuh action.

    def next(
        self,
        execution_context: ExecutionContext,
    ) -> StateOutcome:
        return {
            "status": ExecutionResult.SUCCESS,
            "next_state": "dialogue_act",
        }

    @staticmethod
    def _read_intent(response, message_id=None):
        if response.get("status") not in (None, "success"):
            raise RuntimeError(
                f"Respons klasifikasi statusnya bukan success: "
                f"{response!r}."
            )
        item = response
        results = response.get("results")
        if isinstance(results, list) and results:
            item = results[0]
            for result in results:
                if str(result.get("message_id")) == str(message_id):
                    item = result
                    break
        intent = item.get("intent")
        confidence = item.get("confidence", item.get("score"))
        if intent is None or confidence is None:
            raise RuntimeError(
                "Respons klasifikasi tidak punya "
                f"'intent'/'confidence': {response!r}."
            )
        return intent, float(confidence)

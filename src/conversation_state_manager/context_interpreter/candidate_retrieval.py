import re


class ContextCandidateRetriever:

    def retrieve(
            self,
            payload: dict,
            detected_patterns: list[dict] | None = None,
    ) -> dict:

        self._validate_input(
            payload,
            detected_patterns,
        )

        conversation_context = payload["conversation_context"]

        previous_messages = conversation_context.get(
            "previous_messages",
            [],
        )

        candidates = []

        last_bot_question = conversation_context.get(
            "last_bot_question"
        )

        if last_bot_question is not None:
            candidates.append({
                "candidate_type": "BOT_QUESTION",
                "question_id": last_bot_question.get("question_id"),
                "question_type": last_bot_question.get("type"),
                "slot": last_bot_question.get("slot"),
                "text": last_bot_question.get("text"),
                "retrieval_reasons": ["PENDING_BOT_QUESTION"],
            })

        current_text = payload["current_message"]["text"]

        has_linguistic_reference = any(
            pattern.get("category") == "REFERENCE_EXPRESSION"
            for pattern in (detected_patterns or [])
        )

        has_correction = any(
            pattern.get("category") == "CORRECTION_EXPRESSION"
            for pattern in (detected_patterns or [])
        )

        has_addition = any(
            pattern.get("category") == "ADDITION_EXPRESSION"
            for pattern in (detected_patterns or [])
        )

        for message in previous_messages:
            if message.get("sender") == "user":
                if self._is_substantive_user_message(message):
                    retrieval_reasons = [
                        "PREVIOUS_USER_INFORMATION"
                    ]

                    if has_addition:
                        retrieval_reasons.append("ADDITION")

                    if has_correction:
                        retrieval_reasons.append("CORRECTION")

                    candidates.append({
                        "candidate_type": "MESSAGE",
                        "message_id": message["message_id"],
                        "sender": message["sender"],
                        "retrieval_reasons": retrieval_reasons,
                    })

            elif (
                    message.get("sender") == "bot"
                    and has_linguistic_reference
            ):
                candidates.append({
                    "candidate_type": "MESSAGE",
                    "message_id": message["message_id"],
                    "sender": message["sender"],
                    "retrieval_reasons": [
                        "LINGUISTIC_REFERENCE"
                    ],
                })

        return {
            "candidates": candidates,
        }

    @staticmethod
    def _is_substantive_user_message(message: dict) -> bool:
        if message.get("sender") != "user":
            return False

        text = message.get("text", "").strip()

        if not text:
            return False

        normalized_text = text.lower().strip()
        normalized_text = re.sub(r"[^\w\s]", "", normalized_text)
        normalized_text = re.sub(r"\s+", " ", normalized_text)

        non_substantive_messages = {
            "iya",
            "ya",
            "betul",
            "benar",
            "oke",
            "ok",
            "sip",
            "siap",
            "terima kasih",
            "makasih",
            "oke silakan",
            "ok silakan",
            "ya silakan",
            "iya silakan",
            "iya benar",
            "ya benar",
            "iya betul",
            "ya betul",
            "betul sekali",
            "benar sekali",
        }

        return normalized_text not in non_substantive_messages

    @staticmethod
    def _validate_input(
            payload: dict,
            detected_patterns: list[dict] | None,
    ) -> None:

        if not isinstance(payload, dict):
            raise TypeError("Payload harus berupa dictionary.")

        if "current_message" not in payload:
            raise ValueError("Field current_message tidak ditemukan.")

        if not isinstance(payload["current_message"], dict):
            raise TypeError("current_message harus berupa dictionary.")

        if "conversation_context" not in payload:
            raise ValueError("Field conversation_context tidak ditemukan.")

        if not isinstance(payload["conversation_context"], dict):
            raise TypeError(
                "conversation_context harus berupa dictionary."
            )

        previous_messages = payload["conversation_context"].get(
            "previous_messages",
            [],
        )

        if not isinstance(previous_messages, list):
            raise TypeError("previous_messages harus berupa list.")

        if detected_patterns is not None and not isinstance(
                detected_patterns,
                list,
        ):
            raise TypeError("detected_patterns harus berupa list.")

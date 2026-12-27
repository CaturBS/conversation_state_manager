import string


class DialogActRecognizer:
    """Mengenali action percakapan dari pola + keadaan context.

    Nama action sama dengan dialogue act LLM (12 action inti),
    supaya jalur non-LLM bisa dibandingkan berdampingan.
    OUT_OF_SCOPE, ASK_KNOWLEDGE, dan UNCLEAR tidak diputuskan di
    sini; tidak ada pola yang cocok berarti dialog_acts kosong.
    """

    PUNCTUATION = string.punctuation + "…–—"

    # Emoji persetujuan/penolakan/penutup: pola kata tidak
    # menangkapnya, padahal user wajar menjawab rangkuman
    # konfirmasi dengan 👍 dan menutup dengan 🙏.
    CONFIRM_EMOJI = ("👍", "👌", "✅", "✔", "☑")
    REJECT_EMOJI = ("👎", "❌", "✖")
    CLOSING_EMOJI = ("🙏",)

    def recognize(self, payload):
        self._validate_input(payload)
        recognizers = [
            self._recognize_greeting,
            self._recognize_cancel,
            self._recognize_confirm,
            self._recognize_reject,
            self._recognize_correction,
            self._recognize_new_request,
            self._recognize_ask_status,
            self._recognize_add_information,
            self._recognize_answer_question,
            self._recognize_closing,
        ]
        dialog_acts = []
        for recognizer in recognizers:
            result = recognizer(payload)
            if result:
                dialog_acts.extend(result)
        return {"dialog_acts": dialog_acts}

    def _patterns(self, payload, category):
        return [
            pattern
            for pattern in payload["detected_patterns"]
            if pattern.get("category") == category
        ]

    def _is_standalone(self, text, pattern):
        before = text[: pattern["start"]]
        after = text[pattern["end"] :]
        return all(
            char.isspace() or char in self.PUNCTUATION
            for char in before + after
        )

    def _has_active_task(self, payload):
        return bool(payload["conversation_context"].get("active_intent"))

    def _last_bot_question(self, payload):
        return payload["conversation_context"].get("last_bot_question") or {}

    def _recognize_greeting(self, payload):
        text = payload["current_message"]["text"]
        for pattern in self._patterns(payload, "GREETING_EXPRESSION"):
            if self._is_standalone(text, pattern):
                return [self._build_dialog_act("GREETING", [pattern])]
        return []

    def _recognize_cancel(self, payload):
        if not self._has_active_task(payload):
            return []
        patterns = self._patterns(payload, "CANCEL_EXPRESSION")
        if patterns:
            return [self._build_dialog_act("CANCEL_REQUEST", patterns)]
        return []

    def _recognize_confirm(self, payload):
        if self._last_bot_question(payload).get("type") != "confirmation":
            return []
        text = payload["current_message"]["text"]
        if any(emoji in text for emoji in self.CONFIRM_EMOJI):
            return [self._build_dialog_act("CONFIRM", [])]
        for pattern in self._patterns(payload, "AFFIRMATIVE_EXPRESSION"):
            if self._is_standalone(text, pattern):
                return [self._build_dialog_act("CONFIRM", [pattern])]
        return []

    def _recognize_reject(self, payload):
        if self._last_bot_question(payload).get("type") != "confirmation":
            return []
        text = payload["current_message"]["text"]
        if any(emoji in text for emoji in self.REJECT_EMOJI):
            return [self._build_dialog_act("REJECT", [])]
        for pattern in self._patterns(payload, "NEGATIVE_EXPRESSION"):
            if self._is_standalone(text, pattern):
                return [self._build_dialog_act("REJECT", [pattern])]
        return []

    def _recognize_correction(self, payload):
        context = payload["conversation_context"]
        if not self._has_active_task(payload) or not context.get("filled_slots"):
            return []
        patterns = self._patterns(payload, "CORRECTION_EXPRESSION")
        if patterns:
            return [self._build_dialog_act("CORRECT_INFORMATION", patterns)]
        # Negasi lokasi: "bukan di Jalan Gatot Subroto bang,
        # lokasinya di Jalan Setia Budi" adalah koreksi, dan
        # lokasi yang benar adalah yang sesudah negasi.
        text = payload["current_message"]["text"].lower()
        location = self._patterns(payload, "LOCATION_FRAGMENT")
        if location and (
            "bukan di" in text or "bukan jalan" in text
        ):
            return [
                self._build_dialog_act(
                    "CORRECT_INFORMATION", location
                )
            ]
        return []

    def _recognize_new_request(self, payload):
        request = self._patterns(payload, "REQUEST_EXPRESSION")
        permission = self._patterns(payload, "PERMISSION_QUESTION")
        location = self._patterns(payload, "LOCATION_FRAGMENT")
        if request or (permission and location):
            return [
                self._build_dialog_act(
                    "NEW_REQUEST", request + permission + location
                )
            ]
        # Lokasi disebut duluan sebelum kegiatannya:
        # "lokasinya di Jalan Cemara Barat" sebagai pesan
        # pertama adalah awal permintaan, bukan UNCLEAR.
        if location and not self._has_active_task(payload):
            return [
                self._build_dialog_act("NEW_REQUEST", location)
            ]
        return []

    def _recognize_ask_status(self, payload):
        patterns = self._patterns(payload, "STATUS_QUESTION")
        if patterns:
            return [self._build_dialog_act("ASK_STATUS", patterns)]
        return []

    def _recognize_add_information(self, payload):
        if not self._has_active_task(payload):
            return []
        location = self._patterns(payload, "LOCATION_FRAGMENT")
        addition = self._patterns(payload, "ADDITION_EXPRESSION")
        if location or addition:
            return [
                self._build_dialog_act("ADD_INFORMATION", location + addition)
            ]
        return []

    def _recognize_answer_question(self, payload):
        question = self._last_bot_question(payload)
        if question.get("type") != "slot_question":
            return []
        return [
            self._build_dialog_act(
                "ANSWER_QUESTION", [], target=question.get("slot")
            )
        ]

    def _recognize_closing(self, payload):
        # Terima kasih/penutup bukan sapaan pembuka: jangan
        # dibalas selamat datang. Emoji penutup saja (😊🙏)
        # juga penutup, selama tidak ada kata lain yang
        # membawa permintaan.
        patterns = self._patterns(payload, "CLOSING_EXPRESSION")
        if patterns:
            return [self._build_dialog_act("CLOSING", patterns)]
        text = payload["current_message"]["text"]
        has_words = any(char.isalnum() for char in text)
        if not has_words and any(
            emoji in text for emoji in self.CLOSING_EMOJI
        ):
            return [self._build_dialog_act("CLOSING", [])]
        return []

    def _validate_input(self, payload):
        if not isinstance(payload, dict):
            raise TypeError("payload must be a dictionary")
        required_fields = {
            "current_message",
            "conversation_context",
            "detected_patterns",
            "candidates",
        }
        missing_fields = required_fields - payload.keys()
        if missing_fields:
            raise ValueError(
                f"Missing required fields: {sorted(missing_fields)}"
            )
        current_message = payload["current_message"]
        if not isinstance(current_message, dict):
            raise TypeError("current_message must be a dictionary")
        if "message_id" not in current_message:
            raise ValueError("current_message.message_id is required")
        if not isinstance(current_message.get("text"), str):
            raise TypeError("current_message.text must be a string")
        conversation_context = payload["conversation_context"]
        if not isinstance(conversation_context, dict):
            raise TypeError("conversation_context must be a dictionary")
        if "active_intent" not in conversation_context:
            raise ValueError("conversation_context.active_intent is required")
        if "status" not in conversation_context:
            raise ValueError("conversation_context.status is required")
        if not isinstance(conversation_context.get("filled_slots"), dict):
            raise TypeError(
                "conversation_context.filled_slots must be a dictionary"
            )
        if not isinstance(conversation_context.get("missing_slots"), list):
            raise TypeError(
                "conversation_context.missing_slots must be a list"
            )
        if not isinstance(payload["detected_patterns"], list):
            raise TypeError("detected_patterns must be a list")
        if not isinstance(payload["candidates"], list):
            raise TypeError("candidates must be a list")

    def _build_dialog_act(
        self,
        act,
        evidence=None,
        target=None,
        related_message_ids=None,
        method="RULE",
        interpretation_method="RULE",
    ):
        return {
            "act": act,
            "target": target,
            "related_message_ids": related_message_ids or [],
            "evidence": evidence or [],
            "method": method,
            "interpretation_method": interpretation_method,
        }

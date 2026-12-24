class InterpretationStatusEvaluator:

    def evaluate(self, payload):
        self._validate_input(payload)

        result = self._evaluate_uncertainty(payload)
        if result is not None:
            return result

        result = self._evaluate_reference(payload)
        if result is not None:
            return result

        result = self._evaluate_contrast(payload)
        if result is not None:
            return result

        return {
            "interpretation_status": None,
            "method": "RULE",
            "evidence": []
        }

    def _validate_input(self, payload):
        if not isinstance(payload, dict):
            raise TypeError("payload must be a dict")

        current_message = payload.get("current_message")
        if not isinstance(current_message, dict):
            raise TypeError("current_message must be a dict")

        if "message_id" not in current_message:
            raise ValueError("current_message.message_id is required")

        if not isinstance(current_message.get("text"), str):
            raise TypeError("current_message.text must be a string")

        conversation_context = payload.get("conversation_context")
        if not isinstance(conversation_context, dict):
            raise TypeError("conversation_context must be a dict")

        filled_slots = conversation_context.get("filled_slots", {})
        if not isinstance(filled_slots, dict):
            raise TypeError("filled_slots must be a dict")

        missing_slots = conversation_context.get("missing_slots", [])
        if not isinstance(missing_slots, list):
            raise TypeError("missing_slots must be a list")

        detected_patterns = payload.get("detected_patterns")
        if not isinstance(detected_patterns, list):
            raise TypeError("detected_patterns must be a list")

        dialog_acts = payload.get("dialog_acts")
        if not isinstance(dialog_acts, list):
            raise TypeError("dialog_acts must be a list")

        candidates = payload.get("candidates")
        if not isinstance(candidates, list):
            raise TypeError("candidates must be a list")


    def _evaluate_uncertainty(self, payload):
        detected_patterns = payload.get("detected_patterns", [])

        uncertainty_patterns = [
            pattern
            for pattern in detected_patterns
            if pattern.get("category") == "UNCERTAINTY_EXPRESSION"
        ]

        if not uncertainty_patterns:
            return None

        return {
            "interpretation_status": "NOT_CONCLUSIVE",
            "method": "RULE",
            "evidence": [
                {
                    "rule": "UNCERTAINTY_EXPRESSION",
                    "patterns": [
                        pattern.get("matched_text")
                        for pattern in uncertainty_patterns
                    ]
                }
            ]
        }

    def _evaluate_reference(self, payload):
        reference_patterns = [
            pattern
            for pattern in payload["detected_patterns"]
            if pattern["category"] == "REFERENCE_EXPRESSION"
        ]

        if not reference_patterns:
            return None

        return {
            "interpretation_status": "NOT_CONCLUSIVE",
            "method": "RULE",
            "evidence": [
                {
                    "rule": "REFERENCE_EXPRESSION",
                    "patterns": [
                        pattern["matched_text"]
                        for pattern in reference_patterns
                    ]
                }
            ]
        }

    def _evaluate_contrast(self, payload):
        contrast_patterns = [
            pattern
            for pattern in payload["detected_patterns"]
            if pattern["category"] == "CONTRAST_EXPRESSION"
        ]

        if not contrast_patterns:
            return None

        return {
            "interpretation_status": "NOT_CONCLUSIVE",
            "method": "RULE",
            "evidence": [
                {
                    "rule": "CONTRAST_EXPRESSION",
                    "patterns": [
                        pattern["matched_text"]
                        for pattern in contrast_patterns
                    ]
                }
            ]
        }
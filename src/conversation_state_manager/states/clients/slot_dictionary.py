"""Client slot_dictionary: ekstraksi slot dari kamus trigram."""

import os

from conversation_state_manager.states.clients.http_client import (
    post_json,
)


def extract(text: str, slots: list[str]) -> dict:
    url = os.getenv(
        "SLOT_DICTIONARY_URL",
        "http://localhost:18104/api/v1/dictionary/extract",
    ).strip()
    timeout = float(
        os.getenv("SLOT_DICTIONARY_TIMEOUT", "10").strip()
    )
    return post_json(
        "slot_dictionary",
        url,
        {"text": text, "slots": slots},
        timeout_seconds=timeout,
    )

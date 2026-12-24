"""Client slot_extraction: pengambil nilai slot dari pesan user.

Request dua field yang sama: current_message +
conversation_context. Service menentukan slot yang dicari dari
active_intent di context.
"""

import os

from conversation_state_manager.states.clients.http_client import (
    post_json,
)


def extract(payload: dict) -> dict:
    url = os.getenv(
        "SLOT_EXTRACTION_URL",
        "http://localhost:18103/api/v1/slot-extraction/",
    ).strip()
    timeout = float(
        os.getenv("SLOT_EXTRACTION_TIMEOUT", "120").strip()
    )
    return post_json(
        "slot_extraction", url, payload, timeout_seconds=timeout
    )

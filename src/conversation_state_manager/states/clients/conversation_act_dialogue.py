"""Client conversation_act_dialogue: penentu action user.

Request hanya dua field: current_message + conversation_context
(hasil context_interpreter dan intent classification sudah ada di
dalam context).
"""

import os

from conversation_state_manager.states.clients.http_client import (
    post_json,
)


def decide(payload: dict) -> dict:
    url = os.getenv(
        "CONVERSATION_ACT_DIALOGUE_URL",
        "http://localhost:18102/api/v1/dialogue-act/",
    ).strip()
    timeout = float(
        os.getenv("CONVERSATION_ACT_DIALOGUE_TIMEOUT", "120").strip()
    )
    return post_json(
        "conversation_act_dialogue", url, payload, timeout_seconds=timeout
    )

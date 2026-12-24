"""Client context_interpreter: interpretasi konteks berbasis rule.

Dipanggil langsung oleh InterpretMessageState:

    from conversation_state_manager.states.clients import (
        context_interpreter,
    )
    response = context_interpreter.interpret(payload)

Payload: ``current_message`` + ``conversation_context``. Respons:
``detected_patterns``, ``candidates``, ``dialog_acts``,
``interpretation_status``, ``method``, ``evidence``.
"""

import os

from conversation_state_manager.states.clients.http_client import (
    post_json,
)


def interpret(payload: dict) -> dict:
    url = os.getenv(
        "CONTEXT_INTERPRETER_URL",
        "http://localhost:18100/api/v1/interpreter/",
    ).strip()
    timeout = float(
        os.getenv("CONTEXT_INTERPRETER_TIMEOUT", "10").strip()
    )
    return post_json(
        "context_interpreter", url, payload, timeout_seconds=timeout
    )

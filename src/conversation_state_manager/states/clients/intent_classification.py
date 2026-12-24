"""Client intent_classification: klasifikasi intent (Qwen).

Dipanggil langsung oleh InterpretMessageState, paralel dengan
context_interpreter. State memberi payload yang sama
(``current_message`` + ``conversation_context``), tapi API-nya
sendiri minta bentuk lain::

    {
        "request_id": "api-test-001",
        "messages": [{"message_id": "msg-001", "text": "..."}],
    }

Penerjemahannya di sini, state tidak perlu tahu. Responsnya
``{"request_id", "status": "success", "results": [...]}``.
"""

import json
import os
import traceback
from pathlib import Path

from conversation_state_manager.states.clients.http_client import (
    post_json,
)




def classify(payload: dict) -> dict:
    url = os.getenv(
        "INTENT_CLASSIFICATION_URL",
        "http://localhost:18101/api/v1/inference/",
    ).strip()
    timeout = float(
        os.getenv("INTENT_CLASSIFICATION_TIMEOUT", "30").strip()
    )
    current_message = payload.get("current_message") or {}
    request = {
        "request_id": f"req-{current_message.get('message_id')}",
        "messages": [
            {
                "message_id": current_message.get("message_id"),
                "text": current_message.get("text"),
            }
        ],
    }

    try:
        result = post_json(
            "intent_classification", url, request, timeout_seconds=timeout
        )
    except Exception:
        # Exception-nya ikut ditulis ke file, lalu dilempar lagi
        # supaya step tetap FAILED seperti seharusnya.
        _write_log(traceback.format_exc())
        raise

    _write_log(json.dumps(result, ensure_ascii=False, indent=2))
    return result


def _write_log(text: str) -> None:
    # Ditangkap ke file saja (log server terlalu ramai). Path
    # absolut dari root proyek supaya tidak nyasar mengikuti folder
    # kerja uvicorn/PyCharm; bisa diganti lewat env.
    log_file = Path(
        os.getenv(
            "INTENT_CLASSIFICATION_LOG_FILE",
            str(
                Path(__file__).resolve().parents[4]
                / "intent_classification.txt"
            ),
        ).strip()
    )
    with open(log_file, "a", encoding="utf-8") as f:
        f.write(text)
        f.write("\n")

"""Helper POST JSON untuk service eksternal yang dipanggil state.

Sekalian jadi interceptor: setiap panggilan REST API dari state
dicatat (nama service, URL, request, response/error, status,
durasi) selama capture aktif. ConversationExecutionService
menyalakan capture sebelum step jalan dan menyimpannya ke
history event_data["api_calls"], jadi Flutter viewer dan SSE
stream bisa menampilkannya.
"""

import contextvars
import logging
import time
from datetime import datetime, timezone

import httpx

logger = logging.getLogger(__name__)

# Satu client dipakai bersama; trust_env=False supaya traffic
# internal tidak lewat proxy dari env.
_client = httpx.Client(trust_env=False)

# Daftar panggilan step yang sedang jalan. ContextVar supaya
# conversation yang jalan bersamaan tidak saling mencampur
# catatannya. Panggilan paralel lewat ThreadPoolExecutor harus
# dibungkus contextvars.copy_context().run supaya capture-nya
# ikut terbawa ke thread pekerja.
_current_calls: contextvars.ContextVar[list | None] = (
    contextvars.ContextVar("api_calls", default=None)
)


def start_capture() -> None:
    _current_calls.set([])


def stop_capture() -> list:
    calls = _current_calls.get() or []
    _current_calls.set(None)
    return calls


def _record(call: dict) -> None:
    calls = _current_calls.get()
    if calls is not None:
        calls.append(call)


def post_json(
    name: str,
    url: str,
    payload: dict,
    timeout_seconds: float = 10.0,
) -> dict:
    """POST ``payload`` sebagai JSON ke ``url``, kembalikan dict.

    Error dibuat jelas menyebut service, URL, dan status — bukan
    traceback httpx mentah di log coordinator. Step yang gagal
    karena ini akan FAILED, sesuai perilaku state pada umumnya.
    Berhasil atau gagal, panggilannya dicatat interceptor.
    """
    started = time.monotonic()
    call = {
        "name": name,
        "url": url,
        "request": payload,
        "started_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        response = _client.post(
            url, json=payload, timeout=timeout_seconds
        )
    except httpx.HTTPError as error:
        call["error"] = str(error)
        call["duration_ms"] = round(
            (time.monotonic() - started) * 1000
        )
        _record(call)
        raise RuntimeError(
            f"Service '{name}' tidak terjangkau di {url}: {error}"
        ) from error

    call["status_code"] = response.status_code
    call["duration_ms"] = round((time.monotonic() - started) * 1000)

    if response.status_code != 200:
        call["response"] = response.text[:2000]
        _record(call)
        raise RuntimeError(
            f"Service '{name}' di {url} membalas "
            f"HTTP {response.status_code}: {response.text[:500]}"
        )

    try:
        data = response.json()
    except ValueError as error:
        call["response"] = response.text[:2000]
        _record(call)
        raise RuntimeError(
            f"Service '{name}' di {url} membalas bukan JSON: "
            f"{response.text[:500]}"
        ) from error

    if not isinstance(data, dict):
        call["response"] = data
        _record(call)
        raise RuntimeError(
            f"Service '{name}' di {url} harus mengembalikan "
            f"objek JSON, dapat {type(data).__name__}."
        )

    call["response"] = data
    _record(call)
    logger.debug("Service '%s' OK (%s)", name, url)
    return data

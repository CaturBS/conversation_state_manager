import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from conversation_state_manager.api.dependencies import (
    database,
    execution_coordinator_service,
)
from conversation_state_manager.api.exception_handlers import (
    api_exception_handler,
)
from conversation_state_manager.api.exceptions import ApiException
from conversation_state_manager.api.routers.health import router as health_router
from conversation_state_manager.api.routers.conversations import router as conversations_router
from conversation_state_manager.api.routers.messages import router as messages_router
from conversation_state_manager.api.routers.conversation_events import (
    router as conversation_events_router,
)
from conversation_state_manager.api.routers.replies import router as replies_router
from conversation_state_manager.api.routers.viewer_stream import (
    router as viewer_stream_router,
)
from conversation_state_manager.api.routers.viewer_api_calls import (
    router as viewer_api_calls_router,
)
from conversation_state_manager.api.routers import simulation

# Without this, logger.info/debug calls (especially the coordinator's
# scan summaries) go nowhere and only warnings surface, without
# timestamps. LOG_LEVEL=DEBUG shows every scan, including empty ones.
# Both the name (DEBUG) and the number (10) are accepted.
def _log_level() -> int:
    raw = os.getenv("LOG_LEVEL", "INFO").strip()
    if raw.isdigit():
        return int(raw)
    return getattr(logging, raw.upper(), logging.INFO)


logging.basicConfig(
    level=_log_level(),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Reuse the single coordinator built in dependencies.py (it already
    # holds the execution service). Do not construct another one here:
    # a second coordinator would have no execution service and would
    # never see the same in-memory event as the messages router.
    coordinator = execution_coordinator_service

    app.state.execution_coordinator = coordinator

    await coordinator.start()

    try:
        yield
    finally:
        await coordinator.stop()

app = FastAPI(
    lifespan=lifespan,
    title="Conversation State Manager",
    version="0.1.0",
)

# Viewer yang disajikan FastAPI same-origin, tidak butuh CORS.
# Ini untuk debug Flutter dari servernya sendiri (origin beda,
# port acak): izinkan localhost/127.0.0.1 port berapa pun.
# Jangan dibuka ke origin umum sebelum ada auth.
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers raise ApiException for expected errors (e.g. a chat_id
# reused with different content -> 409). Without this handler those
# surface as a plain 500 "Internal Server Error" and the status code
# and message are lost. (api/main.py registers the same handler, but
# that app has no routers and is not the one uvicorn runs.)
app.add_exception_handler(ApiException, api_exception_handler)


app.include_router(health_router)
app.include_router(conversations_router)
app.include_router(messages_router)
app.include_router(replies_router)
app.include_router(simulation.router)
# SSE stream jalannya state per conversation: bukan mode debug.
# V1 tanpa auth; nanti perlu auth khusus sebelum dibuka ke luar.
app.include_router(conversation_events_router)
app.include_router(viewer_stream_router)
app.include_router(viewer_api_calls_router)

# Viewer Flutter (API + static build di /viewer): bukan mode
# debug, selalu terdaftar seperti SSE stream. V1 tanpa auth;
# nanti perlu auth khusus sebelum dibuka ke luar, karena context
# mentah bisa berisi data pribadi.
from pathlib import Path

from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from conversation_state_manager.api.routers.viewer import (
    router as viewer_router,
)

app.include_router(viewer_router)

_viewer_dir = Path(__file__).parent / "static" / "viewer"
if _viewer_dir.is_dir():

    async def _viewer_headers(request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/viewer"):
            response.headers[
                "Cross-Origin-Opener-Policy"
            ] = "same-origin"
            response.headers[
                "Cross-Origin-Embedder-Policy"
            ] = "require-corp"
            # Viewer dev: jangan cache build lama. Tanpa ini
            # browser/service worker Flutter menyajikan build
            # sebelumnya sesudah rebuild, seolah perubahan
            # tidak masuk. Hapus header ini nanti setelah
            # viewer stabil dan tidak diubah-ubah lagi.
            response.headers["Cache-Control"] = "no-cache"
        return response

    app.add_middleware(
        BaseHTTPMiddleware, dispatch=_viewer_headers
    )
    app.mount(
        "/viewer",
        StaticFiles(directory=_viewer_dir, html=True),
        name="viewer",
    )
else:
    logger.warning(
        "Viewer static build not found at %s; run "
        "build_viewer.sh to build the Flutter viewer.",
        _viewer_dir,
    )

# Debug endpoints (manual coordinator scan trigger) hanya bila
# diaktifkan eksplisit; jangan dibuka di production.
if os.getenv("DEBUG_ENDPOINTS", "").strip() == "1":
    from conversation_state_manager.api.routers.debug import (
        router as debug_router,
    )

    app.include_router(debug_router)
    logger.warning("Debug endpoints enabled (DEBUG_ENDPOINTS=1).")

@app.on_event("shutdown")
def shutdown():
    database.dispose()

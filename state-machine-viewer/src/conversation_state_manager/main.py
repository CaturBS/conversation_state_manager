import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

from conversation_state_manager.api.dependencies import (
    database,
    execution_coordinator_service,
)
from conversation_state_manager.api.routers.health import router as health_router
from conversation_state_manager.api.routers.conversations import router as conversations_router
from conversation_state_manager.api.routers.messages import router as messages_router
from conversation_state_manager.api.routers.replies import router as replies_router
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


app.include_router(health_router)
app.include_router(conversations_router)
app.include_router(messages_router)
app.include_router(replies_router)
app.include_router(simulation.router)

# Debug endpoints (manual coordinator scan trigger) exist only when
# explicitly enabled; never expose them in production. The Flutter
# state-machine viewer (its API and its static build under /viewer)
# is guarded the same way: it exposes raw context and debug actions.
if os.getenv("DEBUG_ENDPOINTS", "").strip() == "1":
    from pathlib import Path

    from fastapi.staticfiles import StaticFiles
    from starlette.middleware.base import BaseHTTPMiddleware

    from conversation_state_manager.api.routers.debug import (
        router as debug_router,
    )
    from conversation_state_manager.api.routers.viewer import (
        router as viewer_router,
    )

    app.include_router(debug_router)
    app.include_router(viewer_router)

    # The Flutter web (WASM) build, copied here by build_viewer.sh.
    # Served same-origin so the viewer calls the API with relative
    # paths and no CORS is needed.
    _viewer_dir = Path(__file__).parent / "static" / "viewer"
    if _viewer_dir.is_dir():

        async def _viewer_headers(request, call_next):
            response = await call_next(request)
            if request.url.path.startswith("/viewer"):
                # Cross-origin isolation lets the WASM renderer use
                # multiple threads; without it Flutter still runs,
                # single-threaded.
                response.headers[
                    "Cross-Origin-Opener-Policy"
                ] = "same-origin"
                response.headers[
                    "Cross-Origin-Embedder-Policy"
                ] = "require-corp"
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

    logger.warning("Debug endpoints enabled (DEBUG_ENDPOINTS=1).")

@app.on_event("shutdown")
def shutdown():
    database.dispose()

"""Debug endpoints, registered only when DEBUG_ENDPOINTS=1.

The coordinator normally runs on timers (notify + debounce + periodic
scan), which makes breakpoint debugging a matter of luck. These
endpoints make it deterministic:

- GET  /debug/coordinator       what config is this worker running?
- POST /debug/coordinator/scan  run exactly one scan pass now and
                                return what it did

Typical debug session: COORDINATOR_STARTUP_DELAY=0,
COORDINATOR_POLL_INTERVAL=3600 (no periodic scans), LOG_LEVEL=DEBUG,
DEBUG_ENDPOINTS=1, single uvicorn worker. Send a message, then trigger
the scan manually -- breakpoints in _scan_pending / execute_step hit
exactly when you ask, not whenever a timer fires.
"""

from fastapi import APIRouter, Request

router = APIRouter(prefix="/debug", tags=["Debug"])


@router.get("/coordinator")
def coordinator_info(request: Request):
    coordinator = request.app.state.execution_coordinator
    return {
        "worker_id": str(coordinator.worker_id),
        "startup_delay_seconds": coordinator.startup_delay_seconds,
        "poll_interval_seconds": coordinator.poll_interval_seconds,
        "debounce_seconds": coordinator.debounce_seconds,
        "batch_limit": coordinator.batch_limit,
        "max_steps_per_conversation": (
            coordinator.max_steps_per_conversation
        ),
        "running": coordinator._task is not None
        and not coordinator._task.done(),
    }


@router.post("/coordinator/scan")
async def coordinator_scan(request: Request):
    coordinator = request.app.state.execution_coordinator
    outcomes = await coordinator.process_pending()
    return {"outcomes": outcomes}

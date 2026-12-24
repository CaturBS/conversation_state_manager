"""SSE stream jalannya state untuk satu conversation.

Sumbernya database saja: endpoint ini memantau baris baru di
``conversation_history`` untuk conversation yang diminta dan
mengalirkannya sebagai Server-Sent Events. Tidak ada event bus di
memori, jadi kejadian dari worker mana pun terlihat, dan tidak ada
yang perlu diubah di coordinator/execution service.

Satu session hanya boleh memantau satu conversation: permintaan
stream baru dengan ``session_id`` yang sama memutus stream
sebelumnya. Flutter viewer mengirim session_id tetap selama halaman
dibuka, jadi memilih conversation lain otomatis memutus stream
conversation sebelumnya di sisi server juga.

Bukan mode debug: selalu terdaftar. V1 tanpa auth; nanti perlu
auth khusus sebelum dibuka ke luar.
"""

import asyncio
import json
import os
import uuid

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from conversation_state_manager.api.dependencies import database
from conversation_state_manager.models.conversation_history import (
    ConversationHistory,
)
from conversation_state_manager.models.conversation_state import (
    ConversationState,
)

router = APIRouter(tags=["Conversation Events"])

# session_id -> event pemutus stream yang sedang jalan.
_active_streams: dict[str, asyncio.Event] = {}


def _poll_interval() -> float:
    return float(
        os.getenv("DEBUG_EVENTS_POLL_INTERVAL", "0.5").strip()
    )


def _snapshot(conversation_id: uuid.UUID) -> dict:
    with database.session_factory() as session:
        conversation = session.get(ConversationState, conversation_id)
        last_sequence = session.scalar(
            select(ConversationHistory.sequence_no)
            .where(
                ConversationHistory.conversation_id == conversation_id
            )
            .order_by(ConversationHistory.sequence_no.desc())
            .limit(1)
        )
        return {
            "conversation_id": str(conversation_id),
            "current_state_id": (
                conversation.current_state_id if conversation else None
            ),
            "status": (
                conversation.status.value
                if conversation and conversation.status
                else None
            ),
            "last_sequence_no": last_sequence or 0,
        }


def _new_history(conversation_id: uuid.UUID, after_sequence: int):
    with database.session_factory() as session:
        rows = session.scalars(
            select(ConversationHistory)
            .where(
                ConversationHistory.conversation_id == conversation_id,
                ConversationHistory.sequence_no > after_sequence,
            )
            .order_by(ConversationHistory.sequence_no)
        ).all()
        return [
            {
                "conversation_id": str(row.conversation_id),
                "sequence_no": row.sequence_no,
                "event_type": row.event_type,
                "state_id": row.state_id,
                "next_state_id": row.next_state_id,
                "status": row.status,
                "context_before": row.context_before,
                "context_after": row.context_after,
                "result": row.result,
                "event_data": row.event_data,
                "started_at": (
                    row.started_at.isoformat() if row.started_at else None
                ),
                "completed_at": (
                    row.completed_at.isoformat()
                    if row.completed_at
                    else None
                ),
            }
            for row in rows
        ]


def _sse(event: str, data: dict, event_id=None) -> str:
    lines = []
    if event_id is not None:
        lines.append(f"id: {event_id}")
    lines.append(f"event: {event}")
    lines.append(
        "data: " + json.dumps(data, ensure_ascii=False, default=str)
    )
    return "\n".join(lines) + "\n\n"


@router.get("/conversations/{conversation_id}/events")
async def conversation_events(
    conversation_id: uuid.UUID,
    request: Request,
    session_id: str | None = None,
):
    # Session yang sama minta conversation lain: putus stream lama.
    cancel = asyncio.Event()
    if session_id:
        previous = _active_streams.get(session_id)
        if previous is not None:
            previous.set()
        _active_streams[session_id] = cancel

    async def stream():
        try:
            snapshot = await asyncio.to_thread(
                _snapshot, conversation_id
            )
            last_sequence = snapshot["last_sequence_no"]
            yield _sse("snapshot", snapshot, event_id=last_sequence)

            idle_seconds = 0.0
            while not cancel.is_set():
                if await request.is_disconnected():
                    break

                rows = await asyncio.to_thread(
                    _new_history, conversation_id, last_sequence
                )
                for row in rows:
                    last_sequence = row["sequence_no"]
                    yield _sse(
                        "state_execution", row, event_id=last_sequence
                    )
                if rows:
                    idle_seconds = 0.0
                else:
                    idle_seconds += _poll_interval()
                    if idle_seconds >= 15:
                        idle_seconds = 0.0
                        yield ": ping\n\n"

                await asyncio.sleep(_poll_interval())
        finally:
            if session_id and _active_streams.get(session_id) is cancel:
                del _active_streams[session_id]

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )

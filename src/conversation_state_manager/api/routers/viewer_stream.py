"""Stream viewer satu arah: daftar conversation + conversation aktif.

Flutter membuka GET /viewer/stream sekali. Backend yang polling
database; client hanya menerima event saat ada perubahan:

- ``stream_opened``: berisi stream_id sesi ini.
- ``conversation_list_snapshot``: daftar awal + jumlahnya.
- ``conversation_list_changed``: jumlah/isi daftar berubah.
- ``active_conversation_changed``: conversation aktif dipilih,
  diganti, dilepas (null), atau hilang dari database.
- ``active_snapshot``: keadaan conversation aktif saat dipilih.
- ``state_execution``: baris history baru conversation aktif.
- ``reply_sent``: reply baru terkirim ke user di conversation
  aktif, berisi teks reply + context terakhir conversation.
  Inilah pengganti reply debug di chat: context dilihat di
  viewer, bukan di bubble user.

Conversation aktif diatur lewat REST biasa, bukan lewat stream
(stream satu arah server ke client):

    POST /viewer/streams/{stream_id}/active-conversation
    {"conversation_id": "..."}   atau {"conversation_id": null}

Tidak ada conversation aktif adalah keadaan yang sah: keadaan awal
stream dan sesudah dilepas. Saat itu stream hanya membawa
perubahan daftar.

Sesi stream disimpan di memori proses (satu instance state
manager). Koneksi putus = sesi dibuang; sambung ulang berarti
stream_id baru dan snapshot baru. V1 tanpa auth, jaringan
pengembangan saja.
"""

import asyncio
import json
import os
import uuid

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import func, select

from conversation_state_manager.api.dependencies import database
from conversation_state_manager.models.conversation_history import (
    ConversationHistory,
)
from conversation_state_manager.repositories.message_repository import (
    MessageRepository,
)
from conversation_state_manager.models.conversation_state import (
    ConversationState,
)
from conversation_state_manager.models.reply_message import (
    ReplyMessage,
)
from conversation_state_manager.models.reply_stream import ReplyStream

router = APIRouter(tags=["Viewer Stream"])

# stream_id -> {"active_conversation_id": UUID | None}
_sessions: dict[str, dict] = {}


class ActiveConversationRequest(BaseModel):
    conversation_id: uuid.UUID | None = None


def _poll_interval() -> float:
    return float(
        os.getenv("VIEWER_STREAM_POLL_INTERVAL", "1.0").strip()
    )


def _sse(event: str, data: dict) -> str:
    return (
        f"event: {event}\n"
        "data: "
        + json.dumps(data, ensure_ascii=False, default=str)
        + "\n\n"
    )


def _title(text: str | None, limit: int = 40) -> str | None:
    if not text:
        return None
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + " ..."


def _list_snapshot() -> dict:
    with database.session_factory() as session:
        message_repository = MessageRepository(session)
        rows = session.scalars(
            select(ConversationState).order_by(
                ConversationState.updated_at.desc()
            ).limit(100)
        ).all()
        count = session.scalar(
            select(func.count()).select_from(ConversationState)
        )
        return {
            "count": count or 0,
            "conversations": [
                {
                    "conversation_id": str(row.conversation_id),
                    "current_state_id": row.current_state_id,
                    "status": (
                        row.status.value if row.status else None
                    ),
                    "version": row.version,
                    "updated_at": (
                        row.updated_at.isoformat()
                        if row.updated_at
                        else None
                    ),
                    "title": row.title
                    or _title(
                        message_repository.first_message_text(
                            row.conversation_id
                        )
                    ),
                }
                for row in rows
            ],
        }


def _list_signature(snapshot: dict) -> tuple:
    return (
        snapshot["count"],
        tuple(
            (c["conversation_id"], c["version"], c["status"])
            for c in snapshot["conversations"]
        ),
    )


def _active_snapshot(conversation_id: uuid.UUID) -> dict | None:
    with database.session_factory() as session:
        conversation = session.get(ConversationState, conversation_id)
        if conversation is None:
            return None
        last_sequence = session.scalar(
            select(ConversationHistory.sequence_no)
            .where(
                ConversationHistory.conversation_id == conversation_id
            )
            .order_by(ConversationHistory.sequence_no.desc())
            .limit(1)
        )
        last_reply = _last_reply(session, conversation_id)
        return {
            "conversation_id": str(conversation_id),
            "current_state_id": conversation.current_state_id,
            "status": (
                conversation.status.value
                if conversation.status
                else None
            ),
            "last_sequence_no": last_sequence or 0,
            # Context terakhir + reply terakhir, supaya panel
            # context viewer langsung terisi saat conversation
            # dipilih, tidak menunggu reply berikutnya.
            "context": conversation.context or {},
            "version": conversation.version,
            "last_reply": last_reply,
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


def _reply_dict(row, stream, conversation) -> dict:
    return {
        "conversation_id": str(stream.conversation_id),
        "chat_id": stream.chat_id,
        "reply_id": str(row.id),
        "sequence_no": row.sequence_no,
        "type": row.type,
        "text": row.text,
        "stream_status": stream.status,
        "created_at": (
            row.created_at.isoformat() if row.created_at else None
        ),
        # Context terakhir conversation saat reply ini terlihat:
        # reply dan context_after commit dalam transaksi step yang
        # sama, jadi ini context pada saat reply dikirim (atau
        # lebih baru kalau step berikutnya sudah commit duluan).
        "context": (conversation.context or {}) if conversation else {},
        "current_state_id": (
            conversation.current_state_id if conversation else None
        ),
        "version": conversation.version if conversation else None,
    }


def _last_reply(session, conversation_id: uuid.UUID) -> dict | None:
    row = session.scalars(
        select(ReplyMessage)
        .join(ReplyStream, ReplyMessage.stream_id == ReplyStream.id)
        .where(ReplyStream.conversation_id == conversation_id)
        .order_by(
            ReplyStream.chat_id.desc(),
            ReplyMessage.sequence_no.desc(),
        )
        .limit(1)
    ).first()
    if row is None:
        return None
    stream = session.get(ReplyStream, row.stream_id)
    conversation = session.get(ConversationState, conversation_id)
    return _reply_dict(row, stream, conversation)


def _new_replies(
    conversation_id: uuid.UUID,
    after_chat_id: int | None,
    after_sequence_no: int | None,
):
    """Reply conversation aktif sesudah watermark (chat_id, seq)."""
    with database.session_factory() as session:
        rows = session.scalars(
            select(ReplyMessage)
            .join(
                ReplyStream,
                ReplyMessage.stream_id == ReplyStream.id,
            )
            .where(ReplyStream.conversation_id == conversation_id)
            .order_by(
                ReplyStream.chat_id,
                ReplyMessage.sequence_no,
            )
        ).all()
        conversation = session.get(
            ConversationState, conversation_id
        )
        result = []
        for row in rows:
            stream = session.get(ReplyStream, row.stream_id)
            if after_chat_id is not None and (
                stream.chat_id < after_chat_id
                or (
                    stream.chat_id == after_chat_id
                    and row.sequence_no <= (after_sequence_no or 0)
                )
            ):
                continue
            result.append(_reply_dict(row, stream, conversation))
        return result


@router.post("/viewer/streams/{stream_id}/active-conversation")
def set_active_conversation(
    stream_id: str, body: ActiveConversationRequest
):
    session = _sessions.get(stream_id)
    if session is None:
        raise HTTPException(
            status_code=404, detail="Stream tidak ditemukan"
        )
    session["active_conversation_id"] = body.conversation_id
    return {
        "stream_id": stream_id,
        "active_conversation_id": (
            str(body.conversation_id) if body.conversation_id else None
        ),
    }


@router.get("/viewer/stream")
async def viewer_stream(request: Request):
    stream_id = str(uuid.uuid4())
    session = {"active_conversation_id": None}
    _sessions[stream_id] = session

    async def stream():
        try:
            yield _sse("stream_opened", {"stream_id": stream_id})
            snapshot = await asyncio.to_thread(_list_snapshot)
            signature = _list_signature(snapshot)
            yield _sse("conversation_list_snapshot", snapshot)

            active_id = None
            last_sequence = 0
            reply_watermark = (None, None)
            idle_seconds = 0.0
            while True:
                if await request.is_disconnected():
                    break
                sent = False

                # Conversation aktif berubah lewat REST?
                wanted = session["active_conversation_id"]
                if wanted != active_id:
                    previous_id = active_id
                    active_id = wanted
                    last_sequence = 0
                    reply_watermark = (None, None)
                    yield _sse(
                        "active_conversation_changed",
                        {
                            "active_conversation_id": (
                                str(active_id) if active_id else None
                            ),
                            # Client memakai ini untuk membedakan
                            # pelepasan conversation yang sedang
                            # dipilihnya dari gema pelepasan lama
                            # sesudah dia pindah pilihan.
                            "previous_conversation_id": (
                                str(previous_id)
                                if previous_id
                                else None
                            ),
                        },
                    )
                    sent = True
                    if active_id is not None:
                        snap = await asyncio.to_thread(
                            _active_snapshot, active_id
                        )
                        if snap is None:
                            # Hilang dari database: kosongkan sendiri.
                            session["active_conversation_id"] = None
                            disappeared_id = active_id
                            active_id = None
                            yield _sse(
                                "active_conversation_changed",
                                {
                                    "active_conversation_id": None,
                                    "previous_conversation_id": str(
                                        disappeared_id
                                    ),
                                },
                            )
                        else:
                            last_sequence = snap["last_sequence_no"]
                            last_reply = snap.get("last_reply") or {}
                            reply_watermark = (
                                last_reply.get("chat_id"),
                                last_reply.get("sequence_no"),
                            )
                            yield _sse("active_snapshot", snap)

                # Daftar conversation berubah?
                snapshot = await asyncio.to_thread(_list_snapshot)
                new_signature = _list_signature(snapshot)
                if new_signature != signature:
                    signature = new_signature
                    yield _sse(
                        "conversation_list_changed", snapshot
                    )
                    sent = True

                # Event baru di conversation aktif?
                if active_id is not None:
                    rows = await asyncio.to_thread(
                        _new_history, active_id, last_sequence
                    )
                    for row in rows:
                        last_sequence = row["sequence_no"]
                        yield _sse("state_execution", row)
                        sent = True
                        api_call = (row.get("event_data") or {}).get(
                            "api_call"
                        )
                        if api_call:
                            yield _sse(
                                "api_call",
                                {
                                    "conversation_id": row[
                                        "conversation_id"
                                    ],
                                    "state_id": row["state_id"],
                                    "sequence_no": row["sequence_no"],
                                    **api_call,
                                },
                            )

                    replies = await asyncio.to_thread(
                        _new_replies,
                        active_id,
                        reply_watermark[0],
                        reply_watermark[1],
                    )
                    for reply in replies:
                        reply_watermark = (
                            reply["chat_id"],
                            reply["sequence_no"],
                        )
                        yield _sse("reply_sent", reply)
                        sent = True

                if sent:
                    idle_seconds = 0.0
                else:
                    idle_seconds += _poll_interval()
                    if idle_seconds >= 15:
                        idle_seconds = 0.0
                        yield ": ping\n\n"

                await asyncio.sleep(_poll_interval())
        finally:
            _sessions.pop(stream_id, None)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )

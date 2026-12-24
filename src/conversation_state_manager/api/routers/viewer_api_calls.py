"""Daftar record panggilan service untuk halaman viewer tersendiri.

Sumbernya event_data["api_call"] di conversation_history yang
sudah dicatat interceptor tiap state. Tidak ada tabel baru dan
tidak ada pencatatan baru; endpoint ini murni membaca.

GET /viewer/api-calls?limit=100&service=...&conversation_id=...

Nilai ``service`` dicocokkan dengan field ``name`` di record
api_call (mis. "context_interpreter", "intent_classification",
"conversation_act_dialogue"), sesuai yang ditulis http_client.
"""

import uuid

from fastapi import APIRouter, Query
from sqlalchemy import select

from conversation_state_manager.api.dependencies import database
from conversation_state_manager.models.conversation_history import (
    ConversationHistory,
)

router = APIRouter(tags=["Viewer API Calls"])


@router.get("/viewer/api-calls")
def list_api_calls(
    limit: int = Query(default=100, ge=1, le=500),
    service: str | None = None,
    conversation_id: uuid.UUID | None = None,
):
    # Filter api_call dan nama service di database (JSONB), supaya
    # limit berarti jumlah panggilan yang dikembalikan, bukan
    # jumlah baris history yang sempat dipindai.
    api_call = ConversationHistory.event_data["api_call"]
    query = (
        select(ConversationHistory)
        .where(api_call.astext.is_not(None))
        .order_by(ConversationHistory.started_at.desc())
        .limit(limit)
    )
    if service:
        query = query.where(
            ConversationHistory.api_service_name == service
        )
    if conversation_id is not None:
        query = query.where(
            ConversationHistory.conversation_id == conversation_id
        )

    with database.session_factory() as session:
        rows = session.scalars(query).all()

    calls = []
    for row in rows:
        record = (row.event_data or {}).get("api_call")
        if not record:
            continue
        calls.append(
            {
                # started_at dari record adalah waktu panggilan
                # dimulai; itu yang ditampilkan halaman viewer.
                **record,
                "conversation_id": str(row.conversation_id),
                "state_id": row.state_id,
                "sequence_no": row.sequence_no,
            }
        )
    return {"count": len(calls), "api_calls": calls}

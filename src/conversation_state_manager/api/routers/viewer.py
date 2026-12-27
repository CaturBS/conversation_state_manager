"""Read/action API for the Flutter state-machine viewer.

Registered only when DEBUG_ENDPOINTS=1 (see main.py), together with
the debug router and the static viewer mount. Everything here is
generic: the viewer renders whatever states are registered and
whatever shape each conversation's context has, so these endpoints
return raw metadata and raw context instead of a fixed schema.

- GET  /states                          state metadata for the diagram
- GET  /conversations                   conversation list
- POST /conversations                   create a new conversation
- GET  /conversations/{id}              detail incl. context
- GET  /conversations/{id}/messages     incoming messages
- GET  /conversations/{id}/chat         transcript user + bot

Sending a test message reuses POST /messages (the viewer suggests a
chat_id, the user may edit it), stepping reuses
POST /conversations/{id}/step, history reuses
GET /conversations/{id}/history, and coordinator actions live in the
debug router.
"""

import uuid
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from conversation_state_manager.api.dependencies import (
    get_db,
    state_registry,
)
from conversation_state_manager.enums.conversation_status import (
    ConversationStatus,
)
from conversation_state_manager.repositories import (
    ConversationStateRepository,
    ConversationWaitingStateRepository,
    MessageRepository,
)

router = APIRouter(tags=["Viewer"])


def _title(text: str | None, limit: int = 90) -> str | None:
    """Judul conversation dari pesan pertama, dipotong + "..."."""
    if not text:
        return None
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + " ..."


def _iso(value) -> str | None:
    return value.isoformat() if value is not None else None


@router.get("/states")
def list_states():
    """State metadata the viewer draws its diagram from."""
    return {
        "states": [
            {
                "id": state_class.state_id,
                "name": getattr(
                    state_class, "name", state_class.state_id
                ),
                "description": getattr(state_class, "description", ""),
                "is_initial": bool(
                    getattr(state_class, "is_initial", False)
                ),
                "possible_next_states": list(
                    getattr(state_class, "possible_next_states", [])
                ),
                "parent": getattr(state_class, "parent", None),
                "is_interface": getattr(state_class, "is_interface", False),
                "interface_to": getattr(state_class, "interface_to", None),
                "context_operations": list(
                    getattr(state_class, "context_operations", [])
                ),
            }
            for state_class in state_registry.get_all()
        ]
    }


@router.get("/conversations")
def list_conversations(
    limit: int = Query(default=30, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    q: str = Query(default=""),
    session: Session = Depends(get_db),
):
    """Conversations, most recently updated first.

    Conversations that have messages but no state row yet (the
    coordinator has not scanned them) are included with
    ``status: null`` so a stuck first message is visible instead of
    silently absent.
    """
    state_repository = ConversationStateRepository(session)
    message_repository = MessageRepository(session)

    conversations = []
    seen: set[UUID] = set()
    for row in state_repository.list_all(limit=500):
        seen.add(row.conversation_id)
        conversations.append(
            {
                "conversation_id": str(row.conversation_id),
                "current_state_id": row.current_state_id,
                "status": row.status.value if row.status else None,
                "version": row.version,
                "last_chat_id": message_repository.max_chat_id(
                    row.conversation_id
                ),
                "updated_at": _iso(row.updated_at),
                "title": row.title
                or _title(
                    message_repository.first_message_text(
                        row.conversation_id
                    )
                ),
            }
        )

    for conversation_id in (
        message_repository.conversation_ids_with_messages()
    ):
        if conversation_id in seen:
            continue
        conversations.append(
            {
                "conversation_id": str(conversation_id),
                "current_state_id": None,
                "status": None,
                "version": None,
                "last_chat_id": message_repository.max_chat_id(
                    conversation_id
                ),
                "updated_at": None,
                "title": _title(
                    message_repository.first_message_text(
                        conversation_id
                    )
                ),
            }
        )

    needle = q.strip().lower()
    if needle:
        conversations = [
            c
            for c in conversations
            if needle in (c["title"] or "").lower()
            or needle in (c["current_state_id"] or "").lower()
            or needle in (c["status"] or "").lower()
        ]
    total = len(conversations)
    page = conversations[offset : offset + limit]
    return {
        "conversations": page,
        "total": total,
        "has_more": offset + limit < total,
    }


@router.post("/conversations", status_code=201)
def create_conversation(session: Session = Depends(get_db)):
    """Create a conversation at the initial state, ready for messages."""
    conversation_id = uuid.uuid4()
    repository = ConversationStateRepository(session)
    repository.create(
        conversation_id=conversation_id,
        initial_state_id=state_registry.get_initial_state_id(),
        context={},
    )
    session.commit()
    return {"conversation_id": str(conversation_id)}


@router.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: UUID,
    session: Session = Depends(get_db),
):
    state_repository = ConversationStateRepository(session)
    message_repository = MessageRepository(session)
    waiting_repository = ConversationWaitingStateRepository(session)

    row = state_repository.get(conversation_id)
    last_chat_id = message_repository.max_chat_id(conversation_id)

    if row is None and last_chat_id is None:
        raise HTTPException(
            status_code=404, detail="Unknown conversation"
        )

    waiting = waiting_repository.get(conversation_id)
    return {
        "conversation_id": str(conversation_id),
        "current_state_id": row.current_state_id if row else None,
        "status": row.status.value if row and row.status else None,
        "version": row.version if row else None,
        # Raw context, whatever shape it has; the viewer renders it
        # as a generic JSON tree.
        "context": row.context if row else {},
        "last_chat_id": last_chat_id,
        "title": (row.title if row else None)
        or _title(message_repository.first_message_text(conversation_id)),
        "waiting_cursor_message_id": (
            str(waiting.last_processed_message_id)
            if waiting and waiting.last_processed_message_id
            else None
        ),
        "created_at": _iso(row.created_at) if row else None,
        "updated_at": _iso(row.updated_at) if row else None,
    }


@router.get("/conversations/{conversation_id}/messages")
def list_messages(
    conversation_id: UUID,
    session: Session = Depends(get_db),
):
    message_repository = MessageRepository(session)
    messages = message_repository.list_by_conversation(conversation_id)
    return {
        "messages": [
            {
                "message_id": str(message.message_id),
                "chat_id": message.chat_id,
                "seq": message.seq,
                "content": message.content,
                "created_at": _iso(message.created_at),
            }
            for message in messages
        ]
    }


@router.get("/conversations/{conversation_id}/chat")
def get_chat(
    conversation_id: UUID,
    session: Session = Depends(get_db),
):
    """Transcript satu conversation: pesan user + reply bot.

    Digabung per chat_id (satu giliran = satu chat_id): pesan
    user dulu, lalu reply bot urut sequence_no. Untuk panel
    chat viewer; reply baru juga datang lewat event reply_sent.
    """
    from sqlalchemy import select

    from conversation_state_manager.models.reply_message import (
        ReplyMessage,
    )
    from conversation_state_manager.models.reply_stream import (
        ReplyStream,
    )

    message_repository = MessageRepository(session)
    items = []
    for message in message_repository.list_by_conversation(
        conversation_id
    ):
        items.append(
            {
                "chat_id": message.chat_id,
                "sender": "user",
                "sequence_no": 0,
                "text": message.content,
                "created_at": _iso(message.created_at),
            }
        )
    rows = session.execute(
        select(ReplyMessage, ReplyStream.chat_id)
        .join(
            ReplyStream,
            ReplyMessage.stream_id == ReplyStream.id,
        )
        .where(ReplyStream.conversation_id == conversation_id)
        .order_by(
            ReplyStream.chat_id, ReplyMessage.sequence_no
        )
    ).all()
    for reply, chat_id in rows:
        items.append(
            {
                "chat_id": chat_id,
                "sender": "bot",
                "sequence_no": reply.sequence_no,
                "text": reply.text,
                "created_at": _iso(reply.created_at),
            }
        )
    items.sort(
        key=lambda item: (
            item["chat_id"],
            0 if item["sender"] == "user" else 1,
            item["sequence_no"],
        )
    )
    return {"conversation_id": str(conversation_id), "items": items}


@router.get("/coordinator")
def coordinator_info(request: Request):
    """Info coordinator untuk header viewer (baca saja)."""
    coordinator = request.app.state.execution_coordinator
    return {
        "worker_id": str(coordinator.worker_id),
        "poll_interval_seconds": coordinator.poll_interval_seconds,
        "running": coordinator._task is not None
        and not coordinator._task.done(),
    }


@router.post("/conversations/{conversation_id}/retry")
def retry_conversation(
    conversation_id: UUID,
    request: Request,
    session: Session = Depends(get_db),
):
    """Operator retry: jalankan ulang percakapan FAILED pending
    sekarang juga, tanpa menunggu jadwal retry otomatis."""
    repository = ConversationStateRepository(session)
    row = repository.get(conversation_id)
    if row is None:
        raise HTTPException(
            status_code=404, detail="Unknown conversation"
        )
    retry_info = (row.context or {}).get("_pending_retry")
    if row.status is not ConversationStatus.FAILED or not retry_info:
        raise HTTPException(
            status_code=409,
            detail="Conversation is not failed pending",
        )
    row.status = ConversationStatus.RUNNING
    row.current_state_id = retry_info["state_id"]
    session.commit()
    coordinator = getattr(
        request.app.state, "execution_coordinator", None
    )
    if coordinator is not None:
        coordinator.notify()
    return {"conversation_id": str(conversation_id), "status": "RUNNING"}

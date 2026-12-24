"""Tests untuk API viewer state machine (DEBUG_ENDPOINTS=1).

Memakai SQLite; pesan disisipkan via raw SQL karena messages.seq
adalah kolom IDENTITY Postgres yang tidak bisa digenerate SQLite
(keterbatasan yang sudah diketahui, bukan bug).
"""

import os
import tempfile
import uuid

_db_path = os.path.join(tempfile.mkdtemp(), "viewer-test.db")
os.environ["DATABASE_URL"] = f"sqlite:///{_db_path}"
os.environ["DEBUG_ENDPOINTS"] = "1"
os.environ["COORDINATOR_STARTUP_DELAY"] = "0"
os.environ["COORDINATOR_POLL_INTERVAL"] = "3600"
os.environ["COORDINATOR_DEBOUNCE"] = "3600"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from conversation_state_manager.database import Database
from conversation_state_manager.main import app
from conversation_state_manager.models.base import Base
import conversation_state_manager.models  # noqa: F401  (register tables)


@pytest.fixture(scope="module")
def client():
    database = Database()
    Base.metadata.create_all(database.engine)
    database.dispose()
    with TestClient(app) as test_client:
        yield test_client


def _insert_message(conversation_id: uuid.UUID, chat_id: int, seq: int):
    database = Database()
    with database.engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO messages (message_id, conversation_id,"
                " chat_id, content, seq)"
                " VALUES (:mid, :cid, :chat_id, :content, :seq)"
            ),
            {
                "mid": uuid.uuid4().hex,
                "cid": conversation_id.hex,
                "chat_id": chat_id,
                "content": "Lokasi di Medan Johor ini masuk zona apa?",
                "seq": seq,
            },
        )
    database.dispose()


def test_list_states(client):
    response = client.get("/states")
    assert response.status_code == 200
    states = {s["id"]: s for s in response.json()["states"]}
    assert states["accept_message"]["is_initial"] is True
    assert states["accept_message"]["possible_next_states"] == [
        "interpret_message"
    ]
    assert "interpret_message" in states


def test_create_and_list_conversations(client):
    created = client.post("/conversations")
    assert created.status_code == 201
    conversation_id = created.json()["conversation_id"]

    # Conversation with a message but no state row yet must be visible.
    orphan_id = uuid.uuid4()
    _insert_message(orphan_id, chat_id=1, seq=1)

    response = client.get("/conversations")
    assert response.status_code == 200
    by_id = {
        c["conversation_id"]: c
        for c in response.json()["conversations"]
    }
    assert by_id[conversation_id]["status"] == "RUNNING"
    assert by_id[conversation_id]["current_state_id"] == "accept_message"
    assert by_id[str(orphan_id)]["status"] is None
    assert by_id[str(orphan_id)]["last_chat_id"] == 1


def test_conversation_detail_and_messages(client):
    conversation_id = client.post("/conversations").json()[
        "conversation_id"
    ]
    _insert_message(uuid.UUID(conversation_id), chat_id=7, seq=2)

    detail = client.get(f"/conversations/{conversation_id}")
    assert detail.status_code == 200
    body = detail.json()
    assert body["context"] == {}
    assert body["last_chat_id"] == 7
    assert body["waiting_cursor_message_id"] is None

    messages = client.get(f"/conversations/{conversation_id}/messages")
    assert messages.status_code == 200
    assert [m["chat_id"] for m in messages.json()["messages"]] == [7]


def test_unknown_conversation_404(client):
    response = client.get(f"/conversations/{uuid.uuid4()}")
    assert response.status_code == 404


def test_manual_scan_processes_message_only_conversation(client):
    orphan_id = uuid.uuid4()
    _insert_message(orphan_id, chat_id=1, seq=3)

    response = client.post("/debug/coordinator/scan")
    assert response.status_code == 200
    outcomes = {
        o["conversation_id"]: o for o in response.json()["outcomes"]
    }
    # Row created at initial state, message accepted, then SUSPEND
    # because no downstream state is wired yet.
    assert outcomes[str(orphan_id)]["status"] == "WAITING"

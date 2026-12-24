import os
from collections.abc import Generator
from sqlalchemy.orm import Session

from conversation_state_manager.database import Database
from conversation_state_manager.engine.registry_setup import (
    create_state_registry,
)
from conversation_state_manager.services.conversation_execution_service import ConversationExecutionService
from conversation_state_manager.services.execution_coordinator_service import ExecutionCoordinatorService
from conversation_state_manager.services.reply_store_service import ReplyStoreService
from conversation_state_manager.services.message_ingestion_service import MessageIngestionService

database = Database()

state_registry = create_state_registry()

reply_store_service = ReplyStoreService(
    session_factory=database.session_factory,
)

message_ingestion_service = MessageIngestionService(
    session_factory=database.session_factory,
)

# State memanggil service eksternal langsung lewat package
# states.clients (mis. context_interpreter), jadi tidak ada lagi
# dict services yang disuntik dari sini.
conversation_execution_service = ConversationExecutionService(
    session_factory=database.session_factory,
    registry=state_registry,
)

# Created after the execution service: the coordinator drives it, so
# it must receive the already-built instance. There is exactly one
# coordinator (this module-level instance); main.py must reuse it
# instead of constructing another one.
#
# Timing is env-configurable mainly for debugging: in dev set
# COORDINATOR_STARTUP_DELAY=0 so the first scan runs immediately
# instead of after 60 seconds, and COORDINATOR_POLL_INTERVAL to a
# large value if you want scans to happen only via notify or the
# manual debug trigger (POST /debug/coordinator/scan).
execution_coordinator_service = ExecutionCoordinatorService(
    session_factory=database.session_factory,
    execution_service=conversation_execution_service,
    state_registry=state_registry,
    startup_delay_seconds=float(
        os.getenv("COORDINATOR_STARTUP_DELAY", "60")
    ),
    poll_interval_seconds=float(
        os.getenv("COORDINATOR_POLL_INTERVAL", "5")
    ),
    debounce_seconds=float(os.getenv("COORDINATOR_DEBOUNCE", "0.2")),
)


def get_db() -> Generator[Session, None, None]:
    session = database.get_session()

    try:
        yield session
    finally:
        session.close()


def get_execution_service() -> ConversationExecutionService:
    return conversation_execution_service


def get_reply_store_service() -> ReplyStoreService:
    return reply_store_service


def get_message_ingestion_service() -> MessageIngestionService:
    return message_ingestion_service

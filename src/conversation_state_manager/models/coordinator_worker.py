import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from conversation_state_manager.models import Base


class CoordinatorWorker(Base):
    """One row per live coordinator worker process.

    ``worker_id`` is generated fresh every time a worker process
    starts, so a row from a previous restart is never the same worker
    again -- it is stale data, not a resume point. That is why the
    coordinator only trusts rows whose ``updated_at`` is recent (see
    ``CoordinatorWorkerRepository.purge_stale``) and scans from the
    *smallest* ``last_seen_seq`` across all live workers: the slowest
    live worker has not seen anything past that point, so starting
    there cannot skip a message for anyone.

    ``last_seen_seq`` is the largest message ``seq`` this worker has
    *seen* in a scan, not the largest it has *processed*. Processing
    progress lives per conversation (``ConversationState`` status and
    ``ConversationWaitingState.last_processed_message_id``); this row
    only moves the shared scan window forward.
    """

    __tablename__ = "coordinator_workers"

    worker_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    last_seen_seq: Mapped[int | None] = mapped_column(
        BigInteger(),
        nullable=True,
    )

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

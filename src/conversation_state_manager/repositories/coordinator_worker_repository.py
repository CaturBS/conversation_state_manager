import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from conversation_state_manager.models.coordinator_worker import (
    CoordinatorWorker,
)


class CoordinatorWorkerRepository:
    """Persist one ``coordinator_workers`` row per worker process."""

    def __init__(self, session: Session):
        self.session = session

    def register(self, worker_id: uuid.UUID) -> CoordinatorWorker:
        """Insert a row for a worker that just started."""
        now = datetime.now(timezone.utc)
        worker = CoordinatorWorker(
            worker_id=worker_id,
            last_seen_seq=None,
            started_at=now,
            updated_at=now,
        )
        self.session.add(worker)
        self.session.flush()
        return worker

    def touch(
        self,
        worker_id: uuid.UUID,
        last_seen_seq: int | None,
    ) -> CoordinatorWorker:
        """Mark a worker alive and advance its ``last_seen_seq``.

        ``last_seen_seq`` never moves backwards for a worker. A
        ``None`` value only refreshes ``updated_at`` (the worker is
        alive but saw no new messages). A missing row is re-created,
        so a worker whose row was purged while it was down can
        recover by touching again.
        """
        worker = self.session.get(CoordinatorWorker, worker_id)
        if worker is None:
            worker = self.register(worker_id)

        now = datetime.now(timezone.utc)
        if last_seen_seq is not None and (
            worker.last_seen_seq is None
            or last_seen_seq > worker.last_seen_seq
        ):
            worker.last_seen_seq = last_seen_seq
        worker.updated_at = now
        self.session.flush()
        return worker

    def purge_stale(self, stale_after_seconds: float) -> int:
        """Delete rows not updated within ``stale_after_seconds``.

        A row stops being updated when its worker process dies or the
        server restarts -- and since ``worker_id`` is regenerated on
        every restart, that row can never become live again. Deleting
        it is what lets the shared scan window (the minimum
        ``last_seen_seq`` across live workers) move forward after a
        restart instead of staying stuck at a dead worker's value.
        Returns the number of rows deleted.
        """
        cutoff = datetime.now(timezone.utc) - timedelta(
            seconds=stale_after_seconds
        )
        result = self.session.execute(
            delete(CoordinatorWorker).where(
                CoordinatorWorker.updated_at < cutoff
            )
        )
        return result.rowcount or 0

    def get_min_last_seen_seq(self) -> int | None:
        """Smallest ``last_seen_seq`` across all rows, or ``None``.

        ``None`` means no worker has seen a message yet (all rows are
        ``NULL``, or there are no rows at all): the next scan starts
        from the beginning. SQL ``MIN`` ignores ``NULL`` values, so a
        brand-new worker does not drag the window back on its own --
        but as long as *any* live worker has ``NULL``, the caller must
        treat the result as ``None``; see the coordinator, which
        checks for a ``NULL`` row explicitly before using the minimum.
        """
        statement = select(func.min(CoordinatorWorker.last_seen_seq))
        return self.session.scalar(statement)

    def has_unseen_worker(self) -> bool:
        """Whether any row still has ``last_seen_seq IS NULL``."""
        statement = select(CoordinatorWorker.worker_id).where(
            CoordinatorWorker.last_seen_seq.is_(None)
        )
        return self.session.scalar(statement) is not None

    def delete(self, worker_id: uuid.UUID) -> None:
        """Delete one worker's row (graceful shutdown)."""
        worker = self.session.get(CoordinatorWorker, worker_id)
        if worker is not None:
            self.session.delete(worker)
            self.session.flush()

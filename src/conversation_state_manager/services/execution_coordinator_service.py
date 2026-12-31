"""Background coordinator that drives conversations to their next stop.

The coordinator is a dispatcher, not an executor. It does not read
message content, decide replies, or touch conversation context. Its
only job is to notice conversations with new messages and run them
through ``ConversationExecutionService.execute_step`` until each one
reaches WAITING, COMPLETED or FAILED.

Triggering is twofold: ``notify()`` wakes the coordinator quickly after
``POST /messages``, and a periodic scan is the safety net, because in
production a message ingested by one worker only notifies that
worker's coordinator -- the other workers never see the event.
"""

import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone
from collections import defaultdict
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from conversation_state_manager.enums.conversation_status import (
    ConversationStatus,
)
from conversation_state_manager.repositories import MessageRepository
from conversation_state_manager.repositories.conversation_state_repository import (
    ConcurrentUpdateError,
    ConversationStateRepository,
)
from conversation_state_manager.repositories.conversation_waiting_state_repository import (
    ConversationWaitingStateRepository,
)
from conversation_state_manager.repositories.coordinator_worker_repository import (
    CoordinatorWorkerRepository,
)
from conversation_state_manager.services.conversation_execution_service import (
    ConversationExecutionService,
    ConversationNotFoundError,
)

logger = logging.getLogger(__name__)


class ExecutionCoordinatorService:
    """Drive conversations with pending messages until they stop.

    :param session_factory: SQLAlchemy session factory used for the
        coordinator's own (read-only) scans. Execution itself uses the
        execution service's own sessions and transactions.
    :param execution_service: Service that executes one state step for
        a conversation and persists the outcome.
    :param debounce_seconds: Wait after a notify before scanning, so a
        burst of messages is handled in one pass.
    :param poll_interval_seconds: How often to scan even without a
        notify, as a safety net for missed notifies and restarts.
    :param batch_limit: Maximum messages to consider in one scan.
    :param max_steps_per_conversation: Maximum ``execute_step`` calls
        for one conversation in one pass. A conversation that is still
        RUNNING afterwards is picked up again on the next scan.
    :param startup_delay_seconds: Wait after ``start()`` before the
        first scan. ``worker_id`` is regenerated on every restart, so
        rows from the previous run are stale by definition; the delay
        gives every new worker time to register, and the first scan
        purges rows not updated within ``stale_after_seconds``, so the
        shared scan window is computed over live workers only.
    :param stale_after_seconds: A worker row not updated within this
        long is dead (its process died or the server restarted) and
        is purged before the scan window is computed. Keeping it
        would pin the window at a dead worker's ``last_seen_seq``
        forever.
    :param state_registry: Registry used to find the initial state
        (the one state with ``is_initial = True``) when a conversation
        has messages but no ``ConversationState`` row yet. If it is
        ``None`` or no initial state is registered, such conversations
        are skipped with a warning, as before -- row creation simply
        stays inactive until the initial state is registered.
    """

    def __init__(
        self,
        session_factory: sessionmaker,
        execution_service: ConversationExecutionService,
        *,
        debounce_seconds: float = 0.2,
        poll_interval_seconds: float = 5.0,
        batch_limit: int = 100,
        max_steps_per_conversation: int = 100,
        startup_delay_seconds: float = 0.0,
        stale_after_seconds: float = 60.0,
        state_registry=None,
    ):
        self.session_factory = session_factory
        self.execution_service = execution_service
        self.state_registry = state_registry
        self.debounce_seconds = debounce_seconds
        self.poll_interval_seconds = poll_interval_seconds
        self.batch_limit = batch_limit
        self.max_steps_per_conversation = max_steps_per_conversation
        self.startup_delay_seconds = startup_delay_seconds
        self.stale_after_seconds = stale_after_seconds

        # Fresh identity for this process only. It is regenerated on
        # every restart, so rows keyed by it from a previous run must
        # never be reused -- see purge_stale in the worker repository.
        self.worker_id = uuid.uuid4()

        self._event = asyncio.Event()
        # Event loop tempat coordinator berjalan. Diisi di start().
        # Dipakai notify() yang dipanggil dari thread lain.
        self._loop = None
        self._task = None

    async def start(self):
        if self._task is not None and not self._task.done():
            return
        # Register before the startup delay, so the other workers
        # starting in the same restart can see this worker while
        # they wait out the delay.
        await asyncio.to_thread(self._register_worker_sync)
        self._loop = asyncio.get_running_loop()
        self._task = asyncio.create_task(self._run())

    async def stop(self):
        if self._task is None:
            return

        self._task.cancel()

        try:
            await self._task
        except asyncio.CancelledError:
            pass
        finally:
            self._task = None

        # Graceful shutdown: remove this worker's row now, so a
        # restart does not have to wait out the stale window to
        # forget it. A crash skips this and relies on purge_stale.
        await asyncio.to_thread(self._delete_worker_sync)

    def notify(self):
        """Bangunkan coordinator; aman dipanggil dari thread mana pun.

        Endpoint FastAPI bertipe ``def`` berjalan di thread pool,
        sedangkan ``asyncio.Event`` hanya aman diubah dari thread
        event loop. ``set()`` langsung dari thread lain tidak
        membangunkan loop, sehingga pesan baru baru terdeteksi saat
        timeout polling berikutnya. ``call_soon_threadsafe``
        menjadwalkan ``set()`` di loop dan membangunkannya.
        """
        loop = self._loop
        if loop is None or loop.is_closed():
            # Belum start atau sudah berhenti: scan berkala tetap
            # menemukan pesannya.
            return
        try:
            loop.call_soon_threadsafe(self._event.set)
        except RuntimeError:
            logger.debug("Coordinator loop closed; notify skipped.")

    async def _run(self):
        # Startup delay: let every worker in this restart register
        # before the first scan computes the shared window. Rows from
        # the previous run are purged on that first scan because
        # their worker_ids no longer exist.
        if self.startup_delay_seconds > 0:
            await asyncio.sleep(self.startup_delay_seconds)

        while True:
            try:
                try:
                    await asyncio.wait_for(
                        self._event.wait(),
                        timeout=self.poll_interval_seconds,
                    )
                except TimeoutError:
                    # No notify arrived: run the periodic safety scan.
                    pass

                self._event.clear()

                # Debounce interval: collapse a burst of notifies into
                # a single scan.
                await asyncio.sleep(self.debounce_seconds)

                outcomes = await self.process_pending()
                for outcome in outcomes:
                    logger.info(
                        "Coordinator drove conversation %s: "
                        "%d step(s), status %s%s",
                        outcome["conversation_id"],
                        outcome["steps"],
                        outcome["status"],
                        f", error: {outcome['error']}"
                        if outcome.get("error")
                        else "",
                    )
            except asyncio.CancelledError:
                raise
            except Exception:
                # Never let one failed scan kill the background loop.
                logger.exception("Execution coordinator scan failed.")
                await asyncio.sleep(self.poll_interval_seconds)

    # -- worker runtime state (sync, runs in a worker thread) --------

    def _register_worker_sync(self) -> None:
        """Insert this worker's row, best effort.

        If the ``coordinator_workers`` table does not exist yet (the
        migration has not been applied), log a warning and continue
        without runtime state: scans then start from the beginning.
        """
        try:
            with self.session_factory() as session:
                CoordinatorWorkerRepository(session).register(
                    self.worker_id
                )
                session.commit()
        except Exception:
            logger.exception(
                "Coordinator worker %s could not register; "
                "continuing without runtime state.",
                self.worker_id,
            )

    def _delete_worker_sync(self) -> None:
        try:
            with self.session_factory() as session:
                CoordinatorWorkerRepository(session).delete(self.worker_id)
                session.commit()
        except Exception:
            logger.exception(
                "Coordinator worker %s could not delete its row.",
                self.worker_id,
            )

    def _get_scan_start_seq_sync(self) -> int | None:
        """Purge stale workers and return the shared scan window.

        Returns the smallest ``last_seen_seq`` across live workers,
        or ``None`` to scan from the beginning when any live worker
        has not seen a message yet (``NULL``), when there are no
        rows, or when the runtime table is unavailable. ``None`` is
        always safe -- it only re-reads messages, and per-conversation
        status/cursors stop them being executed twice.
        """
        try:
            with self.session_factory() as session:
                repository = CoordinatorWorkerRepository(session)
                purged = repository.purge_stale(self.stale_after_seconds)
                if purged:
                    logger.info(
                        "Purged %d stale coordinator worker row(s).",
                        purged,
                    )
                if repository.has_unseen_worker():
                    session.commit()
                    return None
                min_seq = repository.get_min_last_seen_seq()
                session.commit()
                return min_seq
        except Exception:
            logger.exception(
                "Coordinator could not read worker runtime state; "
                "scanning from the beginning."
            )
            return None

    def _update_seen_seq_sync(self, max_seen_seq: int | None) -> None:
        """Advance this worker's ``last_seen_seq`` (best effort)."""
        try:
            with self.session_factory() as session:
                CoordinatorWorkerRepository(session).touch(
                    self.worker_id, max_seen_seq
                )
                session.commit()
        except Exception:
            logger.exception(
                "Coordinator worker %s could not update its "
                "last_seen_seq.",
                self.worker_id,
            )

    def _ensure_conversation_sync(
        self, conversation_id: UUID, initial_state_id: str
    ) -> bool:
        """Create a ``ConversationState`` row if it does not exist yet.

        The new row starts at the initial state, with an empty
        context and status RUNNING, so the conversation is driven in
        this same pass. Runs in its own session, after the scan
        session has closed, so creating the row never interferes
        with the messages just read. If another worker created the
        row first, the unique primary key raises ``IntegrityError``;
        that is not a failure -- the row is re-read and the
        conversation proceeds as an existing one. Returns ``True``
        when a row exists afterwards, ``False`` otherwise.
        """
        from sqlalchemy.exc import IntegrityError

        try:
            with self.session_factory() as session:
                repository = ConversationStateRepository(session)
                if repository.get(conversation_id) is not None:
                    return True
                from conversation_state_manager.repositories.message_repository import (
                    MessageRepository,
                    title_from_text,
                )

                repository.create(
                    conversation_id=conversation_id,
                    initial_state_id=initial_state_id,
                    context={},
                    title=title_from_text(
                        MessageRepository(
                            session
                        ).first_message_text(conversation_id)
                    ),
                )
                session.commit()
                return True
        except IntegrityError:
            # Another worker won the race; the row exists now.
            logger.debug(
                "Conversation %s was created by another worker.",
                conversation_id,
            )
            try:
                with self.session_factory() as session:
                    return (
                        ConversationStateRepository(session).get(
                            conversation_id
                        )
                        is not None
                    )
            except Exception:
                logger.exception(
                    "Could not re-read conversation %s after a "
                    "creation race.",
                    conversation_id,
                )
                return False
        except Exception:
            logger.exception(
                "Could not create conversation state for %s.",
                conversation_id,
            )
            return False

    # -- discovery (sync, runs in a worker thread) ---------------------

    def _scan_pending(self) -> list[UUID]:
        """Return conversation IDs that have work to do, in seq order.

        The scan window starts at the smallest ``last_seen_seq``
        across live workers (see ``_get_scan_start_seq_sync``), so a
        restart resumes from where the slowest live worker left off
        instead of always re-reading from ``seq`` 1 -- which also
        fixes the old behaviour where messages past ``batch_limit``
        could never be seen.

        A conversation is due when it is RUNNING (mid-flow, drive it
        until it stops) or WAITING with at least one message after its
        waiting cursor. COMPLETED and FAILED conversations are skipped,
        as are WAITING conversations with nothing new -- this is what
        stops the coordinator re-executing the same conversation on
        every scan. RUNNING conversations are also found by a direct
        status query, so a conversation that needed more steps than
        one pass allows is re-driven even though its messages are
        already behind the scan window. A conversation with messages
        but no ``ConversationState`` row yet gets its row created here, at
        the initial state from the registry, and is driven in this
        same pass; if no initial state is registered, it is skipped
        with a warning instead.
        """
        scan_start_seq = self._get_scan_start_seq_sync()

        # Resolve the initial state once per scan. A missing initial
        # state is not an error here -- it just means row creation
        # stays inactive until the initial state is registered.
        initial_state_id: str | None = None
        if self.state_registry is not None:
            try:
                initial_state_id = (
                    self.state_registry.get_initial_state_id()
                )
            except ValueError:
                logger.warning(
                    "No initial state is registered; conversations "
                    "without a state row will be skipped."
                )

        with self.session_factory() as session:
            message_repository = MessageRepository(session)
            state_repository = ConversationStateRepository(session)
            waiting_repository = ConversationWaitingStateRepository(session)

            messages = message_repository.list_after_seq(
                last_seq=scan_start_seq, limit=self.batch_limit
            )

            # Remember the largest seq seen as a plain int. The touch
            # happens after this session closes (below): committing
            # inside this session would expire the Message objects
            # just loaded and force a reload of their attributes.
            max_seen_seq = max(
                (message.seq for message in messages), default=None
            )

            messages_by_conversation: dict[UUID, list] = defaultdict(list)
            for message in messages:
                messages_by_conversation[message.conversation_id].append(
                    message
                )

            pending: list[UUID] = []
            missing: list[UUID] = []
            for conversation_id in messages_by_conversation:
                conversation = state_repository.get(conversation_id)
                if conversation is None:
                    # Do not create the row inside this read session:
                    # committing here would expire the Message objects
                    # just loaded. Collect it and create it after
                    # this session closes, below.
                    missing.append(conversation_id)
                    continue

                if conversation.status in (
                    ConversationStatus.COMPLETED,
                    ConversationStatus.FAILED,
                ):
                    continue

                if conversation.status is ConversationStatus.WAITING:
                    waiting_state = waiting_repository.get(conversation_id)
                    if waiting_state is None:
                        logger.warning(
                            "Skipping WAITING conversation %s: no "
                            "waiting-state record.",
                            conversation_id,
                        )
                        continue
                    # Only resume when a message arrived after the
                    # cursor the waiting state recorded.
                    remaining = message_repository.list_after(
                        conversation_id=conversation_id,
                        last_processed_message_id=(
                            waiting_state.last_processed_message_id
                        ),
                    )
                    if not remaining:
                        continue

                # RUNNING: drive it until it stops. WAITING with new
                # messages: resume it.
                pending.append(conversation_id)

            # Safety net: a RUNNING conversation must be driven until
            # it stops even when no new message arrived for it -- for
            # example when it needed more steps than one pass allows.
            # Its messages are already behind the scan window then,
            # so the message scan above cannot find it. RUNNING rows
            # are transient (they become WAITING/COMPLETED/FAILED),
            # so this query stays small.
            for conversation_id in state_repository.list_running_ids():
                if conversation_id not in pending:
                    pending.append(conversation_id)

            # Safety net for WAITING: a new message can fall
            # behind the scan window when a scan saw it while the
            # conversation was still RUNNING and advanced the
            # watermark past it. The message scan then never finds
            # the conversation again, so check every WAITING
            # conversation's cursor directly.
            # Retry percakapan FAILED yang reply-nya pending:
            # 5 menit di jam pertama, lalu 30 menit, batas 24 jam.
            now = datetime.now(timezone.utc)
            for conversation in state_repository.list_failed():
                retry_info = (conversation.context or {}).get(
                    "_pending_retry"
                )
                if not retry_info:
                    continue
                since = datetime.fromisoformat(retry_info["since"])
                last = datetime.fromisoformat(
                    retry_info["last_attempt_at"]
                )
                if now - since > timedelta(hours=24):
                    # Batas pending lewat: kirim balasan penutup,
                    # stream FAILED, metadata dibersihkan supaya
                    # tidak diproses lagi. Percakapan tetap FAILED
                    # untuk operator.
                    from conversation_state_manager.repositories.reply_message_repository import (
                        ReplyMessageRepository,
                    )
                    from conversation_state_manager.repositories.reply_stream_repository import (
                        ReplyStreamRepository,
                    )

                    stream_repository = ReplyStreamRepository(session)
                    stream = stream_repository.get_pending_by_conversation(
                        conversation.conversation_id
                    )
                    if stream is not None:
                        ReplyMessageRepository(session).create(
                            stream_id=stream.id,
                            type="TEXT",
                            text=(
                                "Maaf, pesan Anda belum berhasil "
                                "kami proses sampai saat ini. "
                                "Permintaan Anda akan ditangani "
                                "petugas kami."
                            ),
                        )
                        stream_repository.set_status(
                            stream.id, "FAILED"
                        )
                    context = dict(conversation.context or {})
                    context.pop("_pending_retry", None)
                    conversation.context = context
                    session.commit()
                    continue
                interval = (
                    timedelta(minutes=5)
                    if now - since <= timedelta(hours=1)
                    else timedelta(minutes=30)
                )
                if now - last >= interval:
                    conversation.status = ConversationStatus.RUNNING
                    conversation.current_state_id = retry_info["state_id"]
                    session.commit()
                    if conversation.conversation_id not in pending:
                        pending.append(conversation.conversation_id)

            for conversation_id in state_repository.list_waiting_ids():
                if conversation_id in pending:
                    continue
                waiting_state = waiting_repository.get(conversation_id)
                if waiting_state is None:
                    continue
                remaining = message_repository.list_after(
                    conversation_id=conversation_id,
                    last_processed_message_id=(
                        waiting_state.last_processed_message_id
                    ),
                )
                if remaining:
                    pending.append(conversation_id)

        # Touch after the scan session closed, in its own session.
        # This also refreshes updated_at when the queue is empty, so
        # this worker is not mistaken for stale.
        self._update_seen_seq_sync(max_seen_seq)

        # Create rows for new conversations, in their own sessions.
        # A new row is RUNNING at the initial state, so it is driven
        # in this same pass; if row creation is inactive (no initial
        # state registered) or creation failed, skip it with a
        # warning and let a later scan retry.
        for conversation_id in missing:
            if initial_state_id is None:
                logger.warning(
                    "Skipping conversation %s: messages exist but "
                    "no conversation state row, and no initial "
                    "state is registered.",
                    conversation_id,
                )
                continue
            if self._ensure_conversation_sync(
                conversation_id, initial_state_id
            ):
                logger.info(
                    "Created conversation state for %s at initial "
                    "state %s.",
                    conversation_id,
                    initial_state_id,
                )
                pending.append(conversation_id)
            else:
                logger.warning(
                    "Skipping conversation %s: could not create "
                    "its conversation state row.",
                    conversation_id,
                )

        # One summary line per scan, so a stuck message can be
        # diagnosed from the log alone: where the window started,
        # how much was seen, and who is due. Empty scans are DEBUG
        # so the 5-second safety scan does not flood INFO.
        if pending or messages:
            logger.info(
                "Coordinator scan: window after seq %s, %d "
                "message(s) seen (max seq %s), %d conversation(s) "
                "due: %s",
                scan_start_seq,
                len(messages),
                max_seen_seq,
                len(pending),
                [str(conversation_id) for conversation_id in pending],
            )
        else:
            logger.debug(
                "Coordinator scan: window after seq %s, nothing due.",
                scan_start_seq,
            )

        return pending

    # -- execution (sync, runs in a worker thread) ---------------------

    def _try_advisory_lock(self, session, conversation_id: UUID) -> bool:
        """Try to claim one conversation for this worker.

        Uses a Postgres advisory lock keyed by the conversation UUID,
        so two workers never drive the same conversation at once. The
        lock is released when the session closes. On non-Postgres
        databases (local dev / tests) there is no advisory lock, so
        claiming is skipped and the execution service's row lock is
        the only guard.
        """
        if session.bind.dialect.name != "postgresql":
            return True

        # First 8 bytes of the UUID as a signed 64-bit key. Collisions
        # are possible in theory (64-bit space) but negligible here,
        # and a collision only serialises two unrelated conversations.
        key = int.from_bytes(
            conversation_id.bytes[:8], "big", signed=True
        )
        try:
            acquired = session.execute(
                text("SELECT pg_try_advisory_lock(:key)"),
                {"key": key},
            ).scalar()
        except Exception:
            logger.exception(
                "Advisory lock check failed for conversation %s; "
                "proceeding without the claim.",
                conversation_id,
            )
            return True
        return bool(acquired)

    def _execute_conversation_sync(self, conversation_id: UUID) -> dict:
        """Run one conversation until it stops, holding its claim.

        Holds the advisory-lock session open for the whole loop, so
        the claim survives across the execution service's own
        per-step transactions.
        """
        with self.session_factory() as lock_session:
            if not self._try_advisory_lock(lock_session, conversation_id):
                logger.debug(
                    "Skipping conversation %s: claimed by another "
                    "worker.",
                    conversation_id,
                )
                return {
                    "conversation_id": str(conversation_id),
                    "steps": 0,
                    "status": "SKIPPED_LOCKED",
                }

            steps = 0
            last_response = None
            error = None

            while steps < self.max_steps_per_conversation:
                try:
                    last_response = self.execution_service.execute_step(
                        conversation_id
                    )
                except ConversationNotFoundError as exc:
                    logger.warning(
                        "Conversation %s disappeared during "
                        "execution: %s",
                        conversation_id,
                        exc,
                    )
                    break
                except ConcurrentUpdateError as exc:
                    # Another worker won the row lock; leave this
                    # conversation for a later scan.
                    logger.warning(
                        "Conversation %s changed concurrently: %s",
                        conversation_id,
                        exc,
                    )
                    break
                except Exception as exc:
                    # execute_step already persisted the FAILED status
                    # and history before re-raising; do not retry in
                    # this pass, the next scan will skip it as FAILED.
                    logger.exception(
                        "Conversation %s failed during execution.",
                        conversation_id,
                    )
                    error = str(exc)
                    break

                steps += 1

                if last_response["status"] in (
                    ConversationStatus.WAITING.value,
                    ConversationStatus.COMPLETED.value,
                    ConversationStatus.FAILED.value,
                ):
                    break

            return {
                "conversation_id": str(conversation_id),
                "steps": steps,
                "status": (
                    last_response["status"] if last_response else "FAILED"
                ),
                "error": error,
            }

    # -- public async entry point --------------------------------------

    async def process_pending(self) -> list[dict]:
        """Scan for due conversations and drive each until it stops.

        Conversations run concurrently with each other (each in its
        own worker thread, with its own claim); a single conversation
        is always driven serially. One conversation failing never
        stops the others.
        """
        pending = await asyncio.to_thread(self._scan_pending)

        if not pending:
            return []

        results = await asyncio.gather(
            *(
                asyncio.to_thread(
                    self._execute_conversation_sync, conversation_id
                )
                for conversation_id in pending
            ),
            return_exceptions=True,
        )

        outcomes: list[dict] = []
        for conversation_id, result in zip(pending, results):
            if isinstance(result, Exception):
                logger.exception(
                    "Coordinator worker failed for conversation %s.",
                    conversation_id,
                )
                outcomes.append(
                    {
                        "conversation_id": str(conversation_id),
                        "steps": 0,
                        "status": "FAILED",
                        "error": str(result),
                    }
                )
            else:
                outcomes.append(result)

        return outcomes
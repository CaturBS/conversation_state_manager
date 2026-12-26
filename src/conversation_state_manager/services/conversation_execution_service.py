import uuid
from copy import deepcopy
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from conversation_state_manager.engine.execution_context import ExecutionContext
from conversation_state_manager.engine.state_engine import StateEngine
from conversation_state_manager.engine.state_registry import StateRegistry
from conversation_state_manager.enums.conversation_status import ConversationStatus
from conversation_state_manager.enums.execution_result import ExecutionResult
from conversation_state_manager.repositories.conversation_history_repository import (
    ConversationHistoryRepository,
)
from conversation_state_manager.repositories.conversation_state_repository import (
    ConversationStateRepository,
)
from conversation_state_manager.repositories.conversation_waiting_state_repository import (
    ConversationWaitingStateRepository,
)
from conversation_state_manager.repositories.message_repository import (
    MessageRepository,
)
from conversation_state_manager.states import helpers
from conversation_state_manager.states.clients import http_client


class ConversationNotFoundError(Exception):
    """Raised when an execution request references an unknown conversation."""



class ConversationExecutionService:
    """Coordinate state execution and persist its effects for a conversation.

    The service owns the database transaction for each execution step. It
    provides the state engine with the step session through ``ExecutionContext``,
    persists the updated conversation and execution history, and propagates
    execution errors only after the failure record has been committed.
    """

    def __init__(
        self,
        session_factory: sessionmaker,
        registry: StateRegistry,
    ):
        """Initialize the execution service.

        :param session_factory: SQLAlchemy session factory used to create a
            transaction-scoped session for each service operation.
        :type session_factory: sqlalchemy.orm.sessionmaker
        :param registry: Registry containing the state classes that the
            ``StateEngine`` can execute.
        :type registry: StateRegistry
        """
        self.session_factory = session_factory
        self.registry = registry

    def _reload_current_message(
        self,
        conversation,
        message_repository,
        waiting_state_repository,
    ):
        """Reload the last processed message for a non-initial state.

        ``ExecutionContext`` is created fresh for every step, so a
        downstream state running in a later step would otherwise see
        ``current_message=None`` even though ``AcceptMessageState``
        filled it in its own step. The initial state is skipped here
        because it loads the *next* message itself. For any other
        state, the message is the one the waiting record's cursor
        points at -- persisted by ``AcceptMessageState`` when it
        accepted that message -- so the downstream state reads exactly
        the message that was accepted, even after a server restart.

        Returns ``None`` when there is no waiting record, no cursor,
        or the message is gone. A downstream state must never crash
        because the reload failed; it simply sees no current message,
        as before this change.
        """
        try:
            initial_state_id = self.registry.get_initial_state_id()
        except (ValueError, AttributeError):
            initial_state_id = None

        if isinstance(initial_state_id, str):
            if conversation.current_state_id == initial_state_id:
                return None
        elif initial_state_id is not None:
            # The registry returned something that is not a real state
            # ID (for example a mock in unit tests): do not reload.
            # A real registry always returns a string here, or raises.
            return None
        # initial_state_id is None: no initial state is registered,
        # so no state is the initial one and the reload applies.

        try:
            waiting_state = waiting_state_repository.get(
                conversation.conversation_id
            )
        except Exception:
            return None

        if waiting_state is None:
            return None

        cursor = getattr(
            waiting_state, "last_processed_message_id", None
        )
        if not isinstance(cursor, uuid.UUID):
            return None

        try:
            message = message_repository.get(cursor)
        except Exception:
            return None

        if message is None:
            return None

        return {
            "message_id": str(message.message_id),
            "conversation_id": str(message.conversation_id),
            "sender": "user",
            "text": message.content,
            "timestamp": (
                message.created_at.isoformat()
                if getattr(message, "created_at", None) is not None
                else None
            ),
        }

    def execute_step(
        self,
        conversation_id: uuid.UUID,
        request_id: uuid.UUID | None = None,
        reply_stream_id: uuid.UUID | None = None,
    ):
        """Execute the conversation's current state once and persist the outcome.

        The conversation row is locked for the duration of the transaction so
        two requests cannot execute the same conversation concurrently. The
        state receives the transaction session through its execution context
        and reads/writes data through ``states.helpers``.

        A state may finish successfully, suspend the conversation, or fail.
        Successful and suspended outcomes are persisted normally. On failure,
        partial context changes are discarded while the FAILED status and
        execution-history record are committed before the original exception is
        re-raised.

        :param conversation_id: UUID identifying the conversation to execute.
        :type conversation_id: uuid.UUID
        :param request_id: Optional UUID identifying the request that triggered
            this execution. It is passed to the state through the execution
            context.
        :type request_id: uuid.UUID | None
        :param reply_stream_id: Optional UUID identifying the reply stream
            associated with this execution. It is passed to the state through
            the execution context.
        :type reply_stream_id: uuid.UUID | None
        :returns: A dictionary containing the conversation ID, current state ID,
            persisted conversation status and version, execution-history ID and
            sequence number, and the state execution record.
        :rtype: dict
        :raises ConversationNotFoundError: If ``conversation_id`` does not exist.
        :raises RuntimeError: If the conversation is terminal, has no current
            state, has an invalid waiting-state condition, or the state engine
            produces an invalid execution record.
        :raises Exception: Re-raises an exception raised during state execution,
            after persisting the FAILED status and execution history.
        """
        execution_error = None
        response = None

        with self.session_factory() as session:
            with session.begin():
                state_repository = ConversationStateRepository(session)
                history_repository = ConversationHistoryRepository(session)
                message_repository = MessageRepository(session)
                waiting_state_repository = ConversationWaitingStateRepository(
                    session
                )

                # Serialize executions for the same conversation.
                conversation = state_repository.get_for_update(conversation_id)

                if conversation is None:
                    raise ConversationNotFoundError(
                        f"Conversation '{conversation_id}' not found."
                    )

                if conversation.status in (
                    ConversationStatus.COMPLETED,
                    ConversationStatus.FAILED,
                ):
                    raise RuntimeError(
                        "Conversation cannot execute with status "
                        f"'{conversation.status.value}'."
                    )

                if conversation.current_state_id is None:
                    raise RuntimeError(
                        "Cannot execute conversation: current_state_id is None."
                    )

                # A WAITING conversation must have a cursor record. The state
                # reads this record in on_enter(), preserves the cursor it needs,
                # and then deletes the waiting record as part of initialization.
                if conversation.status is ConversationStatus.WAITING:
                    waiting_state = waiting_state_repository.get(
                        conversation.conversation_id
                    )
                    if waiting_state is None:
                        raise RuntimeError(
                            "Conversation is WAITING but its waiting-state "
                            "record does not exist."
                        )

                # ``current_message`` is transient: every step gets a fresh
                # ExecutionContext, so a downstream state would otherwise
                # see None even though AcceptMessageState filled the
                # message in its own step. Reload it here from the
                # waiting record's cursor -- the message AcceptMessageState
                # accepted -- for every state except the initial one,
                # which loads the next message itself.
                current_message = self._reload_current_message(
                    conversation=conversation,
                    message_repository=message_repository,
                    waiting_state_repository=waiting_state_repository,
                )

                execution_context = ExecutionContext(
                    conversation_id=conversation.conversation_id,
                    context=deepcopy(conversation.context),
                    request_id=request_id,
                    reply_stream_id=reply_stream_id,
                    session=session,
                    current_message=current_message,
                )

                context_before = deepcopy(execution_context.context)

                state_engine = StateEngine(
                    registry=self.registry,
                    execution_context=execution_context,
                    initial_state_id=conversation.current_state_id,
                )

                started_at = datetime.now(timezone.utc)

                # Interceptor REST API: catat semua panggilan
                # service eksternal selama step ini.
                http_client.start_capture()
                try:
                    execution_record = state_engine.step()
                except Exception as error:
                    execution_error = error

                    # StateEngine records execution failures before re-raising.
                    if not state_engine.execution_history:
                        raise

                    execution_record = state_engine.execution_history[-1]

                    # V1: failed execution does not persist partial context changes.
                    execution_context.context = deepcopy(context_before)

                api_calls = http_client.stop_capture()
                completed_at = datetime.now(timezone.utc)
                context_after = deepcopy(execution_context.context)

                try:
                    execution_result = ExecutionResult(
                        execution_record["status"]
                    )
                except (KeyError, TypeError, ValueError) as error:
                    raise RuntimeError(
                        "StateEngine produced an invalid execution record."
                    ) from error

                is_failed = execution_result is ExecutionResult.FAILED

                # Jalur FAILED: kalau sudah ada bagian reply
                # terkirim (mis. debug interpretasi yang tidak
                # menutup stream), tutup stream-nya di transaksi
                # yang sama supaya chat backend berhenti polling
                # dan menampilkan bagian yang sudah ada.
                if is_failed:
                    helpers.close_reply(execution_context)
                    pending = context_after.get("_pending_retry") or {}
                    context_after["_pending_retry"] = {
                        "state_id": execution_record["state_id"],
                        "since": pending.get(
                            "since", completed_at.isoformat()
                        ),
                        "last_attempt_at": completed_at.isoformat(),
                        "attempts": pending.get("attempts", 0) + 1,
                    }
                else:
                    context_after.pop("_pending_retry", None)

                # The state can create/update the waiting record while it runs,
                # for example to persist the last message cursor. Ensure that a
                # record exists whenever the declared outcome is SUSPEND.
                if execution_result is ExecutionResult.SUSPEND:
                    waiting_state = waiting_state_repository.get(
                        conversation.conversation_id
                    )
                    if waiting_state is None:
                        waiting_state_repository.create(
                            conversation_id=conversation.conversation_id
                        )

                # StateEngine maps ExecutionResult to ConversationStatus.
                # The service persists that lifecycle status unchanged.
                next_status = state_engine.status

                # The bulk UPDATE below expires the loaded conversation
                # object, so its version must be captured before the
                # update: reading it afterwards would reload the
                # already-incremented version from the database and
                # the response would report version + 2.
                new_version = conversation.version + 1

                state_repository.update(
                    conversation_id=conversation.conversation_id,
                    current_state_id=state_engine.current_state_id,
                    context=context_after,
                    status=next_status,
                    expected_version=conversation.version,
                )

                history = history_repository.create(
                    conversation_id=conversation.conversation_id,
                    sequence_no=history_repository.get_next_sequence(
                        conversation.conversation_id
                    ),
                    event_type="STATE_EXECUTION",
                    origin="EXECUTED",
                    status=execution_result.value,
                    state_id=execution_record["state_id"],
                    context_before=context_before,
                    context_after=context_after,
                    result=execution_record.get("result"),
                    next_state_id=execution_record.get("next_state_id"),
                    event_data={
                        **(
                            {"error": execution_record.get("error")}
                            if is_failed
                            else {}
                        ),
                        **(
                            # Satu state satu panggilan REST API:
                            # yang dicatat panggilan state ini.
                            {"api_call": api_calls[0]}
                            if api_calls
                            else {}
                        ),
                    }
                    or None,
                    api_service_name=(
                        api_calls[0].get("name") if api_calls else None
                    ),
                    started_at=started_at,
                    completed_at=completed_at,
                )

                response = {
                    "conversation_id": str(conversation.conversation_id),
                    "current_state_id": state_engine.current_state_id,
                    "status": next_status.value,
                    "version": new_version,
                    "history_id": str(history.id),
                    "sequence_no": history.sequence_no,
                    "execution": execution_record,
                }

        # Commit FAILED status/history before propagating the execution error.
        if execution_error is not None:
            raise execution_error

        return response

    def get_execution_history(
        self,
        conversation_id: uuid.UUID,
        limit: int | None = None,
        offset: int = 0,
    ):
        """Return the execution history for a conversation in sequence order.

        :param conversation_id: UUID identifying the conversation whose history
            should be retrieved.
        :type conversation_id: uuid.UUID
        :param limit: Maximum number of history records to return. ``None`` means
            no limit.
        :type limit: int | None
        :param offset: Number of earlier records to skip, used for pagination.
        :type offset: int
        :returns: Execution-history records in ascending sequence order. Each
            item contains its identifiers, event metadata, context before and
            after execution, result, transition target, event data, and
            timestamps. An empty list is returned when no records match.
        :rtype: list[dict]
        """
        with self.session_factory() as session:
            history_repository = ConversationHistoryRepository(session)

            records = history_repository.get_all(
                conversation_id=conversation_id,
                limit=limit,
                offset=offset,
            )

            return [
                {
                    "id": str(record.id),
                    "sequence_no": record.sequence_no,
                    "event_type": record.event_type,
                    "origin": record.origin,
                    "status": record.status,
                    "state_id": record.state_id,
                    "source_history_id": (
                        str(record.source_history_id)
                        if record.source_history_id
                        else None
                    ),
                    "context_before": record.context_before,
                    "context_after": record.context_after,
                    "result": record.result,
                    "next_state_id": record.next_state_id,
                    "event_data": record.event_data,
                    "started_at": record.started_at,
                    "completed_at": record.completed_at,
                    "created_at": record.created_at,
                }
                for record in records
            ]

"""Initial state: accept the next unprocessed user message.

This is the entry point of every conversation (``is_initial = True``).
It has one job only: load the next message that has not been processed
yet, in global arrival order (``Message.seq``), and put it into
``execution_context.current_message`` as a plain dict, exactly the
payload the interpretation micro-services expect::

    {
        "message_id": "msg-11",
        "conversation_id": "CONV-005",
        "sender": "user",
        "text": "Lokasi tersebut.",
    }

``current_message`` is transient: it lives only in ``ExecutionContext``
for this run, is never written into ``ConversationState.context``,
and is filled here for the states after this one to read. This state
does not interpret the message and does not change ``context`` -- that
is the job of the states after it (interpretation, intent
classification, ...), which translate their own micro-service's
response and apply it with the ``ExecutionContext`` helpers.

Lifecycle, per the engine contract (instances are single-use, no
durable data in ``self``):

* ``on_enter`` restores the message cursor from the
  ``ConversationWaitingState`` record (when the conversation resumes
  from WAITING) and then deletes that record, so a fresh one can be
  written by ``next``. The cursor is kept only in this instance,
  for this step.
* ``execute`` loads the first message after the cursor. No new
  message means the conversation is not complete but there is
  nothing new to process yet.
* ``next`` decides the outcome:

  - No new message: ``SUSPEND``, ``next_state=None``. The cursor is
    left unchanged, so the same message is loaded again on resume.
  - New message, and a downstream state is configured (see
    ``next_state_id``): ``SUCCESS`` to that state. The cursor is
    persisted as the processed message's ID, so a later resume
    starts after it.
  - New message, but no downstream state is configured yet:
    ``SUSPEND`` instead of ``SUCCESS``. Marking the conversation
    COMPLETED here would be wrong and irreversible -- the
    coordinator skips COMPLETED conversations, so the message would
    never reach a downstream state. Suspending keeps the
    conversation alive, and the cursor is left unchanged so the
    message is loaded again once a downstream state exists.

The waiting record is the only place the cursor can survive a step
(``ConversationState`` has no cursor field), so ``next`` always
writes it: with the processed message's ID on SUCCESS, and with the
unchanged cursor on SUSPEND. That way, if a later state suspends
without setting a cursor itself, the execution service finds this
record instead of creating one with an empty cursor, which would
make the next resume re-read every message from the beginning.
"""

from typing import Any, ClassVar

from conversation_state_manager.engine import ExecutionContext
from conversation_state_manager.enums.execution_result import ExecutionResult
from conversation_state_manager.states import BaseState
from conversation_state_manager.states import helpers
from conversation_state_manager.states.base import StateOutcome


class AcceptMessageState(BaseState):
    state_id: ClassVar[str] = "accept_message"
    name: ClassVar[str] = "Accept Message"
    description: ClassVar[str] = (
        "Load the next unprocessed user message into "
        "current_message."
    )
    is_initial: ClassVar[bool] = True

    # Visualization metadata for the state-machine viewer diagram.
    possible_next_states: ClassVar[list[str]] = ["context_interpreter"]
    parent: ClassVar[str | None] = "intake"
    is_interface: ClassVar[bool] = True
    interface_to: ClassVar[str | None] = "interpretation"

    # ID of the state that receives the accepted message:
    # InterpretMessageState, which calls the context interpreter
    # API (POST http://localhost:18100/api/v1/interpreter/ via the
    # states.clients.context_interpreter). Wired 2026-12-15 at the
    # user's direction, knowing the following steps
    # (intent_classification and friends) have no endpoints yet and
    # will fail the step until they do.
    next_state_id: ClassVar[str | None] = "context_interpreter"

    def __init__(self) -> None:
        super().__init__()
        # Transient, for this step only. The cursor restored from the
        # waiting record, and the message loaded by execute().
        self._last_processed_message_id = None
        self._processed_message_id = None

    def on_enter(self, execution_context: ExecutionContext) -> None:
        self._last_processed_message_id = helpers.take_cursor(
            execution_context
        )

    def execute(self, execution_context: ExecutionContext) -> None:
        message = helpers.load_next_message(
            execution_context, self._last_processed_message_id
        )

        if message is None:
            return

        self._processed_message_id = message.message_id

        execution_context.current_message = {
            "message_id": str(message.message_id),
            "conversation_id": str(message.conversation_id),
            "sender": "user",
            "text": message.content,
            # Contoh payload interpreter menyertakan timestamp
            # ISO-8601; kirim dari created_at pesan.
            "timestamp": (
                message.created_at.isoformat()
                if message.created_at is not None
                else None
            ),
        }


    def next(
        self,
        execution_context: ExecutionContext,
    ) -> StateOutcome:
        if self._processed_message_id is None:
            # Nothing new to process: wait for the next message. The
            # cursor is unchanged, so the same (absent) position is
            # resumed from.
            helpers.save_cursor(
                execution_context, self._last_processed_message_id
            )
            return {"status": ExecutionResult.SUSPEND, "next_state": None}

        if self.next_state_id is not None:
            # A downstream state exists: hand the message over. The
            # cursor advances past the processed message.
            helpers.save_cursor(
                execution_context, self._processed_message_id
            )
            return {
                "status": ExecutionResult.SUCCESS,
                "next_state": self.next_state_id,
            }

        # No downstream state yet: suspend instead of completing.
        # The cursor is left unchanged, so this message is loaded
        # again once a downstream state exists.
        helpers.save_cursor(
            execution_context, self._last_processed_message_id
        )
        return {"status": ExecutionResult.SUSPEND, "next_state": None}


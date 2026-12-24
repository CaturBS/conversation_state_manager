class ExecutionContext:
    """Runtime data shared by all states in one execution run.

    ``context`` is the conversation's durable memory: it is loaded
    from ``ConversationState.context`` and persisted back as
    ``context_after`` by the execution service.

    ``current_message`` is separate from ``context`` on purpose. It is
    transient data for the message being processed in this run only,
    filled in by ``AcceptMessageState`` and read by the states after
    it. It is never persisted as part of ``context``. Its shape is a
    plain dict, exactly the payload the interpretation micro-services
    expect::

        {
            "message_id": "msg-11",
            "conversation_id": "CONV-005",
            "sender": "user",
            "text": "Lokasi tersebut.",
        }

    IDs are strings here (the micro-service payload uses strings),
    even though the database stores them as UUIDs. ``text`` comes
    from ``Message.content`` and ``sender`` is ``"user"`` for every
    message accepted through ``POST /messages``. ``None`` means no
    message has been loaded yet for this run -- for example before
    ``AcceptMessageState`` runs, or when it suspends because there
    is no new message.

    Because a fresh context is created for every step, a downstream
    state running in a later step would see ``None`` even though
    ``AcceptMessageState`` filled the message in its own step. The
    execution service therefore reloads ``current_message`` for
    non-initial states from the waiting record's cursor -- the
    message ``AcceptMessageState`` accepted -- so downstream states
    read the same message, even after a server restart.
    """

    def __init__(
        self,
        conversation_id,
        context,
        request_id=None,
        reply_stream_id=None,
        session=None,
        current_message=None,
    ):
        self.conversation_id = conversation_id
        self.request_id = request_id
        self.reply_stream_id = reply_stream_id

        self.context = context
        # Session transaksi step ini. Helper data state
        # (states.helpers) memakainya supaya baca/tulis commit
        # atau rollback bersama hasil step.
        self.session = session

        self.current_message = current_message

    # -- context helpers -------------------------------------------------
    # Generic dict tools only. They impose no format on micro-services:
    # each state translates its own service's response first, then
    # calls these helpers to apply the result to ``self.context`` in
    # memory. Nothing here touches the database; the execution service
    # persists ``context`` after the step finishes.

    @staticmethod
    def _split_path(path):
        """Split a dot-separated path (or a list of keys) into keys."""
        if isinstance(path, (list, tuple)):
            keys = list(path)
        elif isinstance(path, str):
            keys = path.split(".")
        else:
            raise TypeError("Context path must be a string or a list of keys.")

        if not keys or any(not isinstance(k, str) or not k for k in keys):
            raise ValueError("Context path must not be empty.")

        return keys

    def get_context_value(self, path, default=None):
        """Return the value at ``path`` in ``context``, or ``default``.

        ``path`` is dot-separated, for example
        ``"filled_slots.location"``. A missing key, or an intermediate
        value that is not a dict, returns ``default`` instead of
        raising, so a state can safely check a slot that may not
        exist yet.
        """
        node = self.context
        for key in self._split_path(path):
            if not isinstance(node, dict) or key not in node:
                return default
            node = node[key]
        return node

    def set_context_value(self, path, value):
        """Set ``value`` at ``path`` in ``context``.

        Intermediate dicts are created as needed, so
        ``set_context_value("filled_slots.location", "Jl. Merdeka")``
        works even when ``filled_slots`` does not exist yet. An
        intermediate value that already exists but is not a dict
        raises ``TypeError`` instead of silently overwriting it.
        """
        keys = self._split_path(path)
        node = self.context
        for key in keys[:-1]:
            if key not in node:
                node[key] = {}
            elif not isinstance(node[key], dict):
                raise TypeError(
                    f"Cannot set '{path}': '{key}' is not a dict."
                )
            node = node[key]
        node[keys[-1]] = value

    def delete_context_value(self, path):
        """Delete the key at ``path`` from ``context``.

        Returns ``True`` when something was deleted and ``False``
        when the key was already absent, so deleting a slot twice
        (for example when a micro-service repeats a suggestion) is
        a harmless no-op instead of an error.
        """
        keys = self._split_path(path)
        node = self.context
        for key in keys[:-1]:
            if not isinstance(node, dict) or key not in node:
                return False
            node = node[key]
        if not isinstance(node, dict) or keys[-1] not in node:
            return False
        del node[keys[-1]]
        return True

    def remove_context_list_value(self, path, value):
        """Remove ``value`` from the list at ``path`` in ``context``.

        This is for list-valued context such as ``missing_slots``:
        ``remove_context_list_value("missing_slots", "location")``
        removes ``"location"`` from the list. Returns ``True`` when
        the value was present and removed, ``False`` when it was
        absent or the path was missing. Raises ``TypeError`` when
        the value at ``path`` exists but is not a list.
        """
        node = self.get_context_value(path)
        if node is None:
            return False
        if not isinstance(node, list):
            raise TypeError(
                f"Cannot remove from '{path}': value is not a list."
            )
        if value not in node:
            return False
        node.remove(value)
        return True


from conversation_state_manager.states import BaseState


class StateRegistry:
    """
    Registry for managing available state definitions.
    """

    def __init__(self):
        self._states: dict[str, type[BaseState]] = {}

    def register(self, state_class: type[BaseState]):
        """
        Register a state class.
        """
        state_id = state_class.state_id

        if not state_id:
            raise ValueError("State ID cannot be empty.")

        if state_id in self._states:
            raise ValueError(
                f"State '{state_id}' is already registered."
            )

        if not issubclass(state_class, BaseState):
            raise TypeError(
                "Registered state must inherit from BaseState."
            )

        self._states[state_id] = state_class

    def get(self, state_id: str) -> type[BaseState]:
        """
        Get state class by its ID.
        """
        try:
            return self._states[state_id]
        except KeyError:
            raise KeyError(
                f"State '{state_id}' is not registered."
            )

    def get_all(self) -> list[type[BaseState]]:
        """
        Get all registered state classes.
        """
        return list(self._states.values())

    def get_all_ids(self) -> list[str]:
        """
        Get all registered state IDs.
        """
        return list(self._states.keys())

    def exists(self, state_id: str) -> bool:
        """
        Check whether a state is registered.
        """
        return state_id in self._states

    def get_initial_state(self) -> type[BaseState]:
        """
        Get the state marked as the conversation's initial state.

        Exactly one registered state must set ``is_initial = True``
        (for example ``AcceptMessageState``). The coordinator uses
        this to create a ``ConversationState`` row for a conversation
        that has messages but no row yet, without hardcoding the
        initial state's ID anywhere.
        """
        initial = [
            state_class
            for state_class in self._states.values()
            if getattr(state_class, "is_initial", False)
        ]

        if not initial:
            raise ValueError(
                "No initial state is registered: no state sets "
                "is_initial = True."
            )

        if len(initial) > 1:
            raise ValueError(
                "Multiple initial states are registered: "
                + ", ".join(
                    state_class.state_id for state_class in initial
                )
                + ". Exactly one state must set is_initial = True."
            )

        return initial[0]

    def get_initial_state_id(self) -> str:
        """
        Get the ID of the conversation's initial state.
        """
        return self.get_initial_state().state_id

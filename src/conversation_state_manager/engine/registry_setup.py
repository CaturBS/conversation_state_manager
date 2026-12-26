from conversation_state_manager.engine.state_registry import StateRegistry

# Import state classes di sini
from conversation_state_manager.states.accept_message_state import (
    AcceptMessageState,
)
from conversation_state_manager.states.dialogue_act_state import (
    DialogueActState,
)
from conversation_state_manager.states.context_interpreter_state import (
    ContextInterpreterState,
)
from conversation_state_manager.states.dictionary_rescue_state import DictionaryRescueState
from conversation_state_manager.states.intent_classification_state import (
    IntentClassificationState,
)
from conversation_state_manager.states.active_intent_state import (
    ActiveIntentState,
)
from conversation_state_manager.states.router_state import RouterState
from conversation_state_manager.states.confirmation_subrouter_state import (
    ConfirmationSubrouterState,
)
from conversation_state_manager.states.question_subrouter_state import (
    QuestionSubrouterState,
)
from conversation_state_manager.states.slot_subrouter_state import (
    SlotSubrouterState,
)
from conversation_state_manager.states.general_subrouter_state import (
    GeneralSubrouterState,
)
from conversation_state_manager.states.general_reply_demo_state import (
    GeneralReplyDemoState,
)
from conversation_state_manager.states.slot_dictionary_state import (
    SlotDictionaryState,
)
from conversation_state_manager.states.slot_extractor_state import (
    SlotExtractorState,
)
from conversation_state_manager.states.slot_question_state import (
    SlotQuestionState,
)
from conversation_state_manager.states.task_confirm_state import (
    TaskConfirmState,
)
from conversation_state_manager.states.task_execute_state import (
    TaskExecuteState,
)
from conversation_state_manager.states.reject_handler_state import (
    RejectHandlerState,
)
from conversation_state_manager.states.router_reply_state import (
    RouterReplyState,
)


def create_state_registry() -> StateRegistry:
    registry = StateRegistry()

    # Daftarkan state yang tersedia. AcceptMessageState is the
    # conversation's initial state (is_initial = True); the
    # coordinator creates new ConversationState rows at this state.
    registry.register(AcceptMessageState)

    # State ke-2: InterpretMessageState (subsistem intent
    # clarification). Terdaftar supaya bisa di-test end-to-end, tapi
    # belum jalan di produksi: AcceptMessageState.next_state_id
    # masih None, jadi flow berhenti (SUSPEND) setelah menerima
    # pesan sampai downstream state-nya ada.
    registry.register(ContextInterpreterState)
    registry.register(IntentClassificationState)
    registry.register(DialogueActState)
    registry.register(ActiveIntentState)
    registry.register(RouterState)
    registry.register(SlotSubrouterState)
    registry.register(ConfirmationSubrouterState)
    registry.register(QuestionSubrouterState)
    registry.register(GeneralSubrouterState)
    registry.register(GeneralReplyDemoState)
    registry.register(SlotDictionaryState)
    registry.register(SlotExtractorState)
    registry.register(SlotQuestionState)
    registry.register(TaskConfirmState)
    registry.register(TaskExecuteState)
    registry.register(RejectHandlerState)
    registry.register(RouterReplyState)
    registry.register(DictionaryRescueState)

    return registry

from conversation_state_manager.engine import StateRegistry, ExecutionContext
from conversation_state_manager.engine.state_engine import StateEngine
from conversation_state_manager.states import BaseState


class InitialState(BaseState):

    state_id = "INITIAL"
    name = "Initial"
    description = "Initial state."

    possible_next_states = ["PROCESS_INPUT"]

    def execute(self, execution_context):
        print("Processing initial state...")
        return {"status": "success"}

    def next_state(self, execution_context, result):
        return "PROCESS_INPUT"


class ProcessInputState(BaseState):

    state_id = "PROCESS_INPUT"
    name = "Process Input"
    description = "Process user input."

    possible_next_states = []

    def execute(self, execution_context):
        print("Processing user input...")
        return {"status": "success"}

    def next_state(self, execution_context, result):
        return None


registry = StateRegistry()

registry.register(InitialState)
registry.register(ProcessInputState)

execution_context = ExecutionContext(
    conversation_id="conv-001",
    context={}
)

engine = StateEngine(
    registry=registry,
    execution_context=execution_context,
    initial_state_id="INITIAL"
)

engine.step()

print(engine.current_state_id)
# PROCESS_INPUT

engine.step()

print(engine.status)
# COMPLETED
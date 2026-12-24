from dataclasses import dataclass, field
from typing import Any

from conversation_state_manager.enums import ExecutionResult


@dataclass
class StateResult:
    status: ExecutionResult
    data: dict[str, Any] = field(default_factory=dict)
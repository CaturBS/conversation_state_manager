from enum import Enum


class ExecutionResult(str, Enum):
    """Execution Status of State
    """
    SUCCESS = "SUCCESS"
    SUSPEND = "SUSPEND"
    FAILED = "FAILED"

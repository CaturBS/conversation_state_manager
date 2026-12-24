import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException

from conversation_state_manager.api.dependencies import (
    get_execution_service,
)
from conversation_state_manager.repositories.conversation_state_repository import (
    ConcurrentUpdateError,
)
from conversation_state_manager.services.conversation_execution_service import (
    ConversationExecutionService,
    ConversationNotFoundError,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/simulation",
    tags=["Simulation"],
)


@router.post("/conversations/{conversation_id}/step")
def execute_step(
    conversation_id: uuid.UUID,
    service: ConversationExecutionService = Depends(
        get_execution_service
    ),
):
    try:
        return service.execute_step(conversation_id)

    except ConversationNotFoundError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        )

    except ConcurrentUpdateError as error:
        raise HTTPException(
            status_code=409,
            detail=str(error),
        )

    except RuntimeError as error:
        raise HTTPException(
            status_code=409,
            detail=str(error),
        )

    except Exception:
        logger.exception(
            "Failed to execute simulation step for conversation %s",
            conversation_id,
        )
        raise HTTPException(
            status_code=500,
            detail="Failed to execute simulation step.",
        )
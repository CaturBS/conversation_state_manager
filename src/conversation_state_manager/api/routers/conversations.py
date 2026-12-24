import logging
import uuid
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from conversation_state_manager.api.dependencies import (
    get_execution_service,
)
from conversation_state_manager.api.schemas.history import ExecutionHistoryResponse
from conversation_state_manager.repositories.conversation_state_repository import ConcurrentUpdateError
from conversation_state_manager.services.conversation_execution_service import (
    ConversationExecutionService,
    ConversationNotFoundError,
)


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/conversations",
    tags=["Conversations"],
)


class StepResponse(BaseModel):
    conversation_id: str
    current_state_id: str | None
    status: str
    version: int
    execution: dict


@router.post("/{conversation_id}/step", response_model=StepResponse)
def execute_conversation_step(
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
            "Failed to execute conversation step: %s",
            conversation_id,
        )

        raise HTTPException(
            status_code=500,
            detail="Failed to execute conversation step.",
        )


@router.get(
    "/{conversation_id}/history",
    response_model=ExecutionHistoryResponse,
)
def get_execution_history(
    conversation_id: UUID,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    execution_service=Depends(get_execution_service),
):
    history = execution_service.get_execution_history(
        conversation_id=conversation_id,
        limit=limit,
        offset=offset,
    )

    return {
        "conversation_id": conversation_id,
        "limit": limit,
        "offset": offset,
        "count": len(history),
        "history": history,
    }
import logging

from fastapi import APIRouter, Depends, status, Request

from conversation_state_manager.api.exceptions import ApiException
from conversation_state_manager.api.dependencies import get_message_ingestion_service
from conversation_state_manager.api.schemas.errors import ErrorResponse
from conversation_state_manager.api.schemas.message import MessageAccepted, MessageCreate
from conversation_state_manager.services.execution_coordinator_service import ExecutionCoordinatorService
from conversation_state_manager.services.message_ingestion_service import (
    # ConversationNotFoundError,
    # ConversationTerminalError,
    MessageConflictError,
    MessageIngestionService,
    MessagePersistenceError, ConversationTerminalError,
)
from conversation_state_manager.services.conversation_execution_service import (
    # ConversationExecutionService,
    ConversationNotFoundError,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Messages"])


@router.post(
    "/messages",
    response_model=MessageAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
)
def create_message(
        request: Request,
        payload: MessageCreate,
        service: MessageIngestionService = Depends(
            get_message_ingestion_service
        ),
):
    coordinator: ExecutionCoordinatorService = (
        request.app.state.execution_coordinator
    )
    try:
        result = service.accept_message(payload)
        coordinator.notify()
        return result

    except ConversationNotFoundError as exc:
        raise ApiException(
            status_code=404,
            code="CONVERSATION_NOT_FOUND",
            message="The specified conversation does not exist.",
        ) from exc

    except ConversationTerminalError as exc:
        raise ApiException(
            status_code=409,
            code="CONVERSATION_TERMINAL",
            message="Messages cannot be accepted for a terminal conversation.",
        ) from exc

    except MessageConflictError as exc:
        raise ApiException(
            status_code=409,
            code="MESSAGE_ID_CONFLICT",
            message=(
                "A message with this conversation_id and chat_id "
                "already exists with different content."
            ),
        ) from exc

    except MessagePersistenceError as exc:
        logger.exception("Inconsistent message ingestion data.")

        raise ApiException(
            status_code=500,
            code="INTERNAL_ERROR",
            message="An internal server error occurred.",
        ) from exc

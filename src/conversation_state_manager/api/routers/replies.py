from fastapi import APIRouter, Depends, Query

from conversation_state_manager.api.dependencies import (
    get_reply_store_service,
)
from conversation_state_manager.api.exceptions import ApiException
from conversation_state_manager.api.schemas.errors import ErrorResponse
from conversation_state_manager.api.schemas.message import (
    ReplyResponse,
    ReplyStatus,
)
from conversation_state_manager.services.reply_store_service import (
    ReplyStoreService,
    ReplyStreamNotFoundError,
)

router = APIRouter(
    prefix="/replies",
    tags=["Replies"],
)


@router.get(
    "/{reply_token}",
    response_model=ReplyResponse,
    responses={
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
)
def get_reply(
    reply_token: str,
    after: int = Query(default=0, ge=0),
    service: ReplyStoreService = Depends(
        get_reply_store_service
    ),
):

    try:
        result = service.get_replies(
            reply_token=reply_token,
            after=after,
            limit=1,
        )

    except ReplyStreamNotFoundError as exc:
        raise ApiException(
            status_code=404,
            code="REPLY_NOT_FOUND",
            message="The specified reply token does not exist.",
        ) from exc

    messages = result["messages"]

    # No reply available yet
    if not messages:

        if result["status"] in ("OPEN", "PENDING"):
            return ReplyResponse(
                status=ReplyStatus.PENDING,
                message=None,
                reply_path=None,
            )

        # Completed stream with no reply at all is inconsistent.
        if after == 0:
            raise ApiException(
                status_code=500,
                code="INTERNAL_ERROR",
                message="Reply stream completed without a reply.",
            )

        # Terminal cursor: no further reply.
        return ReplyResponse(
            status=ReplyStatus.READY,
            message=None,
            reply_path=None,
        )

    message = messages[0]

    if message["text"] is None:
        raise ApiException(
            status_code=500,
            code="INTERNAL_ERROR",
            message="Reply message has no text content.",
        )

    sequence_no = message["sequence_no"]

    # If stream is still open, a continuation may arrive.
    has_continuation = result["status"] == "OPEN"

    # If completed, check whether another stored message exists.
    if not has_continuation:
        next_result = service.get_replies(
            reply_token=reply_token,
            after=sequence_no,
            limit=1,
        )

        has_continuation = bool(next_result["messages"])

    next_reply_path = None

    if has_continuation:
        next_reply_path = (
            f"/replies/{reply_token}?after={sequence_no}"
        )

    return ReplyResponse(
        status=ReplyStatus.READY,
        message=message["text"],
        reply_path=next_reply_path,
    )
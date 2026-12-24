import logging

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from conversation_state_manager.api.exceptions import ApiException
from conversation_state_manager.api.schemas.errors import (
    ErrorDetail,
    ErrorResponse,
)

logger = logging.getLogger(__name__)


def create_error_response(
    status_code: int,
    code: str,
    message: str,
) -> JSONResponse:
    response = ErrorResponse(
        error=ErrorDetail(
            code=code,
            message=message,
        )
    )

    return JSONResponse(
        status_code=status_code,
        content=response.model_dump(),
    )


async def api_exception_handler(
    request: Request,
    exc: ApiException,
) -> JSONResponse:
    return create_error_response(
        status_code=exc.status_code,
        code=exc.code,
        message=exc.message,
    )


async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    return create_error_response(
        status_code=422,
        code="VALIDATION_ERROR",
        message="Request validation failed.",
    )


async def unhandled_exception_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    logger.exception(
        "Unhandled API exception",
        exc_info=exc,
    )

    return create_error_response(
        status_code=500,
        code="INTERNAL_ERROR",
        message="An internal server error occurred.",
    )
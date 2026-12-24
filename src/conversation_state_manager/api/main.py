from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError

from conversation_state_manager.api.exceptions import ApiException
from conversation_state_manager.api.exception_handlers import (
    api_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)

app = FastAPI()

app.add_exception_handler(
    ApiException,
    api_exception_handler,
)

app.add_exception_handler(
    RequestValidationError,
    validation_exception_handler,
)

app.add_exception_handler(
    Exception,
    unhandled_exception_handler,
)
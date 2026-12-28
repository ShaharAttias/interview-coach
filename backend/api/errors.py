"""One error format for every failure, without private details."""
import logging
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from core.limits import LimitError
from core.llm_client import LLMError, ModelLimitError
from services.interview_session import SessionError, SessionNotFoundError

logger = logging.getLogger(__name__)


class ErrorResponse(BaseModel):
    """The body of every error response."""

    code: Literal[
        "validation_error",  # 422: fix the input
        "session_not_found",  # 404
        "access_required",  # 401: enter the demo access code
        "wrong_code",  # 403
        "origin_not_allowed",  # 403
        "too_large",  # 413
        "limit_reached",  # 429: the message says when to try again
        "invalid_state",  # 409: reload the session and continue from there
        "model_unavailable",  # 503: Gemini failed
        "model_invalid_response",  # 502: Gemini answered, but not usably
        "http_error",  # Unknown URL or method
        "internal_error",  # 500
    ]
    message: str
    invalid_fields: list[str] = []


def error_response(
    status_code: int,
    code: str,
    message: str,
    invalid_fields: list[str] | None = None
) -> JSONResponse:
    body = ErrorResponse(
        code=code, message=message, invalid_fields=invalid_fields or []
    )
    return JSONResponse(body.model_dump(), status_code=status_code)


def document_errors(*status_codes: int) -> dict:
    return {code: {"model": ErrorResponse} for code in status_codes}


async def handle_validation_error(request: Request, error: RequestValidationError):
    # FastAPI's default response repeats the input, which may contain a resume.
    fields = [
        ".".join(str(part) for part in item["loc"] if part != "body")
        for item in error.errors()
    ]
    return error_response(
        422, "validation_error", "Some fields are missing or invalid", fields
    )


async def handle_not_found(request: Request, error: SessionNotFoundError):
    return error_response(404, "session_not_found", str(error))


async def handle_session_error(request: Request, error: SessionError):
    return error_response(409, "invalid_state", str(error))


async def handle_llm_error(request: Request, error: LLMError):
    return error_response(
        503, "model_unavailable", "The AI service is unavailable. Please try again"
    )


async def handle_limit(request: Request, error: LimitError):
    return error_response(429, "limit_reached", str(error))


# The agents raise RuntimeError when a model reply is empty, cut off or invalid.
async def handle_invalid_reply(request: Request, error: RuntimeError):
    logger.error("Model step failed: %s", type(error).__name__)
    return error_response(
        502,
        "model_invalid_response",
        "The AI service returned an unusable reply. Please try again"
    )


async def handle_http_error(request: Request, error: HTTPException):
    return error_response(error.status_code, "http_error", str(error.detail))


def add_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(SessionNotFoundError, handle_not_found)
    app.add_exception_handler(SessionError, handle_session_error)
    app.add_exception_handler(LimitError, handle_limit)
    app.add_exception_handler(ModelLimitError, handle_limit)
    app.add_exception_handler(LLMError, handle_llm_error)
    app.add_exception_handler(RuntimeError, handle_invalid_reply)
    app.add_exception_handler(HTTPException, handle_http_error)

"""REST API for InterviewCoach.

This is a local MVP, not a production-ready public service: there are no user
accounts or rate limits, and sessions are kept in the memory of one process. Run
a single worker. A restart (or --reload) deletes all sessions.

Start from the backend folder: .venv/bin/uvicorn main:app
Interactive documentation: http://127.0.0.1:8000/docs
"""
import logging
import os
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException

from feedback_report import FeedbackReport
from interview_orchestrator import InterviewOrchestrator
from interview_session import InterviewView, SessionError, SessionNotFoundError
from llm_client import LLMError
from models import InterviewConfig

logger = logging.getLogger(__name__)

DEFAULT_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173"


def get_allowed_origins() -> list[str]:
    """Read a comma-separated list from the ALLOWED_ORIGINS variable."""
    value = os.getenv("ALLOWED_ORIGINS") or DEFAULT_ORIGINS
    origins = [origin.strip().rstrip("/") for origin in value.split(",")]

    if "*" in origins:
        raise ValueError("ALLOWED_ORIGINS must list specific origins, not *")

    return [origin for origin in origins if origin]


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


class SkipRequest(BaseModel):
    question_id: int = Field(description="The ID of the current question.")


class AnswerRequest(SkipRequest):
    model_config = ConfigDict(str_strip_whitespace=True)

    answer: str = Field(min_length=1, max_length=20000)


class ErrorResponse(BaseModel):
    """The body of every error response."""

    code: Literal[
        "validation_error",  # 422: fix the input
        "session_not_found",  # 404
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


app = FastAPI(
    title="InterviewCoach API",
    description="Local MVP. Not a production-ready public service."
)
orchestrator = InterviewOrchestrator()


@app.middleware("http")
async def hide_unexpected_errors(request: Request, call_next):
    """Log only the type: a traceback could contain a resume or an answer."""
    try:
        return await call_next(request)
    except Exception as error:
        logger.error("Unexpected error: %s", type(error).__name__)
        return error_response(500, "internal_error", "Something went wrong")


# Added last, so it is the outermost layer and also covers error responses.
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_allowed_origins(),
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type"]
)


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, error: RequestValidationError):
    # FastAPI's default response repeats the input, which may contain a resume.
    fields = [
        ".".join(str(part) for part in item["loc"] if part != "body")
        for item in error.errors()
    ]
    return error_response(
        422, "validation_error", "Some fields are missing or invalid", fields
    )


@app.exception_handler(SessionNotFoundError)
async def handle_not_found(request: Request, error: SessionNotFoundError):
    return error_response(404, "session_not_found", str(error))


@app.exception_handler(SessionError)
async def handle_session_error(request: Request, error: SessionError):
    return error_response(409, "invalid_state", str(error))


@app.exception_handler(LLMError)
async def handle_llm_error(request: Request, error: LLMError):
    return error_response(
        503, "model_unavailable", "The AI service is unavailable. Please try again"
    )


# The agents raise RuntimeError when a model reply is empty, cut off or invalid.
@app.exception_handler(RuntimeError)
async def handle_invalid_reply(request: Request, error: RuntimeError):
    logger.error("Model step failed: %s", type(error).__name__)
    return error_response(
        502,
        "model_invalid_response",
        "The AI service returned an unusable reply. Please try again"
    )


@app.exception_handler(HTTPException)
async def handle_http_error(request: Request, error: HTTPException):
    return error_response(error.status_code, "http_error", str(error.detail))


# The endpoints use "def" and not "async def" on purpose. FastAPI runs them in
# worker threads, so a slow Gemini call does not block other requests.


@app.get("/health")
def health() -> HealthResponse:
    return HealthResponse()


@app.post(
    "/api/interviews",
    status_code=201,
    responses=document_errors(422, 502, 503)
)
def create_interview(config: InterviewConfig) -> InterviewView:
    """Generate the interview plan and return the first question.

    If this fails nothing is stored, so send the same request again.
    """
    session_id = orchestrator.create_session(config)

    try:
        return orchestrator.start(session_id)
    except Exception:
        # The client never got the ID, so do not keep the resume in memory.
        orchestrator.delete_session(session_id)
        raise


@app.get("/api/interviews/{session_id}", responses=document_errors(404))
def get_interview(session_id: str) -> InterviewView:
    return orchestrator.get_view(session_id)


@app.post(
    "/api/interviews/{session_id}/answer",
    responses=document_errors(404, 409, 422, 502, 503)
)
def submit_answer(session_id: str, request: AnswerRequest) -> InterviewView:
    """Save the answer, analyze it and return the next question.

    After a 502 or 503 the answer is already saved. Do not send it again: call
    /resume to retry, or /continue to move on without feedback.
    """
    return orchestrator.submit_answer(
        session_id, request.question_id, request.answer
    )


@app.post(
    "/api/interviews/{session_id}/skip",
    responses=document_errors(404, 409, 422)
)
def skip_question(session_id: str, request: SkipRequest) -> InterviewView:
    return orchestrator.skip_question(session_id, request.question_id)


@app.post(
    "/api/interviews/{session_id}/resume",
    responses=document_errors(404, 409, 502, 503)
)
def resume_interview(session_id: str) -> InterviewView:
    """Retry the step that failed. Available when recovery_available is true."""
    return orchestrator.resume(session_id)


@app.post(
    "/api/interviews/{session_id}/continue",
    responses=document_errors(404, 409)
)
def continue_interview(session_id: str) -> InterviewView:
    """Pass the step that failed. Available when recovery_available is true.

    The answer is kept. If it has no analysis, the report says so.
    """
    return orchestrator.continue_without_analysis(session_id)


@app.get(
    "/api/interviews/{session_id}/report",
    responses=document_errors(404, 409)
)
def get_report(session_id: str) -> FeedbackReport:
    """Return the final report. Available when is_completed is true."""
    return orchestrator.get_report(session_id)


@app.delete(
    "/api/interviews/{session_id}",
    status_code=204,
    responses=document_errors(404)
)
def delete_interview(session_id: str) -> None:
    orchestrator.delete_session(session_id)

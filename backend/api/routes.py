"""The endpoints. They only pass requests on: the services hold the logic."""
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from api.errors import document_errors
from models import InterviewConfig
from services.feedback_report import FeedbackReport
from services.interview_orchestrator import InterviewOrchestrator
from services.interview_session import InterviewView

router = APIRouter()
orchestrator = InterviewOrchestrator()


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


class SkipRequest(BaseModel):
    question_id: int = Field(description="The ID of the current question.")


class AnswerRequest(SkipRequest):
    model_config = ConfigDict(str_strip_whitespace=True)

    answer: str = Field(min_length=1, max_length=20000)


# The endpoints use "def" and not "async def" on purpose. FastAPI runs them in
# worker threads, so a slow Gemini call does not block other requests.


@router.get("/health")
def health() -> HealthResponse:
    return HealthResponse()


@router.post(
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


@router.get("/api/interviews/{session_id}", responses=document_errors(404))
def get_interview(session_id: str) -> InterviewView:
    return orchestrator.get_view(session_id)


@router.post(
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


@router.post(
    "/api/interviews/{session_id}/skip",
    responses=document_errors(404, 409, 422)
)
def skip_question(session_id: str, request: SkipRequest) -> InterviewView:
    return orchestrator.skip_question(session_id, request.question_id)


@router.post(
    "/api/interviews/{session_id}/resume",
    responses=document_errors(404, 409, 502, 503)
)
def resume_interview(session_id: str) -> InterviewView:
    """Retry the step that failed. Available when recovery_available is true."""
    return orchestrator.resume(session_id)


@router.post(
    "/api/interviews/{session_id}/continue",
    responses=document_errors(404, 409)
)
def continue_interview(session_id: str) -> InterviewView:
    """Pass the step that failed. Available when recovery_available is true.

    The answer is kept. If it has no analysis, the report says so.
    """
    return orchestrator.continue_without_analysis(session_id)


@router.get(
    "/api/interviews/{session_id}/report",
    responses=document_errors(404, 409)
)
def get_report(session_id: str) -> FeedbackReport:
    """Return the final report. Available when is_completed is true."""
    return orchestrator.get_report(session_id)


@router.delete(
    "/api/interviews/{session_id}",
    status_code=204,
    responses=document_errors(404)
)
def delete_interview(session_id: str) -> None:
    orchestrator.delete_session(session_id)

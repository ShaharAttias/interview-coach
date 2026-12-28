"""REST API for InterviewCoach.

This is a local MVP, not a production-ready public service: there are no user
accounts or rate limits, and sessions are kept in the memory of one process. Run
a single worker. A restart (or --reload) deletes all sessions.

Start from the backend folder: .venv/bin/uvicorn main:app
Interactive documentation: http://127.0.0.1:8000/docs
"""
import logging
import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from api.errors import add_error_handlers, error_response
from api.routes import router

logger = logging.getLogger(__name__)

DEFAULT_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173"


def get_allowed_origins() -> list[str]:
    """Read a comma-separated list from the ALLOWED_ORIGINS variable."""
    value = os.getenv("ALLOWED_ORIGINS") or DEFAULT_ORIGINS
    origins = [origin.strip().rstrip("/") for origin in value.split(",")]

    if "*" in origins:
        raise ValueError("ALLOWED_ORIGINS must list specific origins, not *")

    return [origin for origin in origins if origin]


app = FastAPI(
    title="InterviewCoach API",
    description="Local MVP. Not a production-ready public service."
)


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

add_error_handlers(app)
app.include_router(router)

"""REST API for InterviewCoach. In production it also serves the React build.

Interviews are kept in the memory of one process, so run a single worker. A
restart (or --reload) deletes all of them.

Start from the backend folder: .venv/bin/uvicorn main:app
Interactive documentation (local only): http://127.0.0.1:8000/docs
"""
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from api import routes, visitors
from api.errors import add_error_handlers, error_response
from core.settings import Settings, settings

logger = logging.getLogger(__name__)

CLEANUP_SECONDS = 60

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; font-src 'self' data:; img-src 'self' data:; "
        "object-src 'none'; base-uri 'none'; form-action 'self'; "
        "frame-ancestors 'none'"
    ),
    "Permissions-Policy": "microphone=(self), camera=(), geolocation=()",
    "Referrer-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Delete expired interviews in the background, even without any requests."""
    async def clean_up():
        while True:
            await asyncio.sleep(CLEANUP_SECONDS)
            routes.orchestrator.delete_expired()

    task = asyncio.create_task(clean_up())
    yield
    task.cancel()


def check_size(request: Request, max_bytes: int):
    """Refuse a large body before reading it."""
    if "transfer-encoding" in request.headers:
        return error_response(411, "http_error", "Content-Length is required")

    # The server guarantees that this is a number and that the body matches it.
    if int(request.headers.get("content-length", 0)) > max_bytes:
        return error_response(413, "too_large", "That is too much text")


def create_app(settings: Settings) -> FastAPI:
    app = FastAPI(
        title="InterviewCoach API",
        lifespan=lifespan,
        openapi_url=None if settings.production else "/openapi.json",
    )
    guard = visitors.VisitorGuard(settings) if settings.production else None

    @app.middleware("http")
    async def guard_api(request: Request, call_next):
        """Every /api/ URL passes here, so a new endpoint is protected as well."""
        error = check_size(request, settings.max_request_bytes)
        request.state.visitor = visitors.LOCAL_VISITOR

        if error or not guard or not request.scope["path"].startswith("/api/"):
            return error or await call_next(request)

        response = guard.check(request) or await call_next(request)
        guard.set_cookie(request, response)
        return response

    @app.middleware("http")
    async def finish_response(request: Request, call_next):
        try:
            response = await call_next(request)
        except Exception as error:
            # Only the type: a traceback could contain a resume or an answer.
            logger.error("Unexpected error: %s", type(error).__name__)
            response = error_response(500, "internal_error", "Something went wrong")

        if settings.production:
            response.headers.update(SECURITY_HEADERS)
            # Vite gives every asset a new name when its content changes.
            is_asset = request.scope["path"].startswith("/assets/")
            response.headers["Cache-Control"] = (
                "public, max-age=31536000, immutable"
                if is_asset and response.status_code == 200 else "no-store"
            )
        return response

    if not settings.production:
        # Added last, so it also covers error responses. In production the
        # frontend has the same origin, so no other site needs access.
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.allowed_origins,
            allow_methods=["GET", "POST", "DELETE"],
            allow_headers=["Content-Type"]
        )

    add_error_handlers(app)
    app.include_router(routes.router)

    if settings.frontend_dir:
        # Comes last, and serves only files that exist. The frontend has one page,
        # so an unknown URL is a JSON 404 and never the HTML page.
        app.mount("/", StaticFiles(directory=settings.frontend_dir, html=True))

    return app


app = create_app(settings)

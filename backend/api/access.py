"""The gate in front of the public demo.

One shared access code opens the demo. Each browser then gets its own random
cookie, and an interview can be used only with the cookie that created it. This is
not a user account system. Everything is in memory, so a restart asks for the code
again.
"""
import hmac
import secrets
import time
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from api.errors import document_errors, error_response
from core.limits import DAY, HOUR, MINUTE, RateLimiter
from core.settings import Settings

COOKIE = "demo_visitor"
VISIT_SECONDS = 12 * HOUR
WRONG_CODES_PER_MINUTE = 20  # All visitors together
MAX_VISITORS = 500

ACCESS_PATH = "/api/access"
CREATE_PATH = "/api/interviews"
LOCAL_VISITOR = "local"  # Without the gate everyone is the same visitor.


class DemoGate:
    """Decides which requests may reach the API. Used in production only."""

    def __init__(self, settings: Settings, clock=time.monotonic):
        self._code = settings.demo_access_code.encode()
        self._origins = settings.allowed_origins
        self._clock = clock
        # Cookies are sent over plain HTTP only when testing on this computer.
        self.secure_cookie = all(o.startswith("https:") for o in self._origins)

        self._visitors: dict[str, tuple[str, float]] = {}  # Token: (ID, end)
        self._wrong_codes = RateLimiter(WRONG_CODES_PER_MINUTE, MINUTE, clock)
        self._requests = RateLimiter(settings.requests_per_minute, MINUTE, clock)
        self._hourly = RateLimiter(settings.interviews_per_hour, HOUR, clock)
        self._daily = RateLimiter(settings.interviews_per_day, DAY, clock)

    def find_visitor(self, request: Request) -> str | None:
        visitor, end = self._visitors.get(request.cookies.get(COOKIE, ""), ("", 0))
        return visitor if self._clock() < end else None

    def check(self, request: Request) -> JSONResponse | None:
        """Return the error for a request that must stop here, or None."""
        # Browsers always send Origin with these methods, and a page on another
        # site cannot change it. This prevents cross-site request forgery.
        if (
            request.method not in ("GET", "HEAD")
            and request.headers.get("origin") not in self._origins
        ):
            return error_response(
                403, "origin_not_allowed", "This address may not use the demo"
            )

        if request.scope["path"] == ACCESS_PATH:
            return None

        visitor = self.find_visitor(request)
        if visitor is None:
            return error_response(
                401, "access_required", "Enter the access code to use the demo"
            )
        request.state.visitor = visitor

        if not self._requests.allow(visitor):
            return limit_response("Too many requests. Wait a minute and try again.")

        if request.method == "POST" and request.scope["path"] == CREATE_PATH:
            if not self._hourly.allow(visitor):
                return limit_response(
                    "You've started several interviews in the last hour. "
                    "Please try again later."
                )
            if not self._daily.allow():
                return limit_response(
                    "The demo has reached its limit of new interviews for today. "
                    "Please try again tomorrow."
                )
        return None

    def enter(self, code: str) -> str | None:
        """Return a new cookie value, or None if the code is wrong."""
        if not hmac.compare_digest(code.strip().encode(), self._code):
            return None

        now = self._clock()
        self._visitors = {
            token: visit for token, visit in self._visitors.items()
            if visit[1] > now
        }
        if len(self._visitors) >= MAX_VISITORS:
            del self._visitors[next(iter(self._visitors))]  # The oldest one

        token = secrets.token_urlsafe(32)
        self._visitors[token] = (uuid4().hex, now + VISIT_SECONDS)
        return token

    def allow_wrong_code(self) -> bool:
        return self._wrong_codes.allow()


def limit_response(message: str) -> JSONResponse:
    return error_response(429, "limit_reached", message)


def get_visitor(request: Request) -> str:
    """The visitor that the gate recognized. Fails if the gate was skipped."""
    return request.state.visitor


Visitor = Annotated[str, Depends(get_visitor)]

router = APIRouter()


class AccessState(BaseModel):
    granted: bool


class AccessRequest(BaseModel):
    code: str = Field(min_length=1, max_length=200)


@router.get(ACCESS_PATH)
async def get_access(request: Request) -> AccessState:
    gate: DemoGate | None = request.app.state.gate
    return AccessState(
        granted=gate is None or gate.find_visitor(request) is not None
    )


@router.post(ACCESS_PATH, responses=document_errors(403, 422, 429))
async def enter_demo(body: AccessRequest, request: Request, response: Response):
    gate: DemoGate | None = request.app.state.gate

    if gate:
        token = gate.enter(body.code)

        if token is None:
            if not gate.allow_wrong_code():
                return limit_response("Too many attempts. Wait a minute and try again.")
            return error_response(403, "wrong_code", "That access code isn't right")

        response.set_cookie(
            COOKIE,
            token,
            max_age=VISIT_SECONDS,
            path="/api",
            httponly=True,
            secure=gate.secure_cookie,
            samesite="strict",
        )
    return AccessState(granted=True)

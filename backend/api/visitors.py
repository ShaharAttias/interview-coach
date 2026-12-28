"""Anonymous visitors of the public demo.

Anyone may start an interview. Doing so gives the browser its own random cookie,
and the interview can be used only with that cookie. There are no accounts.
Everything is in memory, so a restart forgets all visitors and interviews.
"""
import secrets
import time
from typing import Annotated
from uuid import uuid4

from fastapi import Depends, Request, Response
from fastapi.responses import JSONResponse

from api.errors import error_response
from core.limits import DAY, HOUR, MINUTE, RateLimiter
from core.settings import Settings

COOKIE = "demo_visitor"
VISIT_SECONDS = 12 * HOUR  # Starts again with every new interview

CREATE_PATH = "/api/interviews"
LOCAL_VISITOR = "local"  # In local development everyone is the same visitor.


class VisitorGuard:
    """Decides which requests may reach the API. Used in production only."""

    def __init__(self, settings: Settings, clock=time.monotonic):
        self._origins = settings.allowed_origins
        self._clock = clock
        # Cookies are sent over plain HTTP only when testing on this computer.
        self.secure_cookie = all(o.startswith("https:") for o in self._origins)

        self._visitors: dict[str, tuple[str, float]] = {}  # Token: (ID, end)
        self._requests = RateLimiter(settings.requests_per_minute, MINUTE, clock)
        self._hourly = RateLimiter(settings.interviews_per_hour, HOUR, clock)
        self._daily = RateLimiter(settings.interviews_per_day, DAY, clock)

    def find_visitor(self, token: str) -> str | None:
        visitor, end = self._visitors.get(token, ("", 0))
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

        token = request.cookies.get(COOKIE, "")
        visitor = self.find_visitor(token)
        is_new_interview = (
            request.method == "POST" and request.scope["path"] == CREATE_PATH
        )

        if visitor is None and not is_new_interview:
            # Without a known cookie there is no interview to use.
            return error_response(404, "session_not_found", "Unknown session")

        if visitor and not self._requests.allow(visitor):
            return limit_response("Too many requests. Wait a minute and try again.")

        if is_new_interview:
            if visitor and not self._hourly.allow(visitor):
                return limit_response(
                    "You've started several interviews in the last hour. "
                    "Please try again later."
                )
            # Checked before a visitor is added, so it also limits their number.
            if not self._daily.allow():
                return limit_response(
                    "The demo has reached its limit of new interviews for today. "
                    "Please try again tomorrow."
                )
            if visitor is None:
                token, visitor = secrets.token_urlsafe(32), uuid4().hex
                self._requests.allow(visitor)
                self._hourly.allow(visitor)

            self._remember(token, visitor)
            request.state.new_cookie = token

        request.state.visitor = visitor
        return None

    def _remember(self, token: str, visitor: str) -> None:
        now = self._clock()
        self._visitors = {
            key: visit for key, visit in self._visitors.items() if visit[1] > now
        }
        self._visitors[token] = (visitor, now + VISIT_SECONDS)

    def set_cookie(self, request: Request, response: Response) -> None:
        """Send the cookie after a request that started an interview."""
        token = getattr(request.state, "new_cookie", None)
        if token:
            response.set_cookie(
                COOKIE,
                token,
                max_age=VISIT_SECONDS,
                path="/api",
                httponly=True,
                secure=self.secure_cookie,
                samesite="strict",
            )


def limit_response(message: str) -> JSONResponse:
    return error_response(429, "limit_reached", message)


def get_visitor(request: Request) -> str:
    """The visitor that the guard recognized. Fails if the guard was skipped."""
    return request.state.visitor


Visitor = Annotated[str, Depends(get_visitor)]

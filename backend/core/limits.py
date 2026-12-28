"""Usage limits that are kept in memory.

They protect a small demo from mistakes and casual misuse. A restart resets them,
so they are not a spending cap. Set a quota at the model provider for that.
"""
import time
from collections import deque
from collections.abc import Callable
from threading import Lock

MINUTE = 60
HOUR = 60 * MINUTE
DAY = 24 * HOUR


class LimitError(Exception):
    """A limit was reached. The message is written for the user."""


class RateLimiter:
    """Allows a number of events per key within a sliding period."""

    def __init__(
        self,
        limit: int,
        seconds: float,
        clock: Callable[[], float] = time.monotonic
    ):
        self.limit = limit
        self.seconds = seconds
        self._clock = clock
        self._events: dict[str, deque[float]] = {}
        self._lock = Lock()

    def allow(self, key: str = "") -> bool:
        """Count one event, unless the limit has been reached."""
        with self._lock:
            start = self._clock() - self.seconds

            # Forget old events of every key, so unused keys do not add up.
            for name, events in list(self._events.items()):
                while events and events[0] <= start:
                    events.popleft()
                if not events:
                    del self._events[name]

            events = self._events.setdefault(key, deque())
            if len(events) >= self.limit:
                return False

            events.append(self._clock())
            return True

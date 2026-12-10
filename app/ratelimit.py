import math
import time
from collections import deque
from collections.abc import Callable
from threading import Lock


class SlidingWindowLimiter:
    """Allows at most `limit` events per key in any `window` seconds.

    State lives in process memory, so each Cloud Run instance keeps its own
    counters. With max-instances=3 the worst case is three times the limit.
    """

    def __init__(
        self,
        limit: int,
        window: float,
        clock: Callable[[], float] = time.monotonic,
        max_keys: int = 10_000,
    ) -> None:
        self.limit = limit
        self.window = window
        self._clock = clock
        self._max_keys = max_keys
        self._events: dict[str, deque[float]] = {}
        self._lock = Lock()

    def hit(self, key: str) -> int:
        """Records an event for `key`. Returns 0 if allowed, otherwise the
        seconds to wait. Rejected events are not recorded."""
        with self._lock:
            now = self._clock()
            events = self._events_for(key, now)
            if len(events) >= self.limit:
                return self._wait(events, now)
            events.append(now)
            return 0

    def retry_after(self, key: str) -> int:
        """Like `hit` but without recording anything."""
        with self._lock:
            now = self._clock()
            events = self._events_for(key, now)
            return self._wait(events, now) if len(events) >= self.limit else 0

    def reset(self) -> None:
        with self._lock:
            self._events.clear()

    def _wait(self, events: deque[float], now: float) -> int:
        return max(1, math.ceil(events[0] + self.window - now))

    def _events_for(self, key: str, now: float) -> deque[float]:
        events = self._events.get(key)
        if events is None:
            if len(self._events) >= self._max_keys:
                self._evict(now)
            events = self._events[key] = deque()
        while events and events[0] <= now - self.window:
            events.popleft()
        return events

    def _evict(self, now: float) -> None:
        cutoff = now - self.window
        for key in [k for k, events in self._events.items() if not events or events[-1] <= cutoff]:
            del self._events[key]
        if len(self._events) >= self._max_keys:
            for key in list(self._events)[: len(self._events) // 2]:
                del self._events[key]

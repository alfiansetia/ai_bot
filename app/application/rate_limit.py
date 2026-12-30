"""Rate limiter sliding-window di memori (satu proses)."""

import time
from collections import defaultdict, deque
from collections.abc import Callable


class SlidingWindowRateLimiter:
    def __init__(
        self,
        max_requests: int,
        window_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if max_requests <= 0:
            raise ValueError("Batas jumlah permintaan rate limit harus lebih besar dari 0.")
        if window_seconds <= 0:
            raise ValueError("Jendela waktu rate limit harus lebih besar dari 0.")
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._clock = clock
        self._events: dict[tuple[int, int], deque[float]] = defaultdict(deque)

    def allow(self, key: tuple[int, int]) -> bool:
        """Catat satu percobaan; False bila jendela untuk key sudah penuh."""
        now = self._clock()
        events = self._events[key]
        cutoff = now - self.window_seconds
        while events and events[0] <= cutoff:
            events.popleft()
        if len(events) >= self.max_requests:
            return False
        events.append(now)
        return True

import time
from collections import defaultdict, deque

from app.core.exceptions import ErrorCode, GatewayError


class LoginRateLimiter:
    """Counts failed logins per key (client IP + email) in a sliding window.

    In memory, so each gateway replica counts on its own. Put a shared limiter (Redis, or the
    load balancer) in front if you run several replicas and need a hard global limit."""

    MAX_KEYS = 10_000

    def __init__(self, max_failures: int, window_seconds: int) -> None:
        self.max_failures = max_failures
        self.window = window_seconds
        self._failures: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, key: str, now: float) -> deque[float]:
        hits = self._failures[key]
        while hits and now - hits[0] > self.window:
            hits.popleft()
        if not hits:
            self._failures.pop(key, None)
        return hits

    def check(self, key: str) -> None:
        now = time.monotonic()
        hits = self._prune(key, now)
        if len(hits) >= self.max_failures:
            retry_after = max(1, int(self.window - (now - hits[0])))
            raise GatewayError(ErrorCode.RATE_LIMIT_EXCEEDED, headers={"Retry-After": str(retry_after)})

    def record_failure(self, key: str) -> None:
        if len(self._failures) >= self.MAX_KEYS:
            now = time.monotonic()
            for k in list(self._failures):
                self._prune(k, now)
            if len(self._failures) >= self.MAX_KEYS:
                self._failures.pop(next(iter(self._failures)))
        self._failures[key].append(time.monotonic())

    def reset(self, key: str) -> None:
        self._failures.pop(key, None)

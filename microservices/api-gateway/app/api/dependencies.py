"""Dependency wiring. Tests swap these through app.dependency_overrides."""

from functools import lru_cache

from fastapi import Request

from app.clients.upstream import Upstreams
from app.core.config import get_settings
from app.core.rate_limit import LoginRateLimiter


def get_upstreams(request: Request) -> Upstreams:
    return request.app.state.upstreams


@lru_cache
def get_login_limiter() -> LoginRateLimiter:
    cfg = get_settings().rate_limit
    return LoginRateLimiter(cfg.login_max_failures, cfg.login_window_seconds)

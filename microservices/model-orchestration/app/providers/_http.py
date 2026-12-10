"""Shared HTTP plumbing for providers spoken to over plain HTTP (Ollama, vLLM)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx2

from app.core.config import InferenceSettings
from app.core.exceptions import ErrorCode, ProviderError

_STATUS_CODES = {
    400: ErrorCode.INVALID_CONFIGURATION,
    401: ErrorCode.AUTHENTICATION_FAILED,
    403: ErrorCode.AUTHENTICATION_FAILED,
    404: ErrorCode.MODEL_NOT_FOUND,
    408: ErrorCode.REQUEST_TIMEOUT,
    422: ErrorCode.INVALID_CONFIGURATION,
    429: ErrorCode.RATE_LIMIT_EXCEEDED,
}


def build_http_client(
    base_url: str, settings: InferenceSettings, headers: dict[str, str] | None = None
) -> httpx2.AsyncClient:
    # No read timeout: streams can pause for a long time while a model thinks. The chat
    # service enforces first-token / idle / total deadlines instead.
    timeout = httpx2.Timeout(connect=settings.connect_timeout_seconds, read=None, write=30.0, pool=10.0)
    return httpx2.AsyncClient(base_url=base_url, headers=headers or {}, timeout=timeout)


def raise_for_status(status_code: int, body: str) -> None:
    if status_code < 400:
        return
    code = _STATUS_CODES.get(status_code)
    if code is None:
        code = ErrorCode.PROVIDER_UNAVAILABLE if status_code >= 500 else ErrorCode.INTERNAL_ERROR
    raise ProviderError(code, detail=f"HTTP {status_code}: {body}")


@asynccontextmanager
async def translate_http_errors() -> AsyncIterator[None]:
    try:
        yield
    except httpx2.TimeoutException as err:
        raise ProviderError(ErrorCode.REQUEST_TIMEOUT, detail=type(err).__name__) from err
    except httpx2.RequestError as err:
        raise ProviderError(ErrorCode.PROVIDER_UNAVAILABLE, detail=type(err).__name__) from err

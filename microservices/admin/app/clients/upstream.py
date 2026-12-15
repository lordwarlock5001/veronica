"""HTTP clients for the services behind the admin service."""

import logging
from typing import Any

import httpx2

from app.core.config import get_settings
from app.core.exceptions import AdminError

logger = logging.getLogger(__name__)


class Upstreams:
    def __init__(
        self,
        users: httpx2.AsyncClient | None = None,
        models: httpx2.AsyncClient | None = None,
        conversations: httpx2.AsyncClient | None = None,
    ) -> None:
        cfg = get_settings().services
        timeout = httpx2.Timeout(cfg.timeout_seconds, connect=cfg.connect_timeout_seconds)
        self.users = users or httpx2.AsyncClient(base_url=cfg.users_url, timeout=timeout)
        self.models = models or httpx2.AsyncClient(base_url=cfg.model_orchestration_url, timeout=timeout)
        self.conversations = conversations or httpx2.AsyncClient(base_url=cfg.conversations_url, timeout=timeout)

    async def close(self) -> None:
        await self.users.aclose()
        await self.models.aclose()
        await self.conversations.aclose()


_CODES = {400: "INVALID_REQUEST", 401: "AUTHENTICATION_FAILED", 403: "ACCESS_DENIED", 404: "NOT_FOUND", 409: "CONFLICT"}


def _parse_error(response: httpx2.Response) -> AdminError:
    """Users answers {"detail": "..."}, model-orchestration {"error": {"code", "message"}}."""
    status = response.status_code
    code, message, details = _CODES.get(status, "INVALID_REQUEST"), "The request was rejected.", None
    try:
        body = response.json()
    except ValueError:
        body = {}
    if isinstance(body.get("error"), dict):
        code = body["error"].get("code", code)
        message = body["error"].get("message", message)
        details = body["error"].get("details")
    elif isinstance(body.get("detail"), str):
        message = body["detail"]
    return AdminError(str(code), str(message), status if status in (400, 401, 403, 404, 409, 422) else 400, details)


async def call(
    client: httpx2.AsyncClient,
    method: str,
    path: str,
    *,
    json: Any = None,
    params: dict | None = None,
    token: str | None = None,
) -> Any:
    try:
        response = await client.request(
            method,
            path,
            json=json,
            params={k: v for k, v in (params or {}).items() if v is not None},
            headers={"Authorization": f"Bearer {token}"} if token else None,
        )
    except httpx2.TimeoutException:
        raise AdminError("REQUEST_TIMEOUT", "An upstream service did not respond in time.", 504) from None
    except httpx2.RequestError as err:
        logger.warning("upstream unreachable: %s", type(err).__name__)
        raise AdminError("SERVICE_UNAVAILABLE", "An upstream service is unavailable.", 503) from None

    if response.status_code >= 500:
        logger.error("upstream returned %s for %s %s", response.status_code, method, path)
        raise AdminError("SERVICE_UNAVAILABLE", "An upstream service failed.", 502)
    if response.status_code >= 400:
        raise _parse_error(response)
    return response.json() if response.content else None

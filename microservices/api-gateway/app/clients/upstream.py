"""HTTP clients for the services behind the gateway."""

import logging
from typing import Any

import httpx2

from app.core.config import get_settings
from app.core.exceptions import ErrorCode, GatewayError

logger = logging.getLogger(__name__)

_STATUS_TO_CODE = {
    400: ErrorCode.INVALID_REQUEST,
    401: ErrorCode.AUTHENTICATION_FAILED,
    403: ErrorCode.ACCESS_DENIED,
    404: ErrorCode.NOT_FOUND,
    409: ErrorCode.CONFLICT,
}


class Upstreams:
    """Owns one pooled client per service. Created at startup, closed at shutdown."""

    def __init__(
        self,
        users: httpx2.AsyncClient | None = None,
        models: httpx2.AsyncClient | None = None,
        admin: httpx2.AsyncClient | None = None,
        conversations: httpx2.AsyncClient | None = None,
    ) -> None:
        cfg = get_settings().services
        self.users = users or httpx2.AsyncClient(
            base_url=cfg.users_url,
            timeout=httpx2.Timeout(cfg.users_timeout_seconds, connect=cfg.connect_timeout_seconds),
        )
        # No read timeout: chat streams pause while a model thinks. model-orchestration
        # enforces first-token and idle deadlines itself.
        self.models = models or httpx2.AsyncClient(
            base_url=cfg.model_orchestration_url,
            timeout=httpx2.Timeout(connect=cfg.connect_timeout_seconds, read=None, write=30.0, pool=10.0),
        )

        # The admin service lists users and model configurations; reads can be slow, so no read timeout.
        self.admin = admin or httpx2.AsyncClient(
            base_url=cfg.admin_url,
            timeout=httpx2.Timeout(60.0, connect=cfg.connect_timeout_seconds),
        )

        self.conversations = conversations or httpx2.AsyncClient(
            base_url=cfg.conversations_url,
            timeout=httpx2.Timeout(30.0, connect=cfg.connect_timeout_seconds),
        )

    async def close(self) -> None:
        await self.users.aclose()
        await self.models.aclose()
        await self.admin.aclose()
        await self.conversations.aclose()


async def call_users(
    client: httpx2.AsyncClient, method: str, path: str, json: Any = None
) -> dict | None:
    """Call the users service and translate its errors into gateway errors.

    The users service answers {"detail": "..."}; its 4xx messages are written for clients, but
    anything else (5xx, unreadable body) becomes a generic error so internals never leak."""
    try:
        response = await client.request(method, path, json=json)
    except httpx2.TimeoutException:
        raise GatewayError(ErrorCode.REQUEST_TIMEOUT) from None
    except httpx2.RequestError as err:
        logger.warning("users service unreachable: %s", type(err).__name__)
        raise GatewayError(ErrorCode.SERVICE_UNAVAILABLE, status_code=503) from None

    if response.status_code < 400:
        return response.json() if response.content else None

    if response.status_code >= 500:
        logger.error("users service returned %s for %s %s", response.status_code, method, path)
        raise GatewayError(ErrorCode.SERVICE_UNAVAILABLE)
    code = _STATUS_TO_CODE.get(response.status_code, ErrorCode.INVALID_REQUEST)
    message = None
    try:
        detail = response.json().get("detail")
        if isinstance(detail, str):
            message = detail
    except ValueError:
        pass
    raise GatewayError(code, message, status_code=response.status_code if response.status_code in _STATUS_TO_CODE else 400)

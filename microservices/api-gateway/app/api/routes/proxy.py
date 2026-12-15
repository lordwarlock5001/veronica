"""Reverse proxy to model-orchestration.

The gateway authenticates every request and applies coarse authorization (who may call which
route). model-orchestration still checks per-model grants and re-verifies the token, so a
mistake here is not the only line of defence.

Only these routes are forwarded; everything else is a 404. Request and response headers are
allow-listed, and bodies are streamed so chat SSE reaches the browser as it is produced."""

import logging
from collections.abc import AsyncIterator

import httpx2
from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from app.api.dependencies import get_upstreams
from app.clients.upstream import Upstreams
from app.core.config import get_settings
from app.core.exceptions import ErrorCode, GatewayError
from app.core.security import CurrentUser, get_current_user, require_admin

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["model-orchestration"])

REQUEST_HEADERS = ("content-type", "accept", "accept-language", "authorization")
RESPONSE_HEADERS = ("content-type", "content-length", "cache-control", "x-request-id", "x-accel-buffering", "retry-after")


def _safe_path(path: str) -> None:
    if any(part in ("..", ".") for part in path.split("/")):
        raise GatewayError(ErrorCode.NOT_FOUND)


async def _body_chunks(upstream: httpx2.Response) -> AsyncIterator[bytes]:
    # Closing in `finally` also covers the browser aborting mid-stream: Starlette cancels this
    # generator, the upstream connection closes, and model-orchestration stops the provider call.
    try:
        async for chunk in upstream.aiter_raw():
            yield chunk
    finally:
        await upstream.aclose()


async def forward(request: Request, upstream_path: str, client: httpx2.AsyncClient) -> StreamingResponse:
    limit = get_settings().app.max_body_bytes
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        raise GatewayError(ErrorCode.PAYLOAD_TOO_LARGE)
    body = await request.body()
    if len(body) > limit:
        raise GatewayError(ErrorCode.PAYLOAD_TOO_LARGE)

    headers = {k: v for k, v in request.headers.items() if k.lower() in REQUEST_HEADERS}
    headers["accept-encoding"] = "identity"  # relayed bytes must not need decoding here
    if request.client:
        headers["x-forwarded-for"] = request.client.host

    upstream_request = client.build_request(
        request.method, upstream_path, params=request.query_params, content=body, headers=headers
    )
    try:
        upstream = await client.send(upstream_request, stream=True)
    except httpx2.TimeoutException:
        raise GatewayError(ErrorCode.REQUEST_TIMEOUT) from None
    except httpx2.RequestError as err:
        logger.warning("upstream %s unreachable: %s", client.base_url, type(err).__name__)
        raise GatewayError(ErrorCode.SERVICE_UNAVAILABLE, status_code=503) from None

    response_headers = {k: v for k, v in upstream.headers.items() if k.lower() in RESPONSE_HEADERS}
    return StreamingResponse(_body_chunks(upstream), status_code=upstream.status_code, headers=response_headers)


@router.get("/users/{user_id}/models")
async def user_models(
    user_id: str,
    request: Request,
    user: CurrentUser = Depends(get_current_user),
    upstreams: Upstreams = Depends(get_upstreams),
):
    if not user.can_access(user_id):
        raise GatewayError(ErrorCode.ACCESS_DENIED)
    return await forward(request, f"/api/v1/users/{user_id}/models", upstreams.models)


@router.api_route("/models", methods=["GET", "POST"])
@router.api_route("/models/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
async def models(
    request: Request,
    path: str = "",
    user: CurrentUser = Depends(get_current_user),
    upstreams: Upstreams = Depends(get_upstreams),
):
    _safe_path(path)
    # Reading models is open to any signed-in user (orchestration filters to their grants);
    # registering, changing, testing and granting access are admin-only.
    if request.method != "GET" and not user.is_admin:
        raise GatewayError(ErrorCode.ACCESS_DENIED, "Admin role required.")
    return await forward(request, f"/api/v1/models{'/' + path if path else ''}", upstreams.models)


@router.api_route("/chat/{path:path}", methods=["POST"])
async def chat(
    path: str,
    request: Request,
    user: CurrentUser = Depends(get_current_user),
    upstreams: Upstreams = Depends(get_upstreams),
):
    _safe_path(path)
    return await forward(request, f"/api/v1/chat/{path}", upstreams.models)


@router.api_route("/admin/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], tags=["admin"])
async def admin(
    path: str,
    request: Request,
    _: CurrentUser = Depends(require_admin),
    upstreams: Upstreams = Depends(get_upstreams),
):
    """The admin panel's API. The admin service re-checks the admin role on the forwarded token."""
    _safe_path(path)
    return await forward(request, f"/api/v1/admin/{path}", upstreams.admin)


# Saved chats. The conversations service verifies the token itself and only ever returns the
# caller's own conversations. Only these two shapes are forwarded; its internal admin route
# (/by-user/{id}) is not reachable from here.
@router.api_route("/conversations", methods=["GET", "DELETE"], tags=["conversations"])
@router.api_route("/conversations/{conversation_id}", methods=["GET", "PUT", "DELETE"], tags=["conversations"])
async def conversations(
    request: Request,
    conversation_id: str = "",
    _: CurrentUser = Depends(get_current_user),
    upstreams: Upstreams = Depends(get_upstreams),
):
    _safe_path(conversation_id)
    path = f"/api/v1/conversations/{conversation_id}" if conversation_id else "/api/v1/conversations"
    return await forward(request, path, upstreams.conversations)

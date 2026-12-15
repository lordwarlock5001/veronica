import logging

from fastapi import APIRouter, Depends, Request, status

from app.api.dependencies import get_login_limiter, get_upstreams
from app.clients.upstream import Upstreams, call_users
from app.core.config import get_settings
from app.core.exceptions import ErrorCode, GatewayError
from app.core.rate_limit import LoginRateLimiter
from app.core.security import CurrentUser, create_token, decode_token, get_current_user
from app.schemas.auth import (
    AccessTokenResponse,
    ForgotPasswordRequest,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserOut,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

BAD_LOGIN = "Invalid email or password."


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, upstreams: Upstreams = Depends(get_upstreams)):
    user = await call_users(upstreams.users, "POST", "/users", payload.model_dump(exclude_none=True))
    await _grant_default_models(upstreams, user["id"])
    return user


async def _grant_default_models(upstreams: Upstreams, user_id: str) -> None:
    """Give a new account the configured default models. Best effort: a failure is logged and an
    admin can grant access later, so registration itself still succeeds."""
    model_ids = get_settings().access.default_model_ids
    if not model_ids:
        return
    token, _ = create_token("api-gateway", True, "access")  # internal call, admin role
    for index, model_id in enumerate(model_ids):
        try:
            response = await upstreams.models.post(
                f"/api/v1/models/{model_id}/access",
                json={"user_id": user_id, "permissions": ["chat", "stream"], "is_default": index == 0},
                headers={"Authorization": f"Bearer {token}"},
            )
            if response.status_code >= 400:
                logger.warning("granting %s to %s failed: HTTP %s", model_id, user_id, response.status_code)
        except Exception as err:
            logger.warning("granting %s to %s failed: %s", model_id, user_id, type(err).__name__)


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    upstreams: Upstreams = Depends(get_upstreams),
    limiter: LoginRateLimiter = Depends(get_login_limiter),
):
    key = f"{request.client.host if request.client else 'unknown'}:{payload.email.lower()}"
    limiter.check(key)
    try:
        user = await call_users(upstreams.users, "POST", "/users/authenticate", payload.model_dump())
    except GatewayError as err:
        if err.code == ErrorCode.AUTHENTICATION_FAILED:
            limiter.record_failure(key)
            raise GatewayError(ErrorCode.AUTHENTICATION_FAILED, BAD_LOGIN) from None
        raise
    limiter.reset(key)
    is_admin = user.get("role") == "admin"
    access, expires_in = create_token(user["id"], is_admin, "access")
    refresh, _ = create_token(user["id"], is_admin, "refresh")
    return TokenResponse(access_token=access, refresh_token=refresh, expires_in=expires_in, user=user)


@router.post("/refresh", response_model=AccessTokenResponse)
async def refresh(payload: RefreshRequest, upstreams: Upstreams = Depends(get_upstreams)):
    claims = decode_token(payload.refresh_token, "refresh")
    # Re-read the user: a deactivated account or a changed role takes effect here.
    try:
        user = await call_users(upstreams.users, "GET", f"/users/{claims['sub']}")
    except GatewayError as err:
        if err.code == ErrorCode.NOT_FOUND:
            raise GatewayError(ErrorCode.AUTHENTICATION_FAILED, "Invalid or expired token.") from None
        raise
    if not user["is_active"]:
        raise GatewayError(ErrorCode.AUTHENTICATION_FAILED, "Invalid or expired token.")
    access, expires_in = create_token(user["id"], user.get("role") == "admin", "access")
    return AccessTokenResponse(access_token=access, expires_in=expires_in)


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser = Depends(get_current_user), upstreams: Upstreams = Depends(get_upstreams)):
    return await call_users(upstreams.users, "GET", f"/users/{user.id}")


@router.post("/password/forgot", status_code=status.HTTP_202_ACCEPTED)
async def forgot_password(payload: ForgotPasswordRequest, upstreams: Upstreams = Depends(get_upstreams)):
    return await call_users(upstreams.users, "POST", "/users/password/forgot", payload.model_dump())


@router.post("/password/reset")
async def reset_password(payload: ResetPasswordRequest, upstreams: Upstreams = Depends(get_upstreams)):
    return await call_users(upstreams.users, "POST", "/users/password/reset", payload.model_dump())

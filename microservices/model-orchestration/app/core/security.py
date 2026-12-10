from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings
from app.core.exceptions import ErrorCode, OrchestrationError

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class CurrentUser:
    id: str
    is_admin: bool


def _roles(claims: dict, role_claim: str) -> list[str]:
    value = claims.get(role_claim)
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [str(v) for v in value]
    return []


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> CurrentUser:
    if credentials is None:
        raise OrchestrationError(ErrorCode.AUTHENTICATION_FAILED)
    cfg = get_settings().auth
    try:
        claims = jwt.decode(
            credentials.credentials,
            cfg.jwt_secret,
            algorithms=cfg.algorithms,
            issuer=cfg.issuer,
            audience=cfg.audience,
            options={"require": ["sub", "exp"]},
        )
    except jwt.PyJWTError:
        raise OrchestrationError(
            ErrorCode.AUTHENTICATION_FAILED, "Invalid or expired access token."
        ) from None
    return CurrentUser(id=str(claims["sub"]), is_admin=cfg.admin_role in _roles(claims, cfg.role_claim))


async def require_admin(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if not user.is_admin:
        raise OrchestrationError(ErrorCode.ACCESS_DENIED, "Admin role required.")
    return user


def create_access_token(user_id: str, roles: list[str] | None = None, expires_in: int = 3600) -> str:
    """Issue a token signed with the configured secret. Used by tests and scripts/dev_token.py;
    in production tokens come from Veronica's auth service."""
    cfg = get_settings().auth
    now = datetime.now(UTC)
    claims = {"sub": user_id, "iat": now, "exp": now + timedelta(seconds=expires_in)}
    if roles:
        claims[cfg.role_claim] = roles
    if cfg.issuer:
        claims["iss"] = cfg.issuer
    if cfg.audience:
        claims["aud"] = cfg.audience
    return jwt.encode(claims, cfg.jwt_secret, algorithm=cfg.algorithms[0])

from dataclasses import dataclass

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings
from app.core.exceptions import AdminError

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class CurrentUser:
    id: str
    is_admin: bool
    token: str  # forwarded to model-orchestration, which re-checks the admin role itself


def _roles(claims: dict, role_claim: str) -> list[str]:
    value = claims.get(role_claim)
    return [value] if isinstance(value, str) else [str(v) for v in value] if isinstance(value, list) else []


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> CurrentUser:
    if credentials is None:
        raise AdminError("AUTHENTICATION_FAILED", "Authentication required.", 401)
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
        raise AdminError("AUTHENTICATION_FAILED", "Invalid or expired token.", 401) from None
    # Refresh tokens use a different key, so only access tokens get this far.
    if claims.get("type") != "access":
        raise AdminError("AUTHENTICATION_FAILED", "Invalid or expired token.", 401)
    return CurrentUser(
        id=str(claims["sub"]),
        is_admin=cfg.admin_role in _roles(claims, cfg.role_claim),
        token=credentials.credentials,
    )


async def require_admin(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if not user.is_admin:
        raise AdminError("ACCESS_DENIED", "Admin role required.", 403)
    return user

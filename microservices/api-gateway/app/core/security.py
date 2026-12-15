import hashlib
import hmac
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings
from app.core.exceptions import ErrorCode, GatewayError

bearer_scheme = HTTPBearer(auto_error=False)

TokenType = Literal["access", "refresh"]


@dataclass(frozen=True)
class CurrentUser:
    id: str
    is_admin: bool

    def can_access(self, user_id: str) -> bool:
        return self.is_admin or self.id == user_id


def _signing_key(token_type: TokenType) -> str:
    """Refresh tokens use a key derived from the secret. Downstream services only know the
    access-token secret, so a leaked or replayed refresh token is rejected by them."""
    secret = get_settings().auth.jwt_secret
    if token_type == "access":
        return secret
    return hmac.new(secret.encode(), b"veronica-refresh-token", hashlib.sha256).hexdigest()


def create_token(user_id: str, is_admin: bool, token_type: TokenType) -> tuple[str, int]:
    """Returns (token, lifetime in seconds)."""
    cfg = get_settings().auth
    ttl = (
        timedelta(minutes=cfg.access_token_ttl_minutes)
        if token_type == "access"
        else timedelta(days=cfg.refresh_token_ttl_days)
    )
    now = datetime.now(UTC)
    claims: dict = {"sub": user_id, "type": token_type, "jti": uuid.uuid4().hex, "iat": now, "exp": now + ttl}
    if token_type == "access":
        # Roles are only trusted from access tokens; a refresh re-reads them from the users service.
        claims[cfg.role_claim] = [cfg.admin_role] if is_admin else ["user"]
    if cfg.issuer:
        claims["iss"] = cfg.issuer
    if cfg.audience:
        claims["aud"] = cfg.audience
    token = jwt.encode(claims, _signing_key(token_type), algorithm=cfg.algorithms[0])
    return token, int(ttl.total_seconds())


def decode_token(token: str, token_type: TokenType) -> dict:
    cfg = get_settings().auth
    try:
        claims = jwt.decode(
            token,
            _signing_key(token_type),
            algorithms=cfg.algorithms,
            issuer=cfg.issuer,
            audience=cfg.audience,
            options={"require": ["sub", "exp"]},
        )
    except jwt.PyJWTError:
        raise GatewayError(
            ErrorCode.AUTHENTICATION_FAILED,
            "Invalid or expired token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    if claims.get("type") != token_type:
        raise GatewayError(
            ErrorCode.AUTHENTICATION_FAILED, "Invalid or expired token.", headers={"WWW-Authenticate": "Bearer"}
        )
    return claims


def _is_admin(claims: dict) -> bool:
    cfg = get_settings().auth
    value = claims.get(cfg.role_claim)
    roles = [value] if isinstance(value, str) else value if isinstance(value, list) else []
    return cfg.admin_role in roles


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> CurrentUser:
    if credentials is None:
        raise GatewayError(ErrorCode.AUTHENTICATION_FAILED, headers={"WWW-Authenticate": "Bearer"})
    claims = decode_token(credentials.credentials, "access")
    return CurrentUser(id=str(claims["sub"]), is_admin=_is_admin(claims))


async def require_admin(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if not user.is_admin:
        raise GatewayError(ErrorCode.ACCESS_DENIED, "Admin role required.")
    return user

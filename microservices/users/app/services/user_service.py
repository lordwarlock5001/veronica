import asyncio
import logging
from datetime import UTC, datetime, timedelta

from pymongo.errors import DuplicateKeyError

from app.core.config import get_settings
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    generate_reset_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.repositories.user_repository import UserRepository
from app.schemas.user import UserCreate, UserList, UserOut, UserUpdate

logger = logging.getLogger(__name__)


class UserNotFoundError(Exception):
    pass


class UserConflictError(Exception):
    pass


class InvalidResetTokenError(Exception):
    pass


class InvalidCredentialsError(Exception):
    pass


def _now() -> datetime:
    return datetime.now(UTC)


def _duplicate_field(err: DuplicateKeyError) -> str:
    key = (err.details or {}).get("keyPattern") or {}
    return next(iter(key), "field")


def to_user_out(doc: dict) -> UserOut:
    return UserOut(
        id=str(doc["_id"]),
        email=doc["email"],
        username=doc["username"],
        full_name=doc.get("full_name"),
        is_active=doc.get("is_active", True),
        role=doc.get("role", "user"),
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )


class UserService:
    def __init__(self, repo: UserRepository | None = None) -> None:
        self.repo = repo or UserRepository()

    async def create_user(self, data: UserCreate) -> UserOut:
        now = _now()
        doc = {
            "email": data.email.lower(),
            "username": data.username,
            "full_name": data.full_name,
            "password_hash": hash_password(data.password),
            "is_active": True,
            "role": "user",  # promoted only through update_user (admin) or scripts/set_role.py
            "created_at": now,
            "updated_at": now,
        }
        try:
            created = await self.repo.insert(doc)
        except DuplicateKeyError as err:
            raise UserConflictError(f"A user with this {_duplicate_field(err)} already exists")
        return to_user_out(created)

    async def authenticate(self, email: str, password: str) -> UserOut:
        """Verify credentials. Every failure raises the same error, and a bcrypt check runs
        even for unknown emails so response time doesn't reveal which emails exist."""
        doc = await self.repo.get_by_email(email.lower())
        hashed = doc["password_hash"] if doc else DUMMY_PASSWORD_HASH
        ok = await asyncio.to_thread(verify_password, password, hashed)
        if not doc or not ok or not doc.get("is_active", True):
            raise InvalidCredentialsError
        return to_user_out(doc)

    async def list_users(
        self, search: str | None, role: str | None, is_active: bool | None, skip: int, limit: int
    ) -> UserList:
        docs, total = await self.repo.list(search, role, is_active, skip, limit)
        return UserList(items=[to_user_out(d) for d in docs], total=total)

    async def get_user(self, user_id: str) -> UserOut:
        doc = await self.repo.get_by_id(user_id)
        if not doc:
            raise UserNotFoundError
        return to_user_out(doc)

    async def update_user(self, user_id: str, data: UserUpdate) -> UserOut:
        fields = data.model_dump(exclude_unset=True, exclude_none=True)
        if "email" in fields:
            fields["email"] = fields["email"].lower()
        if not fields:
            return await self.get_user(user_id)
        fields["updated_at"] = _now()
        try:
            doc = await self.repo.update(user_id, fields)
        except DuplicateKeyError as err:
            raise UserConflictError(f"A user with this {_duplicate_field(err)} already exists")
        if not doc:
            raise UserNotFoundError
        return to_user_out(doc)

    async def delete_user(self, user_id: str) -> None:
        if not await self.repo.delete(user_id):
            raise UserNotFoundError

    async def forgot_password(self, email: str) -> str | None:
        """Creates a reset token if the user exists. Returns the raw token (or None)."""
        user = await self.repo.get_by_email(email.lower())
        if not user or not user.get("is_active", True):
            return None
        token = generate_reset_token()
        ttl = get_settings().password_reset.token_ttl_minutes
        await self.repo.save_reset_token(user["_id"], hash_token(token), _now() + timedelta(minutes=ttl))
        # TODO: send the token by email once a mail/notification service exists.
        logger.info("Password reset token issued for user %s", user["_id"])
        return token

    async def reset_password(self, token: str, new_password: str) -> None:
        record = await self.repo.pop_reset_token(hash_token(token))
        # The TTL index cleans up lazily (~every 60s), so check expiry here too.
        if not record or record["expires_at"].replace(tzinfo=UTC) < _now():
            raise InvalidResetTokenError
        updated = await self.repo.update(
            str(record["user_id"]),
            {"password_hash": hash_password(new_password), "updated_at": _now()},
        )
        if not updated:
            raise InvalidResetTokenError

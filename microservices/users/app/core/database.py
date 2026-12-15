from pymongo import ASCENDING, AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import get_settings
from app.core.singleton import SingletonMeta

USERS_COLLECTION = "veronica_users"
PASSWORD_RESETS_COLLECTION = "veronica_password_resets"


class MongoDB(metaclass=SingletonMeta):
    """Single shared MongoDB client for the whole process."""

    def __init__(self) -> None:
        self._client: AsyncMongoClient | None = None
        self._db: AsyncDatabase | None = None

    async def connect(self) -> None:
        if self._client is not None:
            return
        cfg = get_settings().mongodb
        kwargs = {}
        if cfg.username:
            kwargs.update(
                username=cfg.username, password=cfg.password, authSource=cfg.auth_source
            )
        self._client = AsyncMongoClient(cfg.uri, **kwargs)
        self._db = self._client[cfg.database]
        await self._client.admin.command("ping")
        await self._ensure_indexes()

    async def close(self) -> None:
        if self._client is not None:
            await self._client.close()
            self._client = None
            self._db = None

    @property
    def db(self) -> AsyncDatabase:
        if self._db is None:
            raise RuntimeError("MongoDB is not connected. Call connect() first.")
        return self._db

    async def _ensure_indexes(self) -> None:
        await self.db[USERS_COLLECTION].create_index([("email", ASCENDING)], unique=True)
        await self.db[USERS_COLLECTION].create_index([("username", ASCENDING)], unique=True)
        resets = self.db[PASSWORD_RESETS_COLLECTION]
        await resets.create_index([("token_hash", ASCENDING)], unique=True)
        # MongoDB deletes expired reset tokens automatically.
        await resets.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0)

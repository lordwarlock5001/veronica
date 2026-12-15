from pymongo import DESCENDING, AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import get_settings
from app.core.singleton import SingletonMeta

CONVERSATIONS_COLLECTION = "veronica_conversations"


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
            kwargs.update(username=cfg.username, password=cfg.password, authSource=cfg.auth_source)
        self._client = AsyncMongoClient(cfg.uri, **kwargs)
        self._db = self._client[cfg.database]
        await self._client.admin.command("ping")
        collection = self._db[CONVERSATIONS_COLLECTION]
        # One conversation id per user; the list view sorts a user's chats by last activity.
        await collection.create_index([("user_id", 1), ("id", 1)], unique=True)
        await collection.create_index([("user_id", 1), ("updatedAt", DESCENDING)])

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

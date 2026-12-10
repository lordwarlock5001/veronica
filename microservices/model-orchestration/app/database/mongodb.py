from pymongo import ASCENDING, AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import get_settings
from app.core.singleton import SingletonMeta

MODEL_CONFIGURATIONS = "model_configurations"
USER_MODEL_ACCESS = "user_model_access"


class MongoDB(metaclass=SingletonMeta):
    """Single shared MongoDB client for the whole process."""

    def __init__(self) -> None:
        self._client: AsyncMongoClient | None = None
        self._db: AsyncDatabase | None = None

    async def connect(self) -> None:
        if self._client is not None:
            return
        cfg = get_settings().mongodb
        kwargs: dict = {"tz_aware": True}
        if cfg.username:
            kwargs.update(username=cfg.username, password=cfg.password, authSource=cfg.auth_source)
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
        models = self.db[MODEL_CONFIGURATIONS]
        await models.create_index([("name", ASCENDING)], unique=True)
        await models.create_index([("provider", ASCENDING)])
        access = self.db[USER_MODEL_ACCESS]
        await access.create_index([("user_id", ASCENDING), ("model_config_id", ASCENDING)], unique=True)
        await access.create_index([("model_config_id", ASCENDING)])
        # At most one default model per user.
        await access.create_index(
            [("user_id", ASCENDING)],
            unique=True,
            partialFilterExpression={"is_default": True},
            name="one_default_per_user",
        )

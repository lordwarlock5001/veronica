from datetime import UTC, datetime

from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase

from app.database.mongodb import USER_MODEL_ACCESS
from app.schemas.access import AccessGrant


def _to_grant(doc: dict) -> AccessGrant:
    return AccessGrant.model_validate(doc)


class AccessRepository:
    def __init__(self, db: AsyncDatabase) -> None:
        self.collection = db[USER_MODEL_ACCESS]

    async def upsert(
        self, user_id: str, model_config_id: str, permissions: list[str], is_default: bool, granted_by: str
    ) -> AccessGrant:
        doc = await self.collection.find_one_and_update(
            {"user_id": user_id, "model_config_id": model_config_id},
            {
                "$set": {"permissions": sorted(set(permissions)), "is_default": is_default, "granted_by": granted_by},
                "$setOnInsert": {"created_at": datetime.now(UTC)},
            },
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return _to_grant(doc)

    async def get(self, user_id: str, model_config_id: str) -> AccessGrant | None:
        doc = await self.collection.find_one({"user_id": user_id, "model_config_id": model_config_id})
        return _to_grant(doc) if doc else None

    async def get_default(self, user_id: str) -> AccessGrant | None:
        doc = await self.collection.find_one({"user_id": user_id, "is_default": True})
        return _to_grant(doc) if doc else None

    async def list_for_user(self, user_id: str) -> list[AccessGrant]:
        return [_to_grant(doc) async for doc in self.collection.find({"user_id": user_id})]

    async def list_for_model(self, model_config_id: str) -> list[AccessGrant]:
        return [_to_grant(doc) async for doc in self.collection.find({"model_config_id": model_config_id})]

    async def clear_default(self, user_id: str) -> None:
        await self.collection.update_many({"user_id": user_id, "is_default": True}, {"$set": {"is_default": False}})

    async def delete(self, user_id: str, model_config_id: str) -> bool:
        result = await self.collection.delete_one({"user_id": user_id, "model_config_id": model_config_id})
        return bool(result.deleted_count)

    async def delete_for_user(self, user_id: str) -> None:
        await self.collection.delete_many({"user_id": user_id})

    async def delete_for_model(self, model_config_id: str) -> None:
        await self.collection.delete_many({"model_config_id": model_config_id})

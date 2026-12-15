from app.core.database import CONVERSATIONS_COLLECTION, MongoDB

_PROJECTION = {"_id": 0, "user_id": 0}


class ConversationRepository:
    """Every query is scoped by user_id, so one user can never reach another's conversations."""

    @property
    def collection(self):
        return MongoDB().db[CONVERSATIONS_COLLECTION]

    async def list(self, user_id: str, skip: int, limit: int) -> tuple[list[dict], int]:
        query = {"user_id": user_id}
        total = await self.collection.count_documents(query)
        cursor = self.collection.find(query, _PROJECTION).sort("updatedAt", -1).skip(skip).limit(limit)
        return [doc async for doc in cursor], total

    async def get(self, user_id: str, conversation_id: str) -> dict | None:
        return await self.collection.find_one({"user_id": user_id, "id": conversation_id}, _PROJECTION)

    async def exists(self, user_id: str, conversation_id: str) -> bool:
        return await self.collection.count_documents({"user_id": user_id, "id": conversation_id}, limit=1) > 0

    async def count(self, user_id: str) -> int:
        return await self.collection.count_documents({"user_id": user_id})

    async def upsert(self, user_id: str, conversation_id: str, data: dict) -> dict:
        return await self.collection.find_one_and_update(
            {"user_id": user_id, "id": conversation_id},
            {"$set": data},
            upsert=True,
            return_document=True,
            projection=_PROJECTION,
        )

    async def delete(self, user_id: str, conversation_id: str) -> bool:
        result = await self.collection.delete_one({"user_id": user_id, "id": conversation_id})
        return bool(result.deleted_count)

    async def delete_all(self, user_id: str) -> int:
        return (await self.collection.delete_many({"user_id": user_id})).deleted_count

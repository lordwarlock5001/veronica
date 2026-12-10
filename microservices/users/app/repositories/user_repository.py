from datetime import datetime

from bson import ObjectId
from bson.errors import InvalidId
from pymongo import ReturnDocument

from app.core.database import PASSWORD_RESETS_COLLECTION, USERS_COLLECTION, MongoDB


def to_object_id(user_id: str) -> ObjectId | None:
    try:
        return ObjectId(user_id)
    except (InvalidId, TypeError):
        return None


class UserRepository:
    """Raw MongoDB access for users and password reset tokens."""

    @property
    def users(self):
        return MongoDB().db[USERS_COLLECTION]

    @property
    def resets(self):
        return MongoDB().db[PASSWORD_RESETS_COLLECTION]

    async def insert(self, doc: dict) -> dict:
        result = await self.users.insert_one(doc)
        return {**doc, "_id": result.inserted_id}

    async def get_by_id(self, user_id: str) -> dict | None:
        oid = to_object_id(user_id)
        return await self.users.find_one({"_id": oid}) if oid else None

    async def get_by_email(self, email: str) -> dict | None:
        return await self.users.find_one({"email": email})

    async def update(self, user_id: str, fields: dict) -> dict | None:
        oid = to_object_id(user_id)
        if not oid:
            return None
        return await self.users.find_one_and_update(
            {"_id": oid}, {"$set": fields}, return_document=ReturnDocument.AFTER
        )

    async def delete(self, user_id: str) -> bool:
        oid = to_object_id(user_id)
        if not oid:
            return False
        result = await self.users.delete_one({"_id": oid})
        if result.deleted_count:
            await self.resets.delete_many({"user_id": oid})
        return bool(result.deleted_count)

    async def save_reset_token(self, user_id: ObjectId, token_hash: str, expires_at: datetime) -> None:
        # Only the latest token stays valid.
        await self.resets.delete_many({"user_id": user_id})
        await self.resets.insert_one(
            {"user_id": user_id, "token_hash": token_hash, "expires_at": expires_at}
        )

    async def pop_reset_token(self, token_hash: str) -> dict | None:
        """Fetch and delete in one step, so a token can be used only once."""
        return await self.resets.find_one_and_delete({"token_hash": token_hash})

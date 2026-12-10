from datetime import datetime

from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.core.exceptions import ErrorCode, OrchestrationError
from app.database.mongodb import MODEL_CONFIGURATIONS
from app.schemas.model import ModelConfiguration


def _conflict() -> OrchestrationError:
    return OrchestrationError(
        ErrorCode.INVALID_CONFIGURATION, "A model configuration with this id or name already exists.", status_code=409
    )


def _to_model(doc: dict) -> ModelConfiguration:
    return ModelConfiguration.model_validate({**doc, "id": doc["_id"]})


class ModelRepository:
    def __init__(self, db: AsyncDatabase) -> None:
        self.collection = db[MODEL_CONFIGURATIONS]

    async def insert(self, doc: dict) -> ModelConfiguration:
        try:
            await self.collection.insert_one(doc)
        except DuplicateKeyError:
            raise _conflict() from None
        return _to_model(doc)

    async def get(self, config_id: str) -> ModelConfiguration | None:
        doc = await self.collection.find_one({"_id": config_id})
        return _to_model(doc) if doc else None

    async def find(self, ids: list[str] | None = None, active_only: bool = False) -> list[ModelConfiguration]:
        query: dict = {}
        if ids is not None:
            query["_id"] = {"$in": ids}
        if active_only:
            query["is_active"] = True
        return [_to_model(doc) async for doc in self.collection.find(query).sort("name")]

    async def update(self, config_id: str, fields: dict) -> ModelConfiguration | None:
        try:
            doc = await self.collection.find_one_and_update(
                {"_id": config_id}, {"$set": fields}, return_document=ReturnDocument.AFTER
            )
        except DuplicateKeyError:
            raise _conflict() from None
        return _to_model(doc) if doc else None

    async def delete(self, config_id: str) -> bool:
        result = await self.collection.delete_one({"_id": config_id})
        return bool(result.deleted_count)

    async def record_health(self, config_id: str, health: dict, success_at: datetime | None) -> None:
        fields: dict = {"health": health}
        if success_at is not None:
            fields["last_successful_health_check_at"] = success_at
        # Deliberately not touching updated_at: health is not a configuration change.
        await self.collection.update_one({"_id": config_id}, {"$set": fields})

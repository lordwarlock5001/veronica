"""Dependency wiring. Tests swap any of these through app.dependency_overrides."""

from functools import lru_cache

from fastapi import Depends
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import get_settings
from app.core.credentials import CredentialResolver
from app.database.mongodb import MongoDB
from app.factories import FactoryRegistry, ModelFactory, default_registry
from app.repositories.access_repository import AccessRepository
from app.repositories.model_repository import ModelRepository
from app.services.access_service import AccessService
from app.services.chat_service import ChatService, StreamRegistry
from app.services.model_service import ModelService


def get_db() -> AsyncDatabase:
    return MongoDB().db


def get_registry() -> FactoryRegistry:
    return default_registry


@lru_cache
def get_model_factory() -> ModelFactory:
    settings = get_settings()
    return ModelFactory(default_registry, CredentialResolver(settings.credentials), settings.inference)


@lru_cache
def get_stream_registry() -> StreamRegistry:
    return StreamRegistry()


def get_model_repository(db: AsyncDatabase = Depends(get_db)) -> ModelRepository:
    return ModelRepository(db)


def get_access_repository(db: AsyncDatabase = Depends(get_db)) -> AccessRepository:
    return AccessRepository(db)


def get_model_service(
    models: ModelRepository = Depends(get_model_repository),
    access: AccessRepository = Depends(get_access_repository),
    model_factory: ModelFactory = Depends(get_model_factory),
    registry: FactoryRegistry = Depends(get_registry),
) -> ModelService:
    return ModelService(models, access, model_factory, registry, get_settings().inference)


def get_access_service(
    models: ModelRepository = Depends(get_model_repository),
    access: AccessRepository = Depends(get_access_repository),
) -> AccessService:
    return AccessService(models, access)


def get_chat_service(
    model_factory: ModelFactory = Depends(get_model_factory),
    streams: StreamRegistry = Depends(get_stream_registry),
) -> ChatService:
    return ChatService(model_factory, streams, get_settings().inference)

import asyncio
import logging
from datetime import datetime

from app.core.config import InferenceSettings
from app.core.credentials import CredentialResolver
from app.core.exceptions import ErrorCode, OrchestrationError
from app.factories.base import BaseModelFactory
from app.schemas.model import ModelConfiguration

logger = logging.getLogger(__name__)


class FactoryRegistry:
    """Maps provider names to factory classes. Adding a provider = one register() call."""

    def __init__(self) -> None:
        self._factories: dict[str, type[BaseModelFactory]] = {}

    def register(self, factory_cls: type[BaseModelFactory]) -> type[BaseModelFactory]:
        self._factories[factory_cls.provider] = factory_cls
        return factory_cls

    def get(self, provider: str) -> type[BaseModelFactory]:
        try:
            return self._factories[provider]
        except KeyError:
            supported = ", ".join(sorted(self._factories))
            raise OrchestrationError(
                ErrorCode.INVALID_CONFIGURATION, f"Unsupported provider '{provider}'. Supported: {supported}."
            ) from None

    def providers(self) -> list[str]:
        return sorted(self._factories)


class ModelFactory:
    """Hands out configured provider factories, one per model configuration.

    Factories are cached so clients and connection pools are reused across requests; a changed
    configuration (new updated_at) gets a fresh factory."""

    # Replaced factories may still be serving a stream, so they are closed after a grace period.
    RETIRE_AFTER_SECONDS = 900

    def __init__(self, registry: FactoryRegistry, credentials: CredentialResolver, settings: InferenceSettings) -> None:
        self.registry = registry
        self.credentials = credentials
        self.settings = settings
        self._cache: dict[str, tuple[datetime, BaseModelFactory]] = {}
        self._lock = asyncio.Lock()
        self._retiring: set[asyncio.Task] = set()

    async def get(self, model_config: ModelConfiguration) -> BaseModelFactory:
        cached = self._cache.get(model_config.id)
        if cached and cached[0] == model_config.updated_at:
            return cached[1]
        async with self._lock:
            cached = self._cache.get(model_config.id)
            if cached and cached[0] == model_config.updated_at:
                return cached[1]
            factory = self.registry.get(model_config.provider)(self.credentials, self.settings)
            await factory.config(model_config)
            self._cache[model_config.id] = (model_config.updated_at, factory)
        if cached:
            self._retire(cached[1])
        return factory

    def evict(self, model_config_id: str) -> None:
        cached = self._cache.pop(model_config_id, None)
        if cached:
            self._retire(cached[1])

    def _retire(self, factory: BaseModelFactory) -> None:
        async def close_later() -> None:
            await asyncio.sleep(self.RETIRE_AFTER_SECONDS)
            await factory.aclose()

        task = asyncio.create_task(close_later())
        self._retiring.add(task)
        task.add_done_callback(self._retiring.discard)

    async def close(self) -> None:
        for task in list(self._retiring):
            task.cancel()
        for _, factory in self._cache.values():
            try:
                await factory.aclose()
            except Exception:
                logger.warning("Failed to close %s factory", factory.provider, exc_info=True)
        self._cache.clear()

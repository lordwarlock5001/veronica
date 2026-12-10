import asyncio
import logging
import time
import uuid
from datetime import UTC, datetime

from app.core.config import InferenceSettings
from app.core.exceptions import ErrorCode, OrchestrationError
from app.core.security import CurrentUser
from app.factories import FactoryRegistry, ModelFactory
from app.repositories.access_repository import AccessRepository
from app.repositories.model_repository import ModelRepository
from app.schemas.model import (
    ErrorInfo,
    HealthCheckResult,
    ModelConfiguration,
    ModelConfigurationCreate,
    ModelConfigurationInput,
    ModelConfigurationUpdate,
)

logger = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(UTC)


class ModelService:
    def __init__(
        self,
        models: ModelRepository,
        access: AccessRepository,
        model_factory: ModelFactory,
        registry: FactoryRegistry,
        settings: InferenceSettings,
    ) -> None:
        self.models = models
        self.access = access
        self.model_factory = model_factory
        self.registry = registry
        self.settings = settings

    def _validate(self, data: ModelConfigurationInput) -> None:
        self.registry.get(data.provider).validate_configuration(data)

    @staticmethod
    def _fields(data: ModelConfigurationInput) -> dict:
        fields = data.model_dump(mode="python", exclude={"id"})
        # Keep explicit nulls the admin set (e.g. fallbacks: null), drop unset defaults.
        fields["parameters"] = data.parameters.model_dump(exclude_unset=True)
        return fields

    async def create(self, admin: CurrentUser, data: ModelConfigurationCreate) -> ModelConfiguration:
        self._validate(data)
        now = _now()
        doc = {
            "_id": data.id or f"mc_{uuid.uuid4().hex[:12]}",
            **self._fields(data),
            "created_by": admin.id,
            "created_at": now,
            "updated_at": now,
        }
        return await self.models.insert(doc)

    async def list_all(self) -> list[ModelConfiguration]:
        return await self.models.find()

    async def get(self, config_id: str) -> ModelConfiguration:
        config = await self.models.get(config_id)
        if config is None:
            raise OrchestrationError(ErrorCode.MODEL_NOT_FOUND)
        return config

    async def update(self, config_id: str, data: ModelConfigurationUpdate) -> ModelConfiguration:
        self._validate(data)
        config = await self.models.update(config_id, {**self._fields(data), "updated_at": _now()})
        if config is None:
            raise OrchestrationError(ErrorCode.MODEL_NOT_FOUND)
        self.model_factory.evict(config_id)
        return config

    async def delete(self, config_id: str) -> None:
        if not await self.models.delete(config_id):
            raise OrchestrationError(ErrorCode.MODEL_NOT_FOUND)
        await self.access.delete_for_model(config_id)
        self.model_factory.evict(config_id)

    async def test(self, config_id: str) -> HealthCheckResult:
        """Connectivity test: builds the provider client and asks the provider about the model."""
        config = await self.get(config_id)
        started = time.perf_counter()
        error: OrchestrationError | None = None
        try:
            factory = await self.model_factory.get(config)
            await asyncio.wait_for(factory.health_check(), timeout=self.settings.health_check_timeout_seconds)
        except TimeoutError:
            error = OrchestrationError(ErrorCode.REQUEST_TIMEOUT)
        except OrchestrationError as err:
            error = err
        except Exception:
            logger.exception("Health check crashed", extra={"fields": {"model_config_id": config_id}})
            error = OrchestrationError(ErrorCode.INTERNAL_ERROR)

        checked_at = _now()
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        status = "unhealthy" if error else "healthy"
        await self.models.record_health(
            config_id,
            {"status": status, "checked_at": checked_at, "latency_ms": latency_ms, "error_code": error.code if error else None},
            success_at=None if error else checked_at,
        )
        logger.info(
            "health_check",
            extra={
                "fields": {
                    "event": "health_check",
                    "model_config_id": config_id,
                    "provider": config.provider,
                    "model_id": config.model_id,
                    "status": status,
                    "latency_ms": latency_ms,
                    "error_code": error.code if error else None,
                    "detail": error.detail if error else None,
                }
            },
        )
        return HealthCheckResult(
            model_config_id=config_id,
            status=status,
            checked_at=checked_at,
            latency_ms=latency_ms,
            error=ErrorInfo(code=error.code, message=error.message) if error else None,
        )

    async def test_all_active(self) -> None:
        for config in await self.models.find(active_only=True):
            await self.test(config.id)

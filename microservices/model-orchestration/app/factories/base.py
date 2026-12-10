from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from typing import ClassVar, Literal, overload

from pydantic import BaseModel, ValidationError

from app.core.config import InferenceSettings
from app.core.credentials import CredentialResolver
from app.core.exceptions import ErrorCode, OrchestrationError
from app.providers.base import ProviderAdapter
from app.schemas.chat import ChatMessage, ChatResult
from app.schemas.model import ModelConfigurationInput
from app.schemas.streaming import ProviderChunk


class BaseModelFactory(ABC):
    """The abstract factory every provider implements.

    config() validates a model configuration and builds the provider client; chat() runs
    inference and returns either a ChatResult or an async iterator of ProviderChunks."""

    provider: ClassVar[str]
    connection_schema: ClassVar[type[BaseModel]]

    def __init__(self, credentials: CredentialResolver, settings: InferenceSettings) -> None:
        self.credentials = credentials
        self.settings = settings

    @classmethod
    def validate_configuration(cls, model_config: ModelConfigurationInput) -> BaseModel:
        """Check provider-specific settings without touching the network."""
        try:
            return cls.connection_schema.model_validate(model_config.connection)
        except ValidationError as err:
            problems = "; ".join(
                f"{'.'.join(str(p) for p in e['loc']) or 'connection'}: {e['msg']}" for e in err.errors()
            )
            raise OrchestrationError(
                ErrorCode.INVALID_CONFIGURATION, f"Invalid {cls.provider} connection settings: {problems}"
            ) from None

    @abstractmethod
    async def config(self, model_config: ModelConfigurationInput) -> None:
        """Validate the configuration, resolve credentials and initialise the provider client."""

    @overload
    async def chat(self, messages: list[ChatMessage], stream: Literal[False] = False, **kwargs) -> ChatResult: ...
    @overload
    async def chat(self, messages: list[ChatMessage], stream: Literal[True], **kwargs) -> AsyncIterator[ProviderChunk]: ...

    @abstractmethod
    async def chat(
        self, messages: list[ChatMessage], stream: bool = False, **kwargs
    ) -> ChatResult | AsyncIterator[ProviderChunk]:
        """Generate a response. kwargs are generation parameters that override the defaults."""

    @abstractmethod
    async def health_check(self) -> None:
        """Raise ProviderError if the provider or model is unavailable."""

    async def aclose(self) -> None:
        """Release clients created in config()."""


class AdapterBackedFactory(BaseModelFactory):
    """Shared chat/health plumbing: subclasses only implement config(), which builds the adapter."""

    def __init__(self, credentials: CredentialResolver, settings: InferenceSettings) -> None:
        super().__init__(credentials, settings)
        self._adapter: ProviderAdapter | None = None
        self._defaults: dict = {}

    def _install(self, adapter: ProviderAdapter, model_config: ModelConfigurationInput) -> None:
        self._adapter = adapter
        # exclude_unset keeps explicit nulls, e.g. {"fallbacks": null} to turn a default off.
        self._defaults = model_config.parameters.model_dump(exclude_unset=True)

    @property
    def adapter(self) -> ProviderAdapter:
        if self._adapter is None:
            raise OrchestrationError(ErrorCode.INTERNAL_ERROR, detail=f"{self.provider} factory used before config()")
        return self._adapter

    async def chat(self, messages, stream=False, **kwargs):
        params = {**self._defaults, **{k: v for k, v in kwargs.items() if v is not None}}
        if stream:
            return self.adapter.stream(messages, params)
        return await self.adapter.complete(messages, params)

    async def health_check(self) -> None:
        await self.adapter.health_check()

    async def aclose(self) -> None:
        if self._adapter is not None:
            await self._adapter.aclose()

import os

from anthropic import AsyncAnthropic
from pydantic import BaseModel, ConfigDict, HttpUrl

from app.core.exceptions import ErrorCode, OrchestrationError, ProviderError
from app.factories.base import AdapterBackedFactory
from app.providers.anthropic import AnthropicAdapter
from app.schemas.model import ModelConfigurationInput


class AnthropicConnection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    base_url: HttpUrl | None = None  # only for a gateway/proxy in front of the API


class AnthropicFactory(AdapterBackedFactory):
    provider = "anthropic"
    connection_schema = AnthropicConnection

    async def config(self, model_config: ModelConfigurationInput) -> None:
        connection = self.validate_configuration(model_config)
        if connection.base_url and model_config.credential_ref is None:
            # Without an explicit credential the SDK would send the service's own key to that URL.
            raise OrchestrationError(
                ErrorCode.INVALID_CONFIGURATION, "A custom Anthropic base_url requires a credential_ref."
            )
        # With no credential_ref the SDK uses its default lookup (ANTHROPIC_API_KEY, etc.).
        api_key = await self.credentials.resolve(model_config.credential_ref)
        if api_key is None and not (os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN")):
            raise ProviderError(
                ErrorCode.AUTHENTICATION_FAILED, detail="ANTHROPIC_API_KEY is not set on the model-orchestration server"
            )
        client = AsyncAnthropic(
            api_key=api_key,
            base_url=str(connection.base_url) if connection.base_url else None,
            timeout=self.settings.request_timeout_seconds,
            max_retries=2,
        )
        self._install(AnthropicAdapter(client, model_config.model_id), model_config)

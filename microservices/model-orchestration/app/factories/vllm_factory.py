from pydantic import BaseModel, ConfigDict, HttpUrl

from app.factories.base import AdapterBackedFactory
from app.providers._http import build_http_client
from app.providers.vllm import VLLMAdapter
from app.schemas.model import ModelConfigurationInput


class VLLMConnection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    base_url: HttpUrl  # the OpenAI-compatible root, e.g. http://localhost:8000/v1


class VLLMFactory(AdapterBackedFactory):
    provider = "vllm"
    connection_schema = VLLMConnection

    async def config(self, model_config: ModelConfigurationInput) -> None:
        connection = self.validate_configuration(model_config)
        api_key = await self.credentials.resolve(model_config.credential_ref)  # vLLM --api-key, optional
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else None
        client = build_http_client(str(connection.base_url), self.settings, headers)
        self._install(VLLMAdapter(client, model_config.model_id), model_config)

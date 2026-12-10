from pydantic import BaseModel, ConfigDict, HttpUrl

from app.factories.base import AdapterBackedFactory
from app.providers._http import build_http_client
from app.providers.ollama import OllamaAdapter
from app.schemas.model import ModelConfigurationInput


class OllamaConnection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    base_url: HttpUrl = HttpUrl("http://localhost:11434")


class OllamaFactory(AdapterBackedFactory):
    provider = "ollama"
    connection_schema = OllamaConnection

    async def config(self, model_config: ModelConfigurationInput) -> None:
        connection = self.validate_configuration(model_config)
        # Ollama has no auth of its own; a credential is only needed behind an auth proxy.
        token = await self.credentials.resolve(model_config.credential_ref)
        headers = {"Authorization": f"Bearer {token}"} if token else None
        client = build_http_client(str(connection.base_url), self.settings, headers)
        self._install(OllamaAdapter(client, model_config.model_id), model_config)

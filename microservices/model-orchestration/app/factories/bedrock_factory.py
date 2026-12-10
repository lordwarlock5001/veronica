import json

import boto3
from botocore.config import Config as BotoConfig
from pydantic import BaseModel, ConfigDict, Field

from app.core.exceptions import ErrorCode, OrchestrationError, ProviderError
from app.factories.base import AdapterBackedFactory
from app.providers.bedrock import BedrockAdapter
from app.schemas.model import ModelConfigurationInput


class BedrockConnection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    region: str = Field(pattern=r"^[a-z]{2}(-gov)?-[a-z]+-\d$")
    profile: str | None = Field(default=None, description="Named AWS profile; omit to use the default chain.")


class BedrockFactory(AdapterBackedFactory):
    """Authenticates through the standard AWS credential chain (IAM role on EC2/ECS/EKS,
    environment, or a named profile). A credential_ref is only for environments without a
    role: it must resolve to JSON with aws_access_key_id / aws_secret_access_key."""

    provider = "bedrock"
    connection_schema = BedrockConnection

    async def config(self, model_config: ModelConfigurationInput) -> None:
        connection = self.validate_configuration(model_config)
        session_kwargs: dict = {"profile_name": connection.profile} if connection.profile else {}
        if model_config.credential_ref is not None:
            session_kwargs.update(self._static_keys(await self.credentials.resolve(model_config.credential_ref)))
        try:
            session = boto3.session.Session(**session_kwargs)
        except Exception as err:  # e.g. ProfileNotFound
            raise OrchestrationError(
                ErrorCode.INVALID_CONFIGURATION, "Invalid AWS profile for Bedrock.", detail=type(err).__name__
            ) from None
        client = session.client(
            "bedrock-runtime",
            region_name=connection.region,
            config=BotoConfig(
                connect_timeout=self.settings.connect_timeout_seconds,
                read_timeout=self.settings.request_timeout_seconds,
                retries={"max_attempts": 3, "mode": "standard"},
            ),
        )
        self._install(BedrockAdapter(client, model_config.model_id), model_config)

    @staticmethod
    def _static_keys(secret: str | None) -> dict:
        try:
            data = json.loads(secret or "")
            keys = {
                "aws_access_key_id": data["aws_access_key_id"],
                "aws_secret_access_key": data["aws_secret_access_key"],
            }
        except (ValueError, KeyError, TypeError):
            raise ProviderError(
                ErrorCode.AUTHENTICATION_FAILED, detail="Bedrock credential secret is not valid AWS key JSON"
            ) from None
        if data.get("aws_session_token"):
            keys["aws_session_token"] = data["aws_session_token"]
        return keys

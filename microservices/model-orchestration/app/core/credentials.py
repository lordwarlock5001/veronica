"""Resolves credential references stored in MongoDB into secrets, at runtime only.

MongoDB never holds a secret: a model configuration stores a reference such as
{"type": "env", "name": "ANTHROPIC_API_KEY"} or
{"type": "aws_secrets_manager", "secret_id": "veronica/anthropic", "key": "api_key"}.
"""

import asyncio
import json
import os
import time

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import CredentialSettings
from app.core.exceptions import ErrorCode, OrchestrationError, ProviderError
from app.schemas.model import AwsSecretsManagerCredentialRef, CredentialRef, EnvCredentialRef


class CredentialResolver:
    def __init__(self, settings: CredentialSettings) -> None:
        self.settings = settings
        self._cache: dict[tuple, tuple[float, str]] = {}

    async def resolve(self, ref: CredentialRef | None) -> str | None:
        if ref is None:
            return None
        if isinstance(ref, EnvCredentialRef):
            return self._from_env(ref)
        if isinstance(ref, AwsSecretsManagerCredentialRef):
            return await self._from_secrets_manager(ref)
        raise OrchestrationError(ErrorCode.INVALID_CONFIGURATION, "Unsupported credential reference.")

    def _from_env(self, ref: EnvCredentialRef) -> str:
        if ref.name not in self.settings.allowed_env_vars:
            raise OrchestrationError(
                ErrorCode.INVALID_CONFIGURATION,
                f"Environment variable {ref.name} is not allowed as a credential source.",
            )
        value = os.getenv(ref.name)
        if not value:
            raise ProviderError(ErrorCode.AUTHENTICATION_FAILED, detail=f"env var {ref.name} is not set")
        return value

    async def _from_secrets_manager(self, ref: AwsSecretsManagerCredentialRef) -> str:
        cache_key = (ref.secret_id, ref.key, ref.region)
        cached = self._cache.get(cache_key)
        if cached and cached[0] > time.monotonic():
            return cached[1]
        value = await asyncio.to_thread(self._fetch_secret, ref)
        self._cache[cache_key] = (time.monotonic() + self.settings.secret_cache_ttl_seconds, value)
        return value

    @staticmethod
    def _fetch_secret(ref: AwsSecretsManagerCredentialRef) -> str:
        try:
            client = boto3.client("secretsmanager", region_name=ref.region)
            secret = client.get_secret_value(SecretId=ref.secret_id)["SecretString"]
        except ClientError as err:
            code = err.response.get("Error", {}).get("Code", "ClientError")
            raise ProviderError(ErrorCode.AUTHENTICATION_FAILED, detail=f"secrets manager: {code}") from None
        except BotoCoreError as err:
            raise ProviderError(
                ErrorCode.AUTHENTICATION_FAILED, detail=f"secrets manager: {type(err).__name__}"
            ) from None
        if ref.key is None:
            return secret
        try:
            return str(json.loads(secret)[ref.key])
        except (ValueError, KeyError, TypeError):
            raise ProviderError(
                ErrorCode.AUTHENTICATION_FAILED, detail=f"secret has no JSON field '{ref.key}'"
            ) from None

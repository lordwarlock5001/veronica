import asyncio
import os

import boto3
from fastapi import APIRouter, Depends

from app.core.config import get_settings
from app.core.security import CurrentUser, require_admin
from app.factories import default_registry

router = APIRouter(prefix="/api/v1/providers", tags=["providers"])


def _aws_credentials_available() -> bool:
    try:
        return boto3.session.Session().get_credentials() is not None
    except Exception:
        return False


@router.get("")
async def list_providers(_: CurrentUser = Depends(require_admin)):
    """What an admin form needs to configure a model: each provider's connection settings and
    which credential environment variables exist. Only presence is reported, never a value."""
    allowed = get_settings().credentials.allowed_env_vars
    return {
        "providers": [
            {
                "provider": name,
                "connection_schema": default_registry.get(name).connection_schema.model_json_schema(),
            }
            for name in default_registry.providers()
        ],
        "credentials": {
            "env_vars": [{"name": name, "configured": bool(os.environ.get(name))} for name in allowed],
            # Bedrock signs requests with the AWS credential chain (env vars, profile or IAM role).
            "aws_credential_chain": await asyncio.to_thread(_aws_credentials_available),
        },
    }

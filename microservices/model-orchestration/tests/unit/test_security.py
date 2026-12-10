import pytest
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import ValidationError

from app.core.config import CredentialSettings
from app.core.credentials import CredentialResolver
from app.core.exceptions import ErrorCode, OrchestrationError
from app.core.metrics import RequestMetrics
from app.core.security import create_access_token, get_current_user
from app.schemas.chat import ChatCompletionRequest, Usage
from app.schemas.model import EnvCredentialRef, ModelConfigurationCreate, Pricing


def base(**overrides) -> dict:
    return {"name": "m", "provider": "ollama", "model_id": "x", **overrides}


def test_connection_must_not_contain_secrets():
    with pytest.raises(ValidationError, match="api_key"):
        ModelConfigurationCreate(**base(connection={"base_url": "http://x", "api_key": "sk-123"}))
    with pytest.raises(ValidationError, match="headers.Authorization"):
        ModelConfigurationCreate(**base(connection={"headers": {"Authorization": "Bearer x"}}))


def test_private_models_need_an_owner():
    with pytest.raises(ValidationError):
        ModelConfigurationCreate(**base(visibility="private"))
    ModelConfigurationCreate(**base(visibility="private", owner_id="user_001"))


def test_chat_request_rejects_unknown_parameters():
    with pytest.raises(ValidationError):
        ChatCompletionRequest(messages=[{"role": "user", "content": "x"}], parameters={"model": "other"})


async def test_env_credentials_are_allow_listed(monkeypatch):
    monkeypatch.setenv("TEST_PROVIDER_KEY", "value")
    monkeypatch.setenv("JWT_SECRET", "do-not-leak")
    resolver = CredentialResolver(CredentialSettings(allowed_env_vars=["TEST_PROVIDER_KEY"]))
    assert await resolver.resolve(EnvCredentialRef(type="env", name="TEST_PROVIDER_KEY")) == "value"
    with pytest.raises(OrchestrationError) as exc:
        await resolver.resolve(EnvCredentialRef(type="env", name="JWT_SECRET"))
    assert exc.value.code == ErrorCode.INVALID_CONFIGURATION


async def test_jwt_roles_and_rejection():
    admin = await get_current_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials=create_access_token("a1", ["admin"])))
    user = await get_current_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials=create_access_token("u1")))
    assert (admin.id, admin.is_admin, user.is_admin) == ("a1", True, False)

    for bad in ("not-a-jwt", create_access_token("u1", expires_in=-10)):
        with pytest.raises(OrchestrationError) as exc:
            await get_current_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials=bad))
        assert exc.value.code == ErrorCode.AUTHENTICATION_FAILED
    with pytest.raises(OrchestrationError):
        await get_current_user(None)


def test_metrics_estimate_cost_and_timings():
    m = RequestMetrics(
        request_id="r", user_id="u", model_config_id="c", provider="p", model_id="m", stream=True,
        pricing=Pricing(input_per_million_tokens=4, output_per_million_tokens=20),
    )
    m.first_token()
    m.finish("success", usage=Usage(input_tokens=1000, output_tokens=500))
    fields = m.as_fields()
    assert fields["estimated_cost"] == pytest.approx(0.014)
    assert fields["ttft_ms"] is not None and fields["latency_ms"] >= fields["ttft_ms"]

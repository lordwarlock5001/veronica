from datetime import UTC, datetime, timedelta

import pytest

from app.core.config import CredentialSettings, InferenceSettings
from app.core.credentials import CredentialResolver
from app.core.exceptions import ErrorCode, OrchestrationError, ProviderError
from app.factories import BaseModelFactory, ModelFactory, default_registry
from app.factories.anthropic_factory import AnthropicFactory
from app.factories.bedrock_factory import BedrockFactory
from app.factories.ollama_factory import OllamaFactory
from app.factories.vllm_factory import VLLMFactory
from app.providers.anthropic import AnthropicAdapter
from app.providers.bedrock import BedrockAdapter
from app.providers.ollama import OllamaAdapter
from app.providers.vllm import VLLMAdapter
from app.schemas.model import ModelConfiguration
from tests.fixtures.fake_provider import FakeFactory

SETTINGS = InferenceSettings()
CREDS = CredentialResolver(CredentialSettings(allowed_env_vars=["TEST_PROVIDER_KEY"]))


def make_config(provider: str, connection: dict, model_id="m", **extra) -> ModelConfiguration:
    now = datetime.now(UTC)
    return ModelConfiguration(
        id=f"{provider}-cfg", name=provider, provider=provider, model_id=model_id,
        connection=connection, created_at=now, updated_at=now, **extra,
    )


def test_registry_selects_each_provider():
    assert default_registry.get("ollama") is OllamaFactory
    assert default_registry.get("vllm") is VLLMFactory
    assert default_registry.get("bedrock") is BedrockFactory
    assert default_registry.get("anthropic") is AnthropicFactory
    assert all(issubclass(default_registry.get(p), BaseModelFactory) for p in default_registry.providers())


def test_unknown_provider_is_invalid_configuration():
    with pytest.raises(OrchestrationError) as exc:
        default_registry.get("openai-ish")
    assert exc.value.code == ErrorCode.INVALID_CONFIGURATION


@pytest.mark.parametrize(
    ("factory_cls", "connection", "adapter_cls", "extra"),
    [
        (OllamaFactory, {"base_url": "http://localhost:11434"}, OllamaAdapter, {}),
        (VLLMFactory, {"base_url": "http://localhost:8000/v1"}, VLLMAdapter, {}),
        (BedrockFactory, {"region": "us-east-1"}, BedrockAdapter, {}),
        (AnthropicFactory, {}, AnthropicAdapter, {"credential_ref": {"type": "env", "name": "TEST_PROVIDER_KEY"}}),
    ],
)
async def test_config_builds_the_provider_adapter(monkeypatch, factory_cls, connection, adapter_cls, extra):
    monkeypatch.setenv("TEST_PROVIDER_KEY", "secret-value")
    factory = factory_cls(CREDS, SETTINGS)
    await factory.config(make_config(factory_cls.provider, connection, **extra))
    assert isinstance(factory.adapter, adapter_cls)
    await factory.aclose()


@pytest.mark.parametrize(
    ("factory_cls", "connection"),
    [
        (OllamaFactory, {"base_url": "not a url"}),
        (VLLMFactory, {}),  # base_url required
        (BedrockFactory, {"region": "mars"}),
        (AnthropicFactory, {"unexpected": 1}),
    ],
)
def test_invalid_connection_is_rejected(factory_cls, connection):
    with pytest.raises(OrchestrationError) as exc:
        factory_cls.validate_configuration(make_config(factory_cls.provider, connection))
    assert exc.value.code == ErrorCode.INVALID_CONFIGURATION


async def test_anthropic_custom_base_url_requires_credential_ref():
    factory = AnthropicFactory(CREDS, SETTINGS)
    with pytest.raises(OrchestrationError) as exc:
        await factory.config(make_config("anthropic", {"base_url": "https://proxy.internal"}))
    assert exc.value.code == ErrorCode.INVALID_CONFIGURATION


async def test_chat_merges_default_and_request_parameters():
    factory = FakeFactory(CREDS, SETTINGS)
    await factory.config(make_config("fake", {"reply": "ok"}, parameters={"temperature": 0.7, "max_tokens": 100}))
    result = await factory.chat([], stream=False, temperature=0.1, top_p=None)
    assert result.content == "ok"
    from tests.fixtures.fake_provider import FakeAdapter
    assert FakeAdapter.last_params == {"temperature": 0.1, "max_tokens": 100}


async def test_model_factory_caches_until_configuration_changes():
    cache = ModelFactory(default_registry, CREDS, SETTINGS)
    config = make_config("fake", {"reply": "one"})
    first = await cache.get(config)
    assert await cache.get(config) is first

    changed = config.model_copy(update={"updated_at": config.updated_at + timedelta(seconds=1)})
    second = await cache.get(changed)
    assert second is not first
    await cache.close()


async def test_bedrock_api_key_is_sent_as_a_bearer_token(monkeypatch):
    monkeypatch.setenv("TEST_PROVIDER_KEY", "bedrock-api-key")
    factory = BedrockFactory(CREDS, SETTINGS)
    ref = {"type": "env", "name": "TEST_PROVIDER_KEY"}
    await factory.config(make_config("bedrock", {"region": "us-east-1"}, credential_ref=ref))

    class Sent(Exception):
        pass

    headers = {}

    def capture(request, **_):  # runs after the factory's handler, and stops before the network
        headers.update(request.headers)
        raise Sent

    client = factory.adapter.client
    client.meta.events.register_last("before-send.bedrock-runtime", capture)
    with pytest.raises(Sent):
        client.converse(modelId="m", messages=[{"role": "user", "content": [{"text": "hi"}]}])
    value = headers["Authorization"]
    assert (value.decode() if isinstance(value, bytes) else value) == "Bearer bedrock-api-key"


async def test_anthropic_without_any_api_key_is_an_authentication_error(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    with pytest.raises(ProviderError) as exc:
        await AnthropicFactory(CREDS, SETTINGS).config(make_config("anthropic", {}))
    assert exc.value.code == ErrorCode.AUTHENTICATION_FAILED

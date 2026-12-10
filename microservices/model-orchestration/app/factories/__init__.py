from app.factories.anthropic_factory import AnthropicFactory
from app.factories.base import AdapterBackedFactory, BaseModelFactory
from app.factories.bedrock_factory import BedrockFactory
from app.factories.ollama_factory import OllamaFactory
from app.factories.registry import FactoryRegistry, ModelFactory
from app.factories.vllm_factory import VLLMFactory

default_registry = FactoryRegistry()
for _factory in (OllamaFactory, VLLMFactory, BedrockFactory, AnthropicFactory):
    default_registry.register(_factory)

__all__ = [
    "AdapterBackedFactory",
    "BaseModelFactory",
    "FactoryRegistry",
    "ModelFactory",
    "default_registry",
]

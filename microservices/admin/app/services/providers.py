"""What the admin form needs to know about each provider.

Provider API keys are NOT managed here. They are environment variables of the
model-orchestration service. A model only references one by name, and this module only ever
sees whether a variable is set (true/false), never its value."""

from typing import Any

from app.clients.upstream import Upstreams, call
from app.core.security import CurrentUser

# Display text and credential rules per provider. A provider registered in model-orchestration
# but missing here still works: it gets its own name and an optional env-var credential.
PROVIDER_INFO: dict[str, dict[str, str]] = {
    "ollama": {
        "label": "Ollama",
        "description": "Models served by an Ollama server. Good for local development.",
        "credential_mode": "optional_env",
        "credential_help": "Ollama has no keys of its own. Only pick a variable if the server sits behind an authenticating proxy.",
    },
    "vllm": {
        "label": "vLLM",
        "description": "An OpenAI-compatible vLLM server, usually on a GPU instance.",
        "credential_mode": "optional_env",
        "credential_help": "Only needed when vLLM was started with --api-key.",
    },
    "bedrock": {
        "label": "AWS Bedrock",
        "description": "Models on Amazon Bedrock, called through the Converse API.",
        "credential_mode": "aws_chain",
        "credential_help": "Bedrock signs requests with the AWS credentials of the model-orchestration server (an IAM role, or AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY in its environment). Nothing is set per model.",
    },
    "anthropic": {
        "label": "Anthropic Claude",
        "description": "Claude models through the Anthropic API.",
        "credential_mode": "optional_env",
        "credential_help": "Pick which environment variable holds the API key. With no choice the server's default ANTHROPIC_API_KEY is used.",
    },
}
DEFAULT_INFO = {
    "description": "",
    "credential_mode": "optional_env",
    "credential_help": "Pick the environment variable that holds the API key, if one is needed.",
}


def _field_type(schema: dict[str, Any]) -> str:
    if "type" in schema:
        return schema["type"]
    for option in schema.get("anyOf", []):
        if option.get("type") not in (None, "null"):
            return option["type"]
    return "string"


def _connection_fields(schema: dict[str, Any]) -> list[dict[str, Any]]:
    required = set(schema.get("required", []))
    fields = []
    for name, prop in schema.get("properties", {}).items():
        fields.append(
            {
                "name": name,
                "label": prop.get("title", name),
                "type": _field_type(prop),
                "required": name in required,
                "default": prop.get("default"),
                "description": prop.get("description"),
                "pattern": prop.get("pattern"),
            }
        )
    return fields


async def fetch_catalog(upstreams: Upstreams, admin: CurrentUser) -> dict[str, Any]:
    raw = await call(upstreams.models, "GET", "/api/v1/providers", token=admin.token)
    env_vars = raw["credentials"]["env_vars"]
    providers = []
    for item in raw["providers"]:
        info = {**DEFAULT_INFO, "label": item["provider"], **PROVIDER_INFO.get(item["provider"], {})}
        mode = info["credential_mode"]
        providers.append(
            {
                "id": item["provider"],
                "label": info["label"],
                "description": info["description"],
                "connection_fields": _connection_fields(item["connection_schema"]),
                "credential": {
                    "mode": mode,
                    "help": info["credential_help"],
                    "env_vars": env_vars if mode == "optional_env" else [],
                    "aws_credentials_available": raw["credentials"]["aws_credential_chain"] if mode == "aws_chain" else None,
                },
            }
        )
    return {"providers": providers}

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.chat import GenerationParameters

ConfigId = Annotated[str, Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")]
Environment = Literal["local", "dev", "staging", "prod"]
Visibility = Literal["shared", "private"]
Permission = Literal["chat", "stream"]
HealthState = Literal["unknown", "healthy", "unhealthy"]

# Connection settings are stored in plain text, so anything that looks like a secret is refused:
# secrets belong behind a credential_ref.
_SECRET_HINTS = ("key", "secret", "password", "passwd", "token", "credential", "auth")


class EnvCredentialRef(BaseModel):
    """Secret read from an environment variable of the service (must be allow-listed in config)."""

    model_config = ConfigDict(extra="forbid")
    type: Literal["env"]
    name: str = Field(pattern=r"^[A-Z_][A-Z0-9_]*$")


class AwsSecretsManagerCredentialRef(BaseModel):
    """Secret read from AWS Secrets Manager. `key` picks one field of a JSON secret."""

    model_config = ConfigDict(extra="forbid")
    type: Literal["aws_secrets_manager"]
    secret_id: str = Field(min_length=1, max_length=512)
    key: str | None = None
    region: str | None = None


CredentialRef = Annotated[
    EnvCredentialRef | AwsSecretsManagerCredentialRef, Field(discriminator="type")
]


class Capabilities(BaseModel):
    streaming: bool = True
    tools: bool = False
    vision: bool = False


class Pricing(BaseModel):
    input_per_million_tokens: float = Field(ge=0)
    output_per_million_tokens: float = Field(ge=0)
    currency: str = "USD"


def _find_secret_keys(value: Any, path: str = "") -> list[str]:
    found = []
    if isinstance(value, dict):
        for key, item in value.items():
            full = f"{path}.{key}" if path else str(key)
            if any(hint in str(key).lower() for hint in _SECRET_HINTS):
                found.append(full)
            found.extend(_find_secret_keys(item, full))
    return found


class ModelConfigurationInput(BaseModel):
    model_config = ConfigDict(extra="forbid", protected_namespaces=())

    name: str = Field(min_length=1, max_length=100)
    provider: str = Field(min_length=1, max_length=32, pattern=r"^[a-z0-9_-]+$")
    model_id: str = Field(min_length=1, max_length=256, description="Identifier the provider knows the model by.")
    environment: Environment = "local"
    connection: dict[str, Any] = Field(default_factory=dict, description="Provider endpoint settings (no secrets).")
    credential_ref: CredentialRef | None = None
    parameters: GenerationParameters = Field(default_factory=GenerationParameters)
    capabilities: Capabilities = Field(default_factory=Capabilities)
    pricing: Pricing | None = None
    visibility: Visibility = "shared"
    owner_id: str | None = Field(default=None, description="Required for private models.")
    is_active: bool = True

    @field_validator("connection")
    @classmethod
    def _no_secrets_in_connection(cls, value: dict[str, Any]) -> dict[str, Any]:
        if secret_keys := _find_secret_keys(value):
            raise ValueError(
                f"connection must not contain secrets ({', '.join(secret_keys)}); use credential_ref"
            )
        return value

    @model_validator(mode="after")
    def _private_needs_owner(self):
        if self.visibility == "private" and not self.owner_id:
            raise ValueError("private models need an owner_id")
        if self.visibility == "shared" and self.owner_id:
            raise ValueError("owner_id is only used for private models")
        return self


class ModelConfigurationCreate(ModelConfigurationInput):
    id: ConfigId | None = Field(default=None, description="Optional id; generated when omitted.")


class ModelConfigurationUpdate(ModelConfigurationInput):
    """PUT replaces the whole configuration."""


class HealthStatus(BaseModel):
    status: HealthState = "unknown"
    checked_at: datetime | None = None
    latency_ms: float | None = None
    error_code: str | None = None


class ModelConfiguration(ModelConfigurationInput):
    model_config = ConfigDict(extra="ignore", protected_namespaces=())

    id: str
    created_at: datetime
    updated_at: datetime
    created_by: str | None = None
    health: HealthStatus = Field(default_factory=HealthStatus)
    last_successful_health_check_at: datetime | None = None


class AccessibleModel(BaseModel):
    """What a regular user sees: no endpoints, credential references or pricing."""

    model_config = ConfigDict(protected_namespaces=())

    id: str
    name: str
    provider: str
    model_id: str
    environment: Environment
    capabilities: Capabilities
    permissions: list[Permission]
    is_default: bool


class ErrorInfo(BaseModel):
    code: str
    message: str


class HealthCheckResult(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    model_config_id: str
    status: HealthState
    checked_at: datetime
    latency_ms: float | None = None
    error: ErrorInfo | None = None

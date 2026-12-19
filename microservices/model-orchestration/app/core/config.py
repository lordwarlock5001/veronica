import json
import os
from pathlib import Path

from pydantic import BaseModel, Field

from app.core.singleton import SingletonMeta

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config.json"
CONFIG_PATH_ENV = "MODEL_ORCHESTRATION_CONFIG_PATH"


class AppSettings(BaseModel):
    name: str = "veronica-model-orchestration"
    host: str = "127.0.0.1"
    port: int = 8002
    log_level: str = "INFO"
    cors_origins: list[str] = []


class MongoSettings(BaseModel):
    uri: str
    username: str | None = None
    password: str | None = None
    auth_source: str = "admin"
    database: str


class AuthSettings(BaseModel):
    """Bearer JWTs are verified with a shared secret (HS256 by default)."""

    jwt_secret: str = Field(min_length=32)
    algorithms: list[str] = ["HS256"]
    issuer: str | None = None
    audience: str | None = None
    role_claim: str = "role"
    admin_role: str = "admin"


class CredentialSettings(BaseModel):
    # Model configurations may only reference these environment variables, so an admin
    # cannot point a model at the service's own secrets (e.g. the Mongo password).
    allowed_env_vars: list[str] = ["ANTHROPIC_API_KEY", "AWS_BEARER_TOKEN_BEDROCK", "VLLM_API_KEY", "OLLAMA_API_KEY"]
    secret_cache_ttl_seconds: int = 300


class InferenceSettings(BaseModel):
    request_timeout_seconds: float = 600
    # Reasoning models can think for a while before the first visible token.
    stream_first_token_timeout_seconds: float = 300
    stream_idle_timeout_seconds: float = 120
    keepalive_interval_seconds: float = 15
    connect_timeout_seconds: float = 10
    health_check_timeout_seconds: float = 20
    health_check_interval_seconds: float = 0  # 0 disables the background health checks


class Settings(BaseModel):
    app: AppSettings = AppSettings()
    mongodb: MongoSettings
    auth: AuthSettings
    credentials: CredentialSettings = CredentialSettings()
    inference: InferenceSettings = InferenceSettings()


class Config(metaclass=SingletonMeta):
    """Loads config.json once. Override the path with MODEL_ORCHESTRATION_CONFIG_PATH."""

    def __init__(self) -> None:
        path = Path(os.getenv(CONFIG_PATH_ENV, DEFAULT_CONFIG_PATH))
        if not path.exists():
            raise FileNotFoundError(
                f"Config file not found: {path}. Copy config.example.json to config.json."
            )
        with path.open() as f:
            self.settings = Settings.model_validate(json.load(f))


def get_settings() -> Settings:
    return Config().settings

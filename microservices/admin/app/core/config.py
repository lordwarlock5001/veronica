import json
import os
from pathlib import Path

from pydantic import BaseModel, Field

from app.core.singleton import SingletonMeta

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config.json"
CONFIG_PATH_ENV = "ADMIN_CONFIG_PATH"


class AppSettings(BaseModel):
    name: str = "veronica-admin"
    host: str = "127.0.0.1"
    port: int = 8003
    log_level: str = "INFO"


class AuthSettings(BaseModel):
    """Verifies the admin's access token, issued by the API gateway. Must match its settings."""

    jwt_secret: str = Field(min_length=32)
    algorithms: list[str] = ["HS256"]
    issuer: str | None = None
    audience: str | None = None
    role_claim: str = "role"
    admin_role: str = "admin"


class ServiceSettings(BaseModel):
    users_url: str = "http://127.0.0.1:8001"
    model_orchestration_url: str = "http://127.0.0.1:8002"
    conversations_url: str = "http://127.0.0.1:8004"
    timeout_seconds: float = 20
    connect_timeout_seconds: float = 5


class Settings(BaseModel):
    app: AppSettings = AppSettings()
    auth: AuthSettings
    services: ServiceSettings = ServiceSettings()


class Config(metaclass=SingletonMeta):
    """Loads config.json once. Override the path with ADMIN_CONFIG_PATH.

    There are deliberately no secrets here beyond the JWT secret: provider API keys are
    environment variables of the model-orchestration service, which this service never reads."""

    def __init__(self) -> None:
        path = Path(os.getenv(CONFIG_PATH_ENV, DEFAULT_CONFIG_PATH))
        if not path.exists():
            raise FileNotFoundError(f"Config file not found: {path}. Copy config.example.json to config.json.")
        with path.open() as f:
            self.settings = Settings.model_validate(json.load(f))


def get_settings() -> Settings:
    return Config().settings

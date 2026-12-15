import json
import os
from pathlib import Path

from pydantic import BaseModel, Field

from app.core.singleton import SingletonMeta

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config.json"
CONFIG_PATH_ENV = "API_GATEWAY_CONFIG_PATH"


class AppSettings(BaseModel):
    name: str = "veronica-api-gateway"
    host: str = "127.0.0.1"
    port: int = 8000
    log_level: str = "INFO"
    cors_origins: list[str] = []
    max_body_bytes: int = 2 * 1024 * 1024


class AuthSettings(BaseModel):
    """The gateway signs tokens; model-orchestration verifies them with the same secret,
    so `jwt_secret`, `issuer`, `audience`, `role_claim` and `admin_role` must match its config."""

    jwt_secret: str = Field(min_length=32)
    algorithms: list[str] = ["HS256"]
    issuer: str | None = None
    audience: str | None = None
    role_claim: str = "role"
    admin_role: str = "admin"
    access_token_ttl_minutes: int = 30
    refresh_token_ttl_days: int = 7


class ServiceSettings(BaseModel):
    users_url: str = "http://127.0.0.1:8001"
    model_orchestration_url: str = "http://127.0.0.1:8002"
    admin_url: str = "http://127.0.0.1:8003"
    conversations_url: str = "http://127.0.0.1:8004"
    users_timeout_seconds: float = 10
    connect_timeout_seconds: float = 5


class AccessSettings(BaseModel):
    # Model configuration ids every new account is granted at registration (the first one
    # becomes the user's default). Empty: an admin grants access by hand.
    default_model_ids: list[str] = []


class RateLimitSettings(BaseModel):
    login_max_failures: int = 5
    login_window_seconds: int = 900


class Settings(BaseModel):
    app: AppSettings = AppSettings()
    auth: AuthSettings
    services: ServiceSettings = ServiceSettings()
    rate_limit: RateLimitSettings = RateLimitSettings()
    access: AccessSettings = AccessSettings()


class Config(metaclass=SingletonMeta):
    """Loads config.json once. Override the path with API_GATEWAY_CONFIG_PATH."""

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

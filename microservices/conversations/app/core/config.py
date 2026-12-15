import json
import os
from pathlib import Path

from pydantic import BaseModel, Field

from app.core.singleton import SingletonMeta

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config.json"
CONFIG_PATH_ENV = "CONVERSATIONS_CONFIG_PATH"


class AppSettings(BaseModel):
    name: str = "veronica-conversations"
    host: str = "127.0.0.1"
    port: int = 8004
    log_level: str = "INFO"


class MongoSettings(BaseModel):
    uri: str
    username: str | None = None
    password: str | None = None
    auth_source: str = "admin"
    database: str


class AuthSettings(BaseModel):
    """Verifies the user's access token from the API gateway. Must match its settings."""

    jwt_secret: str = Field(min_length=32)
    algorithms: list[str] = ["HS256"]
    issuer: str | None = None
    audience: str | None = None
    role_claim: str = "role"
    admin_role: str = "admin"


class LimitSettings(BaseModel):
    max_conversations_per_user: int = 500
    max_messages_per_conversation: int = 1000


class Settings(BaseModel):
    app: AppSettings = AppSettings()
    mongodb: MongoSettings
    auth: AuthSettings
    limits: LimitSettings = LimitSettings()


class Config(metaclass=SingletonMeta):
    """Loads config.json once. Override the path with CONVERSATIONS_CONFIG_PATH."""

    def __init__(self) -> None:
        path = Path(os.getenv(CONFIG_PATH_ENV, DEFAULT_CONFIG_PATH))
        if not path.exists():
            raise FileNotFoundError(f"Config file not found: {path}. Copy config.example.json to config.json.")
        with path.open() as f:
            self.settings = Settings.model_validate(json.load(f))


def get_settings() -> Settings:
    return Config().settings

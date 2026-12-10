import json
import os
from pathlib import Path

from pydantic import BaseModel

from app.core.singleton import SingletonMeta

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config.json"


class AppSettings(BaseModel):
    name: str = "veronica-users"
    host: str = "127.0.0.1"
    port: int = 8001


class MongoSettings(BaseModel):
    uri: str
    username: str | None = None
    password: str | None = None
    auth_source: str = "admin"
    database: str


class PasswordResetSettings(BaseModel):
    token_ttl_minutes: int = 30
    # Dev only: there is no email sender yet, so the token can be returned in the API response.
    return_token_in_response: bool = False


class Settings(BaseModel):
    app: AppSettings = AppSettings()
    mongodb: MongoSettings
    password_reset: PasswordResetSettings = PasswordResetSettings()


class Config(metaclass=SingletonMeta):
    """Loads config.json once. Override the path with USERS_CONFIG_PATH."""

    def __init__(self) -> None:
        path = Path(os.getenv("USERS_CONFIG_PATH", DEFAULT_CONFIG_PATH))
        if not path.exists():
            raise FileNotFoundError(
                f"Config file not found: {path}. Copy config.example.json to config.json."
            )
        with path.open() as f:
            self.settings = Settings.model_validate(json.load(f))


def get_settings() -> Settings:
    return Config().settings

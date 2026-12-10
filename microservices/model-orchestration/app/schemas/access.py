from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.model import Permission


class AccessGrantCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str = Field(min_length=1, max_length=128)
    permissions: list[Permission] = Field(default_factory=lambda: ["chat", "stream"], min_length=1)
    is_default: bool = False


class AccessGrant(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    user_id: str
    model_config_id: str
    permissions: list[Permission]
    is_default: bool
    created_at: datetime
    granted_by: str | None = None

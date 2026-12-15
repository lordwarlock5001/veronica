from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

Username = Annotated[str, Field(min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_.-]+$")]
Password = Annotated[str, Field(min_length=8, max_length=72)]
FullName = Annotated[str, Field(max_length=100)]
Role = Literal["user", "admin"]


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    username: Username
    full_name: FullName | None = None
    password: Password
    role: Role = "user"


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr | None = None
    username: Username | None = None
    full_name: FullName | None = None
    is_active: bool | None = None
    role: Role | None = None


class GrantRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    permissions: list[Literal["chat", "stream"]] = Field(default=["chat", "stream"], min_length=1)
    is_default: bool = False


class EnvCredentialRef(BaseModel):
    """The only credential type the admin panel offers: the NAME of an environment variable of
    the model-orchestration server. The key itself is never entered, shown or stored here."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["env"]
    name: str = Field(pattern=r"^[A-Z_][A-Z0-9_]*$", max_length=100)


class ModelUpdate(BaseModel):
    """PUT replaces the whole configuration, so the form sends every field."""

    model_config = ConfigDict(extra="forbid", protected_namespaces=())

    name: str = Field(min_length=1, max_length=100)
    provider: str = Field(min_length=1, max_length=32, pattern=r"^[a-z0-9_-]+$")
    model_id: str = Field(min_length=1, max_length=256)
    environment: Literal["local", "dev", "staging", "prod"] = "local"
    connection: dict[str, Any] = Field(default_factory=dict)
    credential_ref: EnvCredentialRef | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    capabilities: dict[str, bool] = Field(default_factory=dict)
    pricing: dict[str, Any] | None = None
    visibility: Literal["shared", "private"] = "shared"
    owner_id: str | None = None
    is_active: bool = True


class ModelCreate(ModelUpdate):
    id: str | None = Field(default=None, min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")

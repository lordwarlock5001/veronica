from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

Username = Annotated[str, Field(min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_.-]+$")]
Password = Annotated[str, Field(min_length=8, max_length=72)]
FullName = Annotated[str, Field(max_length=100)]


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")  # role / is_active can never be self-assigned

    email: EmailStr
    username: Username
    full_name: FullName | None = None
    password: Password


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=10, max_length=4096)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: "UserOut"


class AccessTokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: Password


class UserOut(BaseModel):
    id: str
    email: str
    username: str
    full_name: str | None = None
    is_active: bool
    role: Literal["user", "admin"] = "user"
    created_at: str
    updated_at: str


class UserUpdate(BaseModel):
    """Fields any user may change on their own account."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr | None = None
    username: Username | None = None
    full_name: FullName | None = None


class AdminUserUpdate(UserUpdate):
    """Admins may additionally change `is_active` and `role`."""

    is_active: bool | None = None
    role: Literal["user", "admin"] | None = None


TokenResponse.model_rebuild()

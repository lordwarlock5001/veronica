from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

Username = Annotated[str, Field(min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_.-]+$")]
# bcrypt only uses the first 72 bytes of a password.
Password = Annotated[str, Field(min_length=8, max_length=72)]
FullName = Annotated[str, Field(max_length=100)]
Role = Literal["user", "admin"]


class UserBase(BaseModel):
    email: EmailStr
    username: Username
    full_name: FullName | None = None


class UserCreate(UserBase):
    password: Password


class UserUpdate(BaseModel):
    """All fields optional; only the ones sent are changed."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr | None = None
    username: Username | None = None
    full_name: FullName | None = None
    is_active: bool | None = None
    role: Role | None = None


class UserOut(UserBase):
    id: str
    is_active: bool
    role: Role = "user"
    created_at: datetime
    updated_at: datetime


class AuthenticateRequest(BaseModel):
    email: EmailStr
    # No length rules on login: any wrong password is simply a failed login.
    password: str = Field(min_length=1, max_length=128)


class UserList(BaseModel):
    items: list[UserOut]
    total: int


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ForgotPasswordResponse(BaseModel):
    message: str
    reset_token: str | None = None  # only filled when return_token_in_response is on


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10)
    new_password: Password


class MessageResponse(BaseModel):
    message: str

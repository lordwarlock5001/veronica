"""Field names (createdAt, modelId, ...) match what the web UI already uses for a chat, so the
UI can save and load its objects as they are."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

ConversationId = Annotated[str, Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")]


class Message(BaseModel):
    # Unknown fields are dropped, so a client cannot store arbitrary data.
    model_config = ConfigDict(extra="ignore")

    id: str = Field(min_length=1, max_length=64)
    role: Literal["user", "assistant"]
    content: str = Field(default="", max_length=1_000_000)
    status: Literal["pending", "streaming", "done", "error", "stopped"] | None = None
    error: str | None = Field(default=None, max_length=2000)
    modelId: str | None = Field(default=None, max_length=64)
    modelName: str | None = Field(default=None, max_length=200)
    modelRef: str | None = Field(default=None, max_length=256)
    source: str | None = Field(default=None, max_length=32)
    createdAt: int | None = None


class ConversationIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str = Field(min_length=1, max_length=200)
    createdAt: int = Field(ge=0)
    updatedAt: int = Field(ge=0)
    messages: list[Message] = Field(max_length=5000)  # tighter limit comes from config


class ConversationOut(ConversationIn):
    id: str


class ConversationList(BaseModel):
    items: list[ConversationOut]
    total: int

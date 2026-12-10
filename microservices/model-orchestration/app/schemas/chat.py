from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Role = Literal["system", "user", "assistant"]
FinishReason = Literal["stop", "length", "content_filter", "cancelled", "other"]


class ChatMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Role
    content: str = Field(max_length=1_000_000)


class GenerationParameters(BaseModel):
    """Default inference parameters stored on a model configuration (admin-controlled).

    Unknown keys are kept and passed to the provider as provider-specific options
    (e.g. Ollama `top_k`, Anthropic `effort`)."""

    model_config = ConfigDict(extra="allow")

    temperature: float | None = Field(default=None, ge=0, le=2)
    top_p: float | None = Field(default=None, gt=0, le=1)
    max_tokens: int | None = Field(default=None, gt=0)
    context_window: int | None = Field(default=None, gt=0)
    stop: list[str] | None = None


class ChatParameters(BaseModel):
    """Per-request overrides a chat caller may send. Closed set on purpose: callers must not
    be able to inject provider fields such as `model` or `messages`."""

    model_config = ConfigDict(extra="forbid")

    temperature: float | None = Field(default=None, ge=0, le=2)
    top_p: float | None = Field(default=None, gt=0, le=1)
    max_tokens: int | None = Field(default=None, gt=0)
    stop: list[str] | None = Field(default=None, max_length=8)


class ChatCompletionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model: str | None = Field(
        default=None, description="Model configuration id. Omit to use the caller's default model."
    )
    messages: list[ChatMessage] = Field(min_length=1, max_length=500)
    stream: bool = False
    parameters: ChatParameters | None = None


class Usage(BaseModel):
    input_tokens: int | None = None
    output_tokens: int | None = None


class ChatResult(BaseModel):
    """What a provider factory returns for a non-streaming chat."""

    content: str
    finish_reason: FinishReason
    usage: Usage | None = None


class ChatCompletionResponse(BaseModel):
    id: str
    model: str
    content: str
    finish_reason: FinishReason
    usage: Usage | None = None

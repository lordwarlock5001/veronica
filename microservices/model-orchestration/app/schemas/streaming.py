"""The normalized streaming contract.

Provider adapters yield `ProviderChunk`s. The chat service turns them into these SSE events,
identical for every provider:

    event: message_start   data: {"request_id": "...", "model": "..."}
    event: content_delta   data: {"content": "..."}
    event: message_end     data: {"finish_reason": "stop", "usage": {...}}
    event: error           data: {"code": "PROVIDER_UNAVAILABLE", "message": "..."}
"""

from dataclasses import dataclass

from pydantic import BaseModel

from app.schemas.chat import FinishReason, Usage


@dataclass(slots=True)
class ProviderChunk:
    """One piece of provider output. A chunk with no fields set is a keep-alive: the provider
    is still working (e.g. thinking) but has no visible text yet."""

    content: str = ""
    finish_reason: FinishReason | None = None
    usage: Usage | None = None


class MessageStart(BaseModel):
    request_id: str
    model: str


class ContentDelta(BaseModel):
    content: str


class MessageEnd(BaseModel):
    finish_reason: FinishReason
    usage: Usage | None = None


class StreamError(BaseModel):
    code: str
    message: str


def format_sse(event: str, payload: BaseModel) -> str:
    return f"event: {event}\ndata: {payload.model_dump_json(exclude_none=True)}\n\n"


SSE_KEEPALIVE = ": keep-alive\n\n"

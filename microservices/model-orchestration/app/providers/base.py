from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

from app.core.exceptions import ErrorCode, ProviderError
from app.schemas.chat import ChatMessage, ChatResult, FinishReason, Usage
from app.schemas.streaming import ProviderChunk


class ProviderAdapter(ABC):
    """Speaks one provider's wire protocol and translates it into ProviderChunks.

    Provider SDK objects never leave the adapter."""

    @abstractmethod
    def stream(self, messages: list[ChatMessage], params: dict) -> AsyncIterator[ProviderChunk]:
        """Yield content chunks, then exactly one chunk with finish_reason (and usage if known)."""

    @abstractmethod
    async def health_check(self) -> None:
        """Return if the provider is reachable and knows the model; raise ProviderError otherwise."""

    async def complete(self, messages: list[ChatMessage], params: dict) -> ChatResult:
        """Non-streaming chat, built on stream() so both modes share one code path."""
        parts: list[str] = []
        finish: FinishReason | None = None
        usage: Usage | None = None
        async for chunk in self.stream(messages, params):
            parts.append(chunk.content)
            usage = chunk.usage or usage
            finish = chunk.finish_reason or finish
        if finish is None:
            raise ProviderError(ErrorCode.STREAM_INTERRUPTED, detail="provider ended without a finish signal")
        return ChatResult(content="".join(parts), finish_reason=finish, usage=usage)

    async def aclose(self) -> None:
        """Release network clients."""

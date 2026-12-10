"""Anthropic Messages API through the official async SDK."""

import logging
from collections.abc import AsyncIterator

import anthropic
from anthropic import AsyncAnthropic

from app.core.exceptions import ErrorCode, ProviderError
from app.providers.base import ProviderAdapter
from app.schemas.chat import ChatMessage, FinishReason, Usage
from app.schemas.streaming import ProviderChunk

logger = logging.getLogger(__name__)

DEFAULT_MAX_TOKENS = 64000
# Current Claude models reject sampling parameters with a 400, so they are dropped.
_SAMPLING_PARAMS = ("temperature", "top_p", "top_k")
_FINISH: dict[str, FinishReason] = {
    "end_turn": "stop",
    "stop_sequence": "stop",
    "max_tokens": "length",
    "model_context_window_exceeded": "length",
    "refusal": "content_filter",
}
# Models that support server-side refusal fallbacks; enabled by default for them.
# Set parameters.fallbacks to null in the model configuration to turn it off.
_FALLBACK_MODELS = {"claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5"}
_FALLBACK_BETA = "server-side-fallback-2026-07-01"


def translate_error(err: anthropic.AnthropicError) -> ProviderError:
    # Most specific first: APITimeoutError subclasses APIConnectionError.
    if isinstance(err, anthropic.APITimeoutError):
        code = ErrorCode.REQUEST_TIMEOUT
    elif isinstance(err, anthropic.APIConnectionError):
        code = ErrorCode.PROVIDER_UNAVAILABLE
    elif isinstance(err, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
        code = ErrorCode.AUTHENTICATION_FAILED
    elif isinstance(err, anthropic.NotFoundError):
        code = ErrorCode.MODEL_NOT_FOUND
    elif isinstance(err, anthropic.RateLimitError):
        code = ErrorCode.RATE_LIMIT_EXCEEDED
    elif isinstance(err, anthropic.BadRequestError):
        code = ErrorCode.INVALID_CONFIGURATION
    elif isinstance(err, anthropic.APIStatusError):
        # Errors raised mid-stream arrive as a plain APIStatusError: branch on the error type.
        if err.type == "rate_limit_error":
            code = ErrorCode.RATE_LIMIT_EXCEEDED
        elif err.type in ("overloaded_error", "api_error") or err.status_code >= 500:
            code = ErrorCode.PROVIDER_UNAVAILABLE
        else:
            code = ErrorCode.INTERNAL_ERROR
    else:
        code = ErrorCode.INTERNAL_ERROR
    return ProviderError(code, detail=type(err).__name__)


class AnthropicAdapter(ProviderAdapter):
    def __init__(self, client: AsyncAnthropic, model: str) -> None:
        self.client = client
        self.model = model

    def _request(self, messages: list[ChatMessage], params: dict) -> tuple[dict, str | list | None]:
        system = "\n\n".join(m.content for m in messages if m.role == "system" and m.content)
        request: dict = {
            "model": self.model,
            "max_tokens": params.get("max_tokens") or DEFAULT_MAX_TOKENS,
            "messages": [{"role": m.role, "content": m.content} for m in messages if m.role != "system"],
        }
        if system:
            request["system"] = system
        if params.get("stop"):
            request["stop_sequences"] = params["stop"]
        if params.get("effort"):
            request["output_config"] = {"effort": params["effort"]}
        if params.get("thinking"):
            request["thinking"] = params["thinking"]
        dropped = [p for p in _SAMPLING_PARAMS if params.get(p) is not None]
        if dropped:
            logger.debug("Dropping sampling parameters unsupported by Claude: %s", dropped)
        fallbacks = params["fallbacks"] if "fallbacks" in params else (
            "default" if self.model in _FALLBACK_MODELS else None
        )
        return request, fallbacks

    async def stream(self, messages: list[ChatMessage], params: dict) -> AsyncIterator[ProviderChunk]:
        request, fallbacks = self._request(messages, params)
        try:
            if fallbacks:
                manager = self.client.beta.messages.stream(**request, betas=[_FALLBACK_BETA], fallbacks=fallbacks)
            else:
                manager = self.client.messages.stream(**request)
            async with manager as stream:
                async for event in stream:
                    if event.type != "content_block_delta":
                        continue
                    if event.delta.type == "text_delta":
                        yield ProviderChunk(content=event.delta.text)
                    else:
                        yield ProviderChunk()  # thinking/signature deltas: keep-alive
                final = await stream.get_final_message()
        except anthropic.AnthropicError as err:
            raise translate_error(err) from err

        u = final.usage
        input_tokens = (u.input_tokens or 0) + (getattr(u, "cache_read_input_tokens", None) or 0) + (
            getattr(u, "cache_creation_input_tokens", None) or 0
        )
        yield ProviderChunk(
            finish_reason=_FINISH.get(final.stop_reason or "", "other"),
            usage=Usage(input_tokens=input_tokens, output_tokens=u.output_tokens),
        )

    async def health_check(self) -> None:
        try:
            await self.client.models.retrieve(self.model)
        except anthropic.AnthropicError as err:
            raise translate_error(err) from err

    async def aclose(self) -> None:
        await self.client.close()

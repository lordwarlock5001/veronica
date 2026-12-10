import asyncio
import contextlib
import logging
import uuid
from collections.abc import AsyncIterator

from app.core.config import InferenceSettings
from app.core.exceptions import ErrorCode, OrchestrationError, ProviderError, StreamCancelled
from app.core.metrics import RequestMetrics
from app.core.security import CurrentUser
from app.factories import ModelFactory
from app.schemas.chat import ChatCompletionRequest, ChatCompletionResponse, Usage
from app.schemas.model import ModelConfiguration
from app.schemas.streaming import (
    SSE_KEEPALIVE,
    ContentDelta,
    MessageEnd,
    MessageStart,
    StreamError,
    format_sse,
)
from app.services.stream_guard import KEEPALIVE, guarded_stream

logger = logging.getLogger(__name__)

# A failure of these kinds after text was already sent means the stream broke mid-answer.
_INTERRUPTION_CODES = {ErrorCode.PROVIDER_UNAVAILABLE, ErrorCode.INTERNAL_ERROR}


def new_request_id() -> str:
    return f"req_{uuid.uuid4().hex}"


class StreamRegistry:
    """In-flight streams of this process, so a caller can cancel one by request id.

    In-process only: with several replicas, route cancel requests to the same instance
    (sticky sessions) or replace this with a shared channel such as Redis pub/sub."""

    def __init__(self) -> None:
        self._streams: dict[str, tuple[str, asyncio.Event]] = {}

    def register(self, request_id: str, user_id: str) -> asyncio.Event:
        event = asyncio.Event()
        self._streams[request_id] = (user_id, event)
        return event

    def unregister(self, request_id: str) -> None:
        self._streams.pop(request_id, None)

    def cancel(self, request_id: str, user: CurrentUser) -> bool:
        entry = self._streams.get(request_id)
        if entry is None or (entry[0] != user.id and not user.is_admin):
            return False
        entry[1].set()
        return True


class ChatService:
    def __init__(self, model_factory: ModelFactory, streams: StreamRegistry, settings: InferenceSettings) -> None:
        self.model_factory = model_factory
        self.streams = streams
        self.settings = settings

    @staticmethod
    def _metrics(user: CurrentUser, config: ModelConfiguration, request_id: str, stream: bool) -> RequestMetrics:
        return RequestMetrics(
            request_id=request_id,
            user_id=user.id,
            model_config_id=config.id,
            provider=config.provider,
            model_id=config.model_id,
            stream=stream,
            pricing=config.pricing,
        )

    @staticmethod
    def _params(request: ChatCompletionRequest) -> dict:
        return request.parameters.model_dump(exclude_none=True) if request.parameters else {}

    async def complete(
        self, user: CurrentUser, config: ModelConfiguration, request: ChatCompletionRequest, request_id: str
    ) -> ChatCompletionResponse:
        metrics = self._metrics(user, config, request_id, stream=False)
        try:
            factory = await self.model_factory.get(config)
            result = await asyncio.wait_for(
                factory.chat(request.messages, stream=False, **self._params(request)),
                timeout=self.settings.request_timeout_seconds,
            )
        except TimeoutError:
            metrics.finish("error", error_code=ErrorCode.REQUEST_TIMEOUT)
            raise ProviderError(ErrorCode.REQUEST_TIMEOUT, detail="total request timeout") from None
        except OrchestrationError as err:
            metrics.finish("error", error_code=err.code)
            raise
        except Exception as err:
            logger.exception("Unexpected error in chat completion", extra={"fields": {"request_id": request_id}})
            metrics.finish("error", error_code=ErrorCode.INTERNAL_ERROR)
            raise OrchestrationError(ErrorCode.INTERNAL_ERROR) from err
        else:
            metrics.finish("success", usage=result.usage)
        finally:
            metrics.log()
        return ChatCompletionResponse(
            id=request_id,
            model=config.id,
            content=result.content,
            finish_reason=result.finish_reason,
            usage=result.usage,
        )

    async def stream(
        self, user: CurrentUser, config: ModelConfiguration, request: ChatCompletionRequest, request_id: str
    ) -> AsyncIterator[str]:
        """Yield SSE frames. Always ends with message_end or error, unless the client went away."""
        metrics = self._metrics(user, config, request_id, stream=True)
        cancel_event = self.streams.register(request_id, user.id)
        usage: Usage | None = None
        sent_text = False
        try:
            yield format_sse("message_start", MessageStart(request_id=request_id, model=config.id))
            factory = await self.model_factory.get(config)
            chunks = await factory.chat(request.messages, stream=True, **self._params(request))
            finish = None
            guarded = guarded_stream(
                chunks,
                cancel_event,
                first_chunk_timeout=self.settings.stream_first_token_timeout_seconds,
                idle_timeout=self.settings.stream_idle_timeout_seconds,
                keepalive_interval=self.settings.keepalive_interval_seconds,
            )
            async with contextlib.aclosing(guarded):
                async for item in guarded:
                    if item is KEEPALIVE:
                        yield SSE_KEEPALIVE
                        continue
                    if item.content:
                        metrics.first_token()
                        sent_text = True
                        yield format_sse("content_delta", ContentDelta(content=item.content))
                    usage = item.usage or usage
                    finish = item.finish_reason or finish
            if finish is None:
                raise ProviderError(ErrorCode.STREAM_INTERRUPTED, detail="provider stream ended without a finish signal")
            metrics.finish("success", usage=usage)
            yield format_sse("message_end", MessageEnd(finish_reason=finish, usage=usage))
        except StreamCancelled:
            metrics.finish("cancelled", usage=usage)
            yield format_sse("message_end", MessageEnd(finish_reason="cancelled", usage=usage))
        except (asyncio.CancelledError, GeneratorExit):
            # Client disconnected: the guard already stopped the provider stream.
            metrics.finish("cancelled", usage=usage, error_code="CLIENT_DISCONNECTED")
            raise
        except OrchestrationError as err:
            if sent_text and err.code in _INTERRUPTION_CODES:
                err = ProviderError(ErrorCode.STREAM_INTERRUPTED, detail=err.detail)
            if err.detail:
                logger.warning(
                    "Stream failed", extra={"fields": {"request_id": request_id, "code": err.code, "detail": err.detail}}
                )
            metrics.finish("error", usage=usage, error_code=err.code)
            yield format_sse("error", StreamError(code=err.code, message=err.message))
        except Exception:
            logger.exception("Unexpected error in chat stream", extra={"fields": {"request_id": request_id}})
            metrics.finish("error", usage=usage, error_code=ErrorCode.INTERNAL_ERROR)
            internal = OrchestrationError(ErrorCode.INTERNAL_ERROR)
            yield format_sse("error", StreamError(code=internal.code, message=internal.message))
        finally:
            self.streams.unregister(request_id)
            metrics.log()

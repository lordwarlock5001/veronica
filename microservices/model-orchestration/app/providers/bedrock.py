"""AWS Bedrock through the Converse API, which works the same way for every Bedrock model.

boto3 is synchronous, so blocking calls run in worker threads."""

import asyncio
from collections.abc import AsyncIterator
from typing import Any

from botocore.exceptions import (
    BotoCoreError,
    ClientError,
    ConnectTimeoutError,
    EndpointConnectionError,
    NoCredentialsError,
    PartialCredentialsError,
    ReadTimeoutError,
)

from app.core.exceptions import ErrorCode, ProviderError
from app.providers.base import ProviderAdapter
from app.schemas.chat import ChatMessage, FinishReason, Usage
from app.schemas.streaming import ProviderChunk

_FINISH: dict[str, FinishReason] = {
    "end_turn": "stop",
    "stop_sequence": "stop",
    "max_tokens": "length",
    "model_context_window_exceeded": "length",
    "content_filtered": "content_filter",
    "guardrail_intervened": "content_filter",
}
_ERROR_CODES = {
    "AccessDeniedException": ErrorCode.AUTHENTICATION_FAILED,
    "UnrecognizedClientException": ErrorCode.AUTHENTICATION_FAILED,
    "ExpiredTokenException": ErrorCode.AUTHENTICATION_FAILED,
    "InvalidSignatureException": ErrorCode.AUTHENTICATION_FAILED,
    "ResourceNotFoundException": ErrorCode.MODEL_NOT_FOUND,
    "ValidationException": ErrorCode.INVALID_CONFIGURATION,
    "ThrottlingException": ErrorCode.RATE_LIMIT_EXCEEDED,
    "ServiceQuotaExceededException": ErrorCode.RATE_LIMIT_EXCEEDED,
    "ModelTimeoutException": ErrorCode.REQUEST_TIMEOUT,
    "ModelNotReadyException": ErrorCode.PROVIDER_UNAVAILABLE,
    "ServiceUnavailableException": ErrorCode.PROVIDER_UNAVAILABLE,
    "InternalServerException": ErrorCode.PROVIDER_UNAVAILABLE,
    "ModelStreamErrorException": ErrorCode.STREAM_INTERRUPTED,
    "ModelErrorException": ErrorCode.PROVIDER_UNAVAILABLE,
}
_INFERENCE_CONFIG = {"max_tokens": "maxTokens", "temperature": "temperature", "top_p": "topP", "stop": "stopSequences"}
_IGNORED = {"context_window"}
_END = object()


def translate_error(err: Exception) -> ProviderError:
    if isinstance(err, ClientError):
        aws_code = err.response.get("Error", {}).get("Code", "ClientError")
        return ProviderError(_ERROR_CODES.get(aws_code, ErrorCode.INTERNAL_ERROR), detail=aws_code)
    if isinstance(err, (NoCredentialsError, PartialCredentialsError)):
        return ProviderError(ErrorCode.AUTHENTICATION_FAILED, detail=type(err).__name__)
    if isinstance(err, (ReadTimeoutError, ConnectTimeoutError)):
        return ProviderError(ErrorCode.REQUEST_TIMEOUT, detail=type(err).__name__)
    if isinstance(err, EndpointConnectionError):
        return ProviderError(ErrorCode.PROVIDER_UNAVAILABLE, detail=type(err).__name__)
    return ProviderError(ErrorCode.INTERNAL_ERROR, detail=type(err).__name__)


def to_converse_messages(messages: list[ChatMessage]) -> tuple[list[dict], list[dict]]:
    """System messages go to the separate `system` field; consecutive same-role messages are
    merged, since Converse requires user/assistant turns to alternate."""
    system = [{"text": m.content} for m in messages if m.role == "system" and m.content]
    turns: list[dict] = []
    for m in messages:
        if m.role == "system" or not m.content:
            continue
        if turns and turns[-1]["role"] == m.role:
            turns[-1]["content"].append({"text": m.content})
        else:
            turns.append({"role": m.role, "content": [{"text": m.content}]})
    return system, turns


class BedrockAdapter(ProviderAdapter):
    def __init__(self, client: Any, model: str) -> None:
        self.client = client  # boto3 "bedrock-runtime" client
        self.model = model

    def _request(self, messages: list[ChatMessage], params: dict) -> dict:
        system, turns = to_converse_messages(messages)
        inference: dict[str, Any] = {}
        additional: dict[str, Any] = {}
        for key, value in params.items():
            if value is None or key in _IGNORED:
                continue
            if key in _INFERENCE_CONFIG:
                inference[_INFERENCE_CONFIG[key]] = value
            else:
                additional[key] = value  # model-specific fields, e.g. top_k
        request: dict[str, Any] = {"modelId": self.model, "messages": turns}
        if system:
            request["system"] = system
        if inference:
            request["inferenceConfig"] = inference
        if additional:
            request["additionalModelRequestFields"] = additional
        return request

    async def stream(self, messages: list[ChatMessage], params: dict) -> AsyncIterator[ProviderChunk]:
        request = self._request(messages, params)
        try:
            response = await asyncio.to_thread(self.client.converse_stream, **request)
        except (ClientError, BotoCoreError) as err:
            raise translate_error(err) from err

        event_stream = response["stream"]
        events = iter(event_stream)
        finish: FinishReason | None = None
        usage: Usage | None = None
        try:
            while True:
                try:
                    event = await asyncio.to_thread(next, events, _END)
                except (ClientError, BotoCoreError) as err:
                    raise translate_error(err) from err
                if event is _END:
                    break
                if "contentBlockDelta" in event:
                    text = event["contentBlockDelta"].get("delta", {}).get("text")
                    yield ProviderChunk(content=text) if text else ProviderChunk()
                elif "messageStop" in event:
                    finish = _FINISH.get(event["messageStop"].get("stopReason"), "other")
                elif "metadata" in event:
                    raw = event["metadata"].get("usage", {})
                    usage = Usage(input_tokens=raw.get("inputTokens"), output_tokens=raw.get("outputTokens"))
        finally:
            # Closing the HTTP stream stops generation when the caller cancels.
            close = getattr(event_stream, "close", None)
            if close:
                close()
        if finish is not None:
            yield ProviderChunk(finish_reason=finish, usage=usage)

    async def health_check(self) -> None:
        # A one-token request: the only check that also proves model access is granted.
        request = {
            "modelId": self.model,
            "messages": [{"role": "user", "content": [{"text": "ping"}]}],
            "inferenceConfig": {"maxTokens": 1},
        }
        try:
            await asyncio.to_thread(self.client.converse, **request)
        except (ClientError, BotoCoreError) as err:
            raise translate_error(err) from err

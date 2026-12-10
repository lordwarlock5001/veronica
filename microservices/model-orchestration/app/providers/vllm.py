"""vLLM through its OpenAI-compatible API: POST {base_url}/chat/completions, SSE stream."""

import json
from collections.abc import AsyncIterator

import httpx2

from app.core.exceptions import ErrorCode, ProviderError
from app.providers._http import raise_for_status, translate_http_errors
from app.providers.base import ProviderAdapter
from app.schemas.chat import ChatMessage, FinishReason, Usage
from app.schemas.streaming import ProviderChunk

_FINISH: dict[str, FinishReason] = {"stop": "stop", "length": "length", "content_filter": "content_filter"}
# Ollama-style name with no OpenAI equivalent; vLLM fixes the context window at server start.
_UNSUPPORTED = {"context_window"}


class VLLMAdapter(ProviderAdapter):
    def __init__(self, client: httpx2.AsyncClient, model: str) -> None:
        self.client = client
        self.model = model

    async def stream(self, messages: list[ChatMessage], params: dict) -> AsyncIterator[ProviderChunk]:
        body = {k: v for k, v in params.items() if v is not None and k not in _UNSUPPORTED}
        # Fixed fields last so parameters can never override them.
        body.update(
            model=self.model,
            messages=[m.model_dump() for m in messages],
            stream=True,
            stream_options={"include_usage": True},
        )
        finish: FinishReason | None = None
        usage: Usage | None = None
        async with translate_http_errors():
            async with self.client.stream("POST", "chat/completions", json=body) as response:
                if response.status_code >= 400:
                    raise_for_status(response.status_code, (await response.aread()).decode(errors="replace"))
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        payload = json.loads(data)
                    except ValueError:
                        raise ProviderError(ErrorCode.STREAM_INTERRUPTED, detail="malformed SSE data") from None
                    if payload.get("error"):
                        raise ProviderError(ErrorCode.PROVIDER_UNAVAILABLE, detail=str(payload["error"]))
                    for choice in payload.get("choices") or []:
                        delta = choice.get("delta") or {}
                        if delta.get("content"):
                            yield ProviderChunk(content=delta["content"])
                        elif delta.get("reasoning_content"):
                            yield ProviderChunk()  # keep-alive while a reasoning model thinks
                        if choice.get("finish_reason"):
                            finish = _FINISH.get(choice["finish_reason"], "other")
                    if payload.get("usage"):
                        usage = Usage(
                            input_tokens=payload["usage"].get("prompt_tokens"),
                            output_tokens=payload["usage"].get("completion_tokens"),
                        )
        if finish is not None:
            yield ProviderChunk(finish_reason=finish, usage=usage)

    async def health_check(self) -> None:
        async with translate_http_errors():
            response = await self.client.get("models")
        raise_for_status(response.status_code, response.text)
        served = {entry.get("id") for entry in response.json().get("data", [])}
        if self.model not in served:
            raise ProviderError(ErrorCode.MODEL_NOT_FOUND, detail=f"'{self.model}' is not served by this vLLM server")

    async def aclose(self) -> None:
        await self.client.aclose()

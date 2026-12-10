"""Ollama native API: POST /api/chat, newline-delimited JSON stream."""

import json
from collections.abc import AsyncIterator

import httpx2

from app.core.exceptions import ErrorCode, ProviderError
from app.providers._http import raise_for_status, translate_http_errors
from app.providers.base import ProviderAdapter
from app.schemas.chat import ChatMessage, FinishReason, Usage
from app.schemas.streaming import ProviderChunk

# Veronica parameter name -> Ollama option name. Anything else is passed through as-is
# (top_k, repeat_penalty, seed, ...).
_OPTION_NAMES = {"max_tokens": "num_predict", "context_window": "num_ctx"}
_FINISH = {"stop": "stop", "length": "length"}


class OllamaAdapter(ProviderAdapter):
    def __init__(self, client: httpx2.AsyncClient, model: str) -> None:
        self.client = client
        self.model = model

    @staticmethod
    def _options(params: dict) -> dict:
        return {_OPTION_NAMES.get(k, k): v for k, v in params.items() if v is not None}

    async def stream(self, messages: list[ChatMessage], params: dict) -> AsyncIterator[ProviderChunk]:
        body = {
            "options": self._options(params),
            "model": self.model,
            "messages": [m.model_dump() for m in messages],
            "stream": True,
        }
        async with translate_http_errors():
            async with self.client.stream("POST", "/api/chat", json=body) as response:
                if response.status_code >= 400:
                    raise_for_status(response.status_code, (await response.aread()).decode(errors="replace"))
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        data = json.loads(line)
                    except ValueError:
                        raise ProviderError(ErrorCode.STREAM_INTERRUPTED, detail="malformed NDJSON line") from None
                    if "error" in data:
                        raise ProviderError(ErrorCode.PROVIDER_UNAVAILABLE, detail=str(data["error"]))
                    message = data.get("message") or {}
                    if message.get("content"):
                        yield ProviderChunk(content=message["content"])
                    elif message.get("thinking"):
                        yield ProviderChunk()  # keep-alive while a reasoning model thinks
                    if data.get("done"):
                        yield ProviderChunk(
                            finish_reason=_FINISH.get(data.get("done_reason"), "stop"),
                            usage=Usage(
                                input_tokens=data.get("prompt_eval_count"),
                                output_tokens=data.get("eval_count"),
                            ),
                        )
                        return

    async def health_check(self) -> None:
        async with translate_http_errors():
            response = await self.client.get("/api/tags")
        raise_for_status(response.status_code, response.text)
        names = set()
        for entry in response.json().get("models", []):
            names.update(n for n in (entry.get("name"), entry.get("model")) if n)
        if self.model not in names and f"{self.model}:latest" not in names:
            raise ProviderError(ErrorCode.MODEL_NOT_FOUND, detail=f"'{self.model}' is not pulled on this Ollama server")

    async def aclose(self) -> None:
        await self.client.aclose()

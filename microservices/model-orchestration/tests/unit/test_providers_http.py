"""Ollama and vLLM adapters against a mocked HTTP transport."""

import json

import httpx2
import pytest

from app.core.exceptions import ErrorCode, ProviderError
from app.providers.ollama import OllamaAdapter
from app.providers.vllm import VLLMAdapter
from app.schemas.chat import ChatMessage

MESSAGES = [ChatMessage(role="system", content="Be brief."), ChatMessage(role="user", content="Hi")]


def client(handler, base_url="http://provider") -> httpx2.AsyncClient:
    return httpx2.AsyncClient(base_url=base_url, transport=httpx2.MockTransport(handler))


async def collect(adapter, params=None):
    return [c async for c in adapter.stream(MESSAGES, params or {})]


# ---------- Ollama ----------

def ollama_lines(*objs) -> bytes:
    return b"".join(json.dumps(o).encode() + b"\n" for o in objs)


async def test_ollama_streams_and_normalizes():
    seen = {}

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen["path"] = request.url.path
        seen["body"] = json.loads(request.content)
        return httpx2.Response(
            200,
            content=ollama_lines(
                {"message": {"role": "assistant", "content": "Hel"}, "done": False},
                {"message": {"role": "assistant", "content": "lo"}, "done": False},
                {"message": {"role": "assistant", "content": ""}, "done": True, "done_reason": "length",
                 "prompt_eval_count": 7, "eval_count": 2},
            ),
        )

    adapter = OllamaAdapter(client(handler), "qwen2.5-coder:7b")
    chunks = await collect(adapter, {"temperature": 0.2, "max_tokens": 50, "context_window": 8192, "top_k": 40})

    assert "".join(c.content for c in chunks) == "Hello"
    assert chunks[-1].finish_reason == "length"
    assert chunks[-1].usage.input_tokens == 7 and chunks[-1].usage.output_tokens == 2
    assert seen["path"] == "/api/chat"
    assert seen["body"]["model"] == "qwen2.5-coder:7b" and seen["body"]["stream"] is True
    assert seen["body"]["options"] == {"temperature": 0.2, "num_predict": 50, "num_ctx": 8192, "top_k": 40}


async def test_ollama_complete_aggregates():
    def handler(request):
        return httpx2.Response(200, content=ollama_lines(
            {"message": {"content": "Hi there"}, "done": False},
            {"message": {"content": ""}, "done": True, "done_reason": "stop"},
        ))

    result = await OllamaAdapter(client(handler), "m").complete(MESSAGES, {})
    assert result.content == "Hi there" and result.finish_reason == "stop"


async def test_ollama_missing_model_maps_to_model_not_found():
    adapter = OllamaAdapter(client(lambda r: httpx2.Response(404, json={"error": "model 'x' not found"})), "x")
    with pytest.raises(ProviderError) as exc:
        await collect(adapter)
    assert exc.value.code == ErrorCode.MODEL_NOT_FOUND
    assert exc.value.status_code == 502  # provider-side, not a missing Veronica model


async def test_ollama_unreachable_maps_to_provider_unavailable():
    def handler(request):
        raise httpx2.ConnectError("refused")

    with pytest.raises(ProviderError) as exc:
        await collect(OllamaAdapter(client(handler), "m"))
    assert exc.value.code == ErrorCode.PROVIDER_UNAVAILABLE


async def test_ollama_health_check_requires_pulled_model():
    tags = {"models": [{"name": "llama3:latest", "model": "llama3:latest"}]}
    adapter = OllamaAdapter(client(lambda r: httpx2.Response(200, json=tags)), "llama3")
    await adapter.health_check()  # matches the implicit :latest tag

    missing = OllamaAdapter(client(lambda r: httpx2.Response(200, json=tags)), "qwen2.5-coder:7b")
    with pytest.raises(ProviderError) as exc:
        await missing.health_check()
    assert exc.value.code == ErrorCode.MODEL_NOT_FOUND


# ---------- vLLM ----------

def sse(*payloads) -> bytes:
    out = b""
    for p in payloads:
        out += b"data: " + (p if isinstance(p, bytes) else json.dumps(p).encode()) + b"\n\n"
    return out


async def test_vllm_streams_with_usage_and_auth_header():
    seen = {}

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen["path"] = request.url.path
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        return httpx2.Response(200, content=sse(
            {"choices": [{"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}]},
            {"choices": [{"index": 0, "delta": {"content": "def "}, "finish_reason": None}]},
            {"choices": [{"index": 0, "delta": {"content": "f(): pass"}, "finish_reason": "stop"}]},
            {"choices": [], "usage": {"prompt_tokens": 11, "completion_tokens": 4}},
            b"[DONE]",
        ))

    http = httpx2.AsyncClient(
        base_url="http://vllm:8000/v1", headers={"Authorization": "Bearer k"}, transport=httpx2.MockTransport(handler)
    )
    # A parameter trying to override fixed fields must not win.
    chunks = await collect(VLLMAdapter(http, "Qwen/Qwen2.5-Coder"), {"max_tokens": 64, "model": "evil", "context_window": 4096})

    assert "".join(c.content for c in chunks) == "def f(): pass"
    assert chunks[-1].finish_reason == "stop"
    assert (chunks[-1].usage.input_tokens, chunks[-1].usage.output_tokens) == (11, 4)
    assert seen["path"] == "/v1/chat/completions"
    assert seen["auth"] == "Bearer k"
    assert seen["body"]["model"] == "Qwen/Qwen2.5-Coder"
    assert seen["body"]["stream_options"] == {"include_usage": True}
    assert seen["body"]["max_tokens"] == 64 and "context_window" not in seen["body"]


async def test_vllm_rate_limit_and_auth_errors():
    for status, code in ((429, ErrorCode.RATE_LIMIT_EXCEEDED), (401, ErrorCode.AUTHENTICATION_FAILED), (503, ErrorCode.PROVIDER_UNAVAILABLE)):
        adapter = VLLMAdapter(client(lambda r, s=status: httpx2.Response(s, text="nope"), "http://v/v1"), "m")
        with pytest.raises(ProviderError) as exc:
            await collect(adapter)
        assert exc.value.code == code


async def test_vllm_stream_without_finish_yields_no_finish_chunk():
    adapter = VLLMAdapter(client(lambda r: httpx2.Response(200, content=sse(
        {"choices": [{"delta": {"content": "partial"}, "finish_reason": None}]},
    )), "http://v/v1"), "m")
    chunks = await collect(adapter)
    assert [c.finish_reason for c in chunks] == [None]  # chat service reports STREAM_INTERRUPTED


async def test_vllm_health_check_lists_models():
    adapter = VLLMAdapter(client(lambda r: httpx2.Response(200, json={"data": [{"id": "m"}]}), "http://v/v1"), "m")
    await adapter.health_check()
    other = VLLMAdapter(client(lambda r: httpx2.Response(200, json={"data": [{"id": "x"}]}), "http://v/v1"), "m")
    with pytest.raises(ProviderError):
        await other.health_check()

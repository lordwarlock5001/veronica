"""Bedrock (fake boto3 client) and Anthropic (real SDK over a mocked transport)."""

import json

import httpx2
import pytest
from anthropic import AsyncAnthropic
from botocore.exceptions import ClientError

from app.core.exceptions import ErrorCode, ProviderError
from app.providers.anthropic import AnthropicAdapter
from app.providers.bedrock import BedrockAdapter, to_converse_messages
from app.schemas.chat import ChatMessage

MESSAGES = [
    ChatMessage(role="system", content="You are a coding assistant."),
    ChatMessage(role="user", content="Explain"),
    ChatMessage(role="user", content="Kubernetes deployments."),
    ChatMessage(role="assistant", content="Sure."),
    ChatMessage(role="user", content="Go on."),
]


async def collect(adapter, params=None):
    return [c async for c in adapter.stream(MESSAGES, params or {})]


# ---------- Bedrock ----------

class FakeEventStream:
    def __init__(self, events, error=None):
        self.events, self.error, self.closed = events, error, False

    def __iter__(self):
        yield from self.events
        if self.error:
            raise self.error

    def close(self):
        self.closed = True


class FakeBedrockClient:
    def __init__(self, events=(), error=None, call_error=None):
        self.stream = FakeEventStream(list(events), error)
        self.call_error = call_error
        self.requests = []

    def converse_stream(self, **request):
        self.requests.append(request)
        if self.call_error:
            raise self.call_error
        return {"stream": self.stream}

    def converse(self, **request):
        if self.call_error:
            raise self.call_error
        return {}


def client_error(code: str) -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": "x"}}, "ConverseStream")


def test_converse_messages_hoist_system_and_merge_turns():
    system, turns = to_converse_messages(MESSAGES)
    assert system == [{"text": "You are a coding assistant."}]
    assert [t["role"] for t in turns] == ["user", "assistant", "user"]
    assert turns[0]["content"] == [{"text": "Explain"}, {"text": "Kubernetes deployments."}]


async def test_bedrock_streams_and_closes_event_stream():
    fake = FakeBedrockClient(events=[
        {"messageStart": {"role": "assistant"}},
        {"contentBlockDelta": {"delta": {"text": "Deploy"}, "contentBlockIndex": 0}},
        {"contentBlockDelta": {"delta": {"text": "ments"}, "contentBlockIndex": 0}},
        {"messageStop": {"stopReason": "max_tokens"}},
        {"metadata": {"usage": {"inputTokens": 20, "outputTokens": 2}}},
    ])
    chunks = await collect(BedrockAdapter(fake, "anthropic.claude"), {"max_tokens": 2, "temperature": 0.5, "top_k": 5})

    assert "".join(c.content for c in chunks) == "Deployments"
    assert chunks[-1].finish_reason == "length"
    assert (chunks[-1].usage.input_tokens, chunks[-1].usage.output_tokens) == (20, 2)
    assert fake.stream.closed
    request = fake.requests[0]
    assert request["inferenceConfig"] == {"maxTokens": 2, "temperature": 0.5}
    assert request["additionalModelRequestFields"] == {"top_k": 5}
    assert request["system"] == [{"text": "You are a coding assistant."}]


@pytest.mark.parametrize(
    ("aws_code", "expected"),
    [
        ("ThrottlingException", ErrorCode.RATE_LIMIT_EXCEEDED),
        ("AccessDeniedException", ErrorCode.AUTHENTICATION_FAILED),
        ("ResourceNotFoundException", ErrorCode.MODEL_NOT_FOUND),
        ("ValidationException", ErrorCode.INVALID_CONFIGURATION),
        ("ServiceUnavailableException", ErrorCode.PROVIDER_UNAVAILABLE),
    ],
)
async def test_bedrock_error_mapping(aws_code, expected):
    with pytest.raises(ProviderError) as exc:
        await collect(BedrockAdapter(FakeBedrockClient(call_error=client_error(aws_code)), "m"))
    assert exc.value.code == expected


async def test_bedrock_mid_stream_error_closes_stream():
    fake = FakeBedrockClient(
        events=[{"contentBlockDelta": {"delta": {"text": "Hi"}}}], error=client_error("ModelStreamErrorException")
    )
    with pytest.raises(ProviderError) as exc:
        await collect(BedrockAdapter(fake, "m"))
    assert exc.value.code == ErrorCode.STREAM_INTERRUPTED
    assert fake.stream.closed


# ---------- Anthropic ----------

def anthropic_sse(text_parts, stop_reason="end_turn", error=None) -> bytes:
    events = [
        ("message_start", {"type": "message_start", "message": {
            "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-5", "content": [],
            "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 12, "output_tokens": 1}}}),
        ("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}),
    ]
    for part in text_parts:
        events.append(("content_block_delta", {"type": "content_block_delta", "index": 0,
                                               "delta": {"type": "text_delta", "text": part}}))
    if error:
        events.append(("error", {"type": "error", "error": {"type": error, "message": "boom"}}))
    else:
        events += [
            ("content_block_stop", {"type": "content_block_stop", "index": 0}),
            ("message_delta", {"type": "message_delta", "delta": {"stop_reason": stop_reason, "stop_sequence": None},
                               "usage": {"output_tokens": 5}}),
            ("message_stop", {"type": "message_stop"}),
        ]
    return "".join(f"event: {name}\ndata: {json.dumps(data)}\n\n" for name, data in events).encode()


def anthropic_client(handler) -> AsyncAnthropic:
    return AsyncAnthropic(
        api_key="test-key", max_retries=0, http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    )


async def test_anthropic_streams_drops_sampling_and_uses_fallbacks():
    seen = {}

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen["url"] = str(request.url)
        seen["beta"] = request.headers.get("anthropic-beta")
        seen["body"] = json.loads(request.content)
        return httpx2.Response(200, headers={"content-type": "text/event-stream"}, content=anthropic_sse(["Hello", " World"]))

    adapter = AnthropicAdapter(anthropic_client(handler), "claude-opus-5-5")
    chunks = await collect(adapter, {"temperature": 0.7, "max_tokens": 4096, "effort": "high"})

    assert "".join(c.content for c in chunks) == "Hello World"
    assert chunks[-1].finish_reason == "stop"
    assert (chunks[-1].usage.input_tokens, chunks[-1].usage.output_tokens) == (12, 5)
    body = seen["body"]
    assert "temperature" not in body
    assert body["max_tokens"] == 4096 and body["output_config"] == {"effort": "high"}
    assert body["system"] == "You are a coding assistant."
    assert all(m["role"] != "system" for m in body["messages"])
    assert body["fallbacks"] == "default" and "server-side-fallback" in seen["beta"]


async def test_anthropic_fallbacks_can_be_disabled_and_refusal_maps():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx2.Response(200, headers={"content-type": "text/event-stream"},
                               content=anthropic_sse(["No."], stop_reason="refusal"))

    chunks = await collect(AnthropicAdapter(anthropic_client(handler), "claude-opus-5-5"), {"fallbacks": None})
    assert "fallbacks" not in seen["body"]
    assert chunks[-1].finish_reason == "content_filter"


@pytest.mark.parametrize(
    ("status", "error_type", "expected"),
    [
        (401, "authentication_error", ErrorCode.AUTHENTICATION_FAILED),
        (404, "not_found_error", ErrorCode.MODEL_NOT_FOUND),
        (429, "rate_limit_error", ErrorCode.RATE_LIMIT_EXCEEDED),
        (529, "overloaded_error", ErrorCode.PROVIDER_UNAVAILABLE),
    ],
)
async def test_anthropic_http_errors(status, error_type, expected):
    def handler(request):
        return httpx2.Response(status, json={"type": "error", "error": {"type": error_type, "message": "x"}})

    with pytest.raises(ProviderError) as exc:
        await collect(AnthropicAdapter(anthropic_client(handler), "claude-haiku-5-5"))
    assert exc.value.code == expected


async def test_anthropic_mid_stream_overload():
    def handler(request):
        return httpx2.Response(200, headers={"content-type": "text/event-stream"},
                               content=anthropic_sse(["Hel"], error="overloaded_error"))

    adapter = AnthropicAdapter(anthropic_client(handler), "claude-haiku-5-5")
    received = []
    with pytest.raises(ProviderError) as exc:
        async for chunk in adapter.stream(MESSAGES, {}):
            received.append(chunk.content)
    assert received == ["Hel"]
    assert exc.value.code == ErrorCode.PROVIDER_UNAVAILABLE


async def test_anthropic_health_check_uses_models_api():
    def handler(request):
        assert request.url.path == "/v1/models/claude-opus-5-5"
        return httpx2.Response(200, json={"id": "claude-opus-5-5", "type": "model", "display_name": "Claude Opus 5.5",
                                          "created_at": "2026-01-01T00:00:00Z"})

    await AnthropicAdapter(anthropic_client(handler), "claude-opus-5-5").health_check()

"""The SSE contract, error normalization, timeouts and cancellation, using the fake provider."""

import asyncio
import json
from datetime import UTC, datetime

from app.core.config import CredentialSettings, InferenceSettings
from app.core.credentials import CredentialResolver
from app.core.exceptions import ErrorCode
from app.core.security import CurrentUser
from app.factories import ModelFactory, default_registry
from app.schemas.chat import ChatCompletionRequest
from app.schemas.model import ModelConfiguration
from app.services.chat_service import ChatService, StreamRegistry
from tests.fixtures.fake_provider import FakeAdapter

SETTINGS = InferenceSettings(
    stream_first_token_timeout_seconds=1, stream_idle_timeout_seconds=0.5, keepalive_interval_seconds=0.2
)
USER = CurrentUser(id="user_001", is_admin=False)
REQUEST = ChatCompletionRequest(messages=[{"role": "user", "content": "Hi"}], stream=True)


def service() -> ChatService:
    factory = ModelFactory(default_registry, CredentialResolver(CredentialSettings()), SETTINGS)
    return ChatService(factory, StreamRegistry(), SETTINGS)


def config(**connection) -> ModelConfiguration:
    now = datetime.now(UTC)
    return ModelConfiguration(
        id="fake-model", name="Fake", provider="fake", model_id="fake-1", connection=connection,
        pricing={"input_per_million_tokens": 1.0, "output_per_million_tokens": 2.0},
        created_at=now, updated_at=now,
    )


def parse(frames: list[str]) -> list[tuple[str, dict | None]]:
    events = []
    for frame in frames:
        if frame.startswith(":"):
            events.append(("keepalive", None))
            continue
        lines = dict(line.split(": ", 1) for line in frame.strip().split("\n"))
        events.append((lines["event"], json.loads(lines["data"])))
    return events


async def run(svc: ChatService, cfg: ModelConfiguration, request_id="req_test") -> list[tuple[str, dict | None]]:
    return parse([frame async for frame in svc.stream(USER, cfg, REQUEST, request_id)])


async def test_stream_follows_event_contract():
    events = await run(service(), config(reply="Hello World"))
    names = [name for name, _ in events]
    assert names == ["message_start", "content_delta", "content_delta", "message_end"]
    assert events[0][1] == {"request_id": "req_test", "model": "fake-model"}
    assert "".join(data["content"] for name, data in events if name == "content_delta") == "Hello World"
    assert events[-1][1] == {"finish_reason": "stop", "usage": {"input_tokens": 3, "output_tokens": 2}}


async def test_error_before_text_keeps_its_code():
    events = await run(service(), config(fail_after_chunks=0))
    assert events[-1] == ("error", {"code": ErrorCode.PROVIDER_UNAVAILABLE, "message": "The model provider is unavailable."})


async def test_error_after_text_is_stream_interrupted():
    events = await run(service(), config(reply="a b c", fail_after_chunks=1))
    assert [n for n, _ in events] == ["message_start", "content_delta", "error"]
    assert events[-1][1]["code"] == ErrorCode.STREAM_INTERRUPTED


async def test_stream_ending_without_finish_is_interrupted():
    events = await run(service(), config(skip_finish=True))
    assert events[-1][1]["code"] == ErrorCode.STREAM_INTERRUPTED


async def test_stalled_provider_times_out_with_keepalives_and_closes_provider():
    before = FakeAdapter.closed_streams
    events = await run(service(), config(reply="a b", hang_after_chunks=1))
    names = [n for n, _ in events]
    assert names[:2] == ["message_start", "content_delta"]
    assert "keepalive" in names
    assert events[-1] == ("error", {"code": ErrorCode.REQUEST_TIMEOUT, "message": "The model provider did not respond in time."})
    assert FakeAdapter.closed_streams == before + 1


async def test_cancel_request_stops_stream_and_provider():
    svc = service()
    before = FakeAdapter.closed_streams
    frames = []

    async def consume():
        async for frame in svc.stream(USER, config(reply="a b", hang_after_chunks=1), REQUEST, "req_cancel"):
            frames.append(frame)

    task = asyncio.create_task(consume())
    await asyncio.sleep(0.1)
    other_user = CurrentUser(id="someone_else", is_admin=False)
    assert svc.streams.cancel("req_cancel", other_user) is False  # cannot cancel another user's stream
    assert svc.streams.cancel("req_cancel", USER) is True
    await asyncio.wait_for(task, 2)

    events = parse(frames)
    assert events[-1] == ("message_end", {"finish_reason": "cancelled"})
    assert FakeAdapter.closed_streams == before + 1
    assert svc.streams.cancel("req_cancel", USER) is False  # unregistered after finishing


async def test_client_disconnect_closes_provider_stream():
    svc = service()
    before = FakeAdapter.closed_streams
    started = asyncio.Event()

    async def consume():
        async for frame in svc.stream(USER, config(reply="a b", hang_after_chunks=1), REQUEST, "req_gone"):
            if "content_delta" in frame:
                started.set()

    task = asyncio.create_task(consume())
    await asyncio.wait_for(started.wait(), 1)
    task.cancel()  # what Starlette does when the client disconnects
    await asyncio.gather(task, return_exceptions=True)
    await asyncio.sleep(0)
    assert FakeAdapter.closed_streams == before + 1


async def test_non_streaming_uses_same_contract():
    result = await service().complete(USER, config(reply="Hello World"), REQUEST, "req_plain")
    assert result.content == "Hello World"
    assert result.finish_reason == "stop"
    assert result.usage.output_tokens == 2

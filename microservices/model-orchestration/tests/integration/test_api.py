"""End-to-end API tests against a real MongoDB (set MONGO_TEST_URI). Skipped when unreachable."""

import json

import httpx2
import pytest
from pymongo import AsyncMongoClient

from app.core.config import get_settings
from app.core.security import create_access_token
from app.database.mongodb import MongoDB
from app.main import app

pytestmark = pytest.mark.integration

ADMIN = {"Authorization": f"Bearer {create_access_token('admin_1', ['admin'])}"}
ALICE = {"Authorization": f"Bearer {create_access_token('alice')}"}
BOB = {"Authorization": f"Bearer {create_access_token('bob')}"}


@pytest.fixture(scope="session")
async def client():
    cfg = get_settings().mongodb
    probe = AsyncMongoClient(cfg.uri, serverSelectionTimeoutMS=1000)
    try:
        await probe.admin.command("ping")
    except Exception:
        pytest.skip(f"MongoDB not reachable at {cfg.uri}")
    finally:
        await probe.close()

    await MongoDB().connect()
    async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://test") as http:
        yield http
    await MongoDB().db.client.drop_database(cfg.database)
    await MongoDB().close()


def sse_events(body: str) -> list[tuple[str, dict]]:
    events = []
    for frame in body.strip().split("\n\n"):
        if frame.startswith(":"):
            continue
        lines = dict(line.split(": ", 1) for line in frame.split("\n"))
        events.append((lines["event"], json.loads(lines["data"])))
    return events


async def test_requires_authentication(client):
    response = await client.get("/api/v1/models")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTHENTICATION_FAILED"


async def test_full_model_lifecycle(client):
    # Only admins register models.
    model = {"id": "fake-shared", "name": "Fake Shared", "provider": "fake", "model_id": "fake-1",
             "connection": {"reply": "Hello World"}, "parameters": {"temperature": 0.3},
             "pricing": {"input_per_million_tokens": 1, "output_per_million_tokens": 2}}
    assert (await client.post("/api/v1/models", json=model, headers=ALICE)).status_code == 403
    created = await client.post("/api/v1/models", json=model, headers=ADMIN)
    assert created.status_code == 201, created.text
    assert created.json()["health"]["status"] == "unknown"
    assert (await client.post("/api/v1/models", json=model, headers=ADMIN)).status_code == 409

    # Invalid provider settings and unknown providers are rejected at registration.
    bad = {**model, "id": "bad", "name": "Bad", "connection": {"nope": 1}}
    assert (await client.post("/api/v1/models", json=bad, headers=ADMIN)).json()["error"]["code"] == "INVALID_CONFIGURATION"
    unknown = {**model, "id": "unk", "name": "Unknown", "provider": "nope"}
    assert (await client.post("/api/v1/models", json=unknown, headers=ADMIN)).status_code == 400

    # Without a grant Alice sees nothing and cannot chat.
    assert (await client.get("/api/v1/models", headers=ALICE)).json() == []
    chat = {"model": "fake-shared", "messages": [{"role": "user", "content": "Hi"}]}
    denied = await client.post("/api/v1/chat/completions", json=chat, headers=ALICE)
    assert denied.status_code == 403 and denied.json()["error"]["code"] == "ACCESS_DENIED"

    # Grant chat only, as her default.
    grant = await client.post("/api/v1/models/fake-shared/access", headers=ADMIN,
                              json={"user_id": "alice", "permissions": ["chat"], "is_default": True})
    assert grant.status_code == 201
    listed = (await client.get("/api/v1/models", headers=ALICE)).json()
    assert [m["id"] for m in listed] == ["fake-shared"]
    assert "connection" not in listed[0] and "pricing" not in listed[0]

    reply = await client.post("/api/v1/chat/completions", json=chat, headers=ALICE)
    assert reply.status_code == 200
    assert reply.json()["content"] == "Hello World" and reply.headers["x-request-id"].startswith("req_")
    # The default model is used when none is given.
    default_reply = await client.post("/api/v1/chat/completions", headers=ALICE,
                                      json={"messages": [{"role": "user", "content": "Hi"}]})
    assert default_reply.json()["model"] == "fake-shared"

    # Streaming needs the stream permission.
    stream_req = {**chat, "stream": True}
    assert (await client.post("/api/v1/chat/completions", json=stream_req, headers=ALICE)).status_code == 403
    await client.post("/api/v1/models/fake-shared/access", headers=ADMIN,
                      json={"user_id": "alice", "permissions": ["chat", "stream"]})
    streamed = await client.post("/api/v1/chat/completions", json=stream_req, headers=ALICE)
    assert streamed.headers["content-type"].startswith("text/event-stream")
    events = sse_events(streamed.text)
    assert [e for e, _ in events] == ["message_start", "content_delta", "content_delta", "message_end"]
    assert events[-1][1]["finish_reason"] == "stop"

    # Bob may not read Alice's model list, the model, or use it.
    assert (await client.get("/api/v1/users/alice/models", headers=BOB)).status_code == 403
    assert (await client.get("/api/v1/models/fake-shared", headers=BOB)).status_code == 404
    assert (await client.post("/api/v1/chat/completions", json=chat, headers=BOB)).status_code == 403
    assert len((await client.get("/api/v1/users/alice/models", headers=ADMIN)).json()) == 1

    # Shared models can be granted to several users.
    await client.post("/api/v1/models/fake-shared/access", headers=ADMIN, json={"user_id": "bob"})
    assert (await client.post("/api/v1/chat/completions", json=chat, headers=BOB)).status_code == 200

    # Connectivity test records health.
    tested = await client.post("/api/v1/models/fake-shared/test", headers=ADMIN)
    assert tested.json()["status"] == "healthy"
    details = (await client.get("/api/v1/models/fake-shared", headers=ADMIN)).json()
    assert details["health"]["status"] == "healthy" and details["last_successful_health_check_at"]

    # Revoke, then deactivate, then delete.
    assert (await client.delete("/api/v1/models/fake-shared/access/bob", headers=ADMIN)).status_code == 204
    assert (await client.post("/api/v1/chat/completions", json=chat, headers=BOB)).status_code == 403
    inactive = {k: v for k, v in model.items() if k != "id"} | {"is_active": False}
    assert (await client.put("/api/v1/models/fake-shared", json=inactive, headers=ADMIN)).status_code == 200
    assert (await client.post("/api/v1/chat/completions", json=chat, headers=ALICE)).status_code == 404
    assert (await client.delete("/api/v1/models/fake-shared", headers=ADMIN)).status_code == 204
    assert (await client.get("/api/v1/users/alice/models", headers=ALICE)).json() == []


async def test_private_models_stay_private(client):
    private = {"id": "fake-private", "name": "Alice Private", "provider": "fake", "model_id": "fake-1",
               "visibility": "private", "owner_id": "alice"}
    assert (await client.post("/api/v1/models", json=private, headers=ADMIN)).status_code == 201
    refused = await client.post("/api/v1/models/fake-private/access", headers=ADMIN, json={"user_id": "bob"})
    assert refused.status_code == 400
    assert (await client.post("/api/v1/models/fake-private/access", headers=ADMIN, json={"user_id": "alice"})).status_code == 201
    chat = {"model": "fake-private", "messages": [{"role": "user", "content": "Hi"}]}
    assert (await client.post("/api/v1/chat/completions", json=chat, headers=ALICE)).status_code == 200
    assert (await client.post("/api/v1/chat/completions", json=chat, headers=BOB)).status_code == 403


async def test_unhealthy_provider_and_secret_rejection(client):
    broken = {"id": "fake-broken", "name": "Broken", "provider": "fake", "model_id": "x",
              "connection": {"healthy": False, "fail_after_chunks": 0}}
    assert (await client.post("/api/v1/models", json=broken, headers=ADMIN)).status_code == 201
    result = (await client.post("/api/v1/models/fake-broken/test", headers=ADMIN)).json()
    assert result["status"] == "unhealthy" and result["error"]["code"] == "PROVIDER_UNAVAILABLE"

    failing = await client.post("/api/v1/chat/completions", headers=ADMIN,
                                json={"model": "fake-broken", "messages": [{"role": "user", "content": "Hi"}]})
    assert failing.status_code == 503
    assert failing.json() == {"error": {"code": "PROVIDER_UNAVAILABLE", "message": "The model provider is unavailable."}}

    leaky = {**broken, "id": "leaky", "name": "Leaky", "connection": {"api_key": "sk-live-123"}}
    response = await client.post("/api/v1/models", json=leaky, headers=ADMIN)
    assert response.status_code == 422 and "sk-live-123" not in response.text


async def test_cancel_unknown_stream(client):
    response = await client.post("/api/v1/chat/completions/req_missing/cancel", headers=ALICE)
    assert response.status_code == 404


async def test_admin_lists_grants_and_providers(client):
    model = {"id": "fake-grants", "name": "Fake Grants", "provider": "fake", "model_id": "fake-1", "connection": {}}
    assert (await client.post("/api/v1/models", json=model, headers=ADMIN)).status_code == 201
    await client.post("/api/v1/models/fake-grants/access", json={"user_id": "alice"}, headers=ADMIN)

    assert (await client.get("/api/v1/models/fake-grants/access", headers=ALICE)).status_code == 403
    grants = (await client.get("/api/v1/models/fake-grants/access", headers=ADMIN)).json()
    assert [g["user_id"] for g in grants] == ["alice"]
    assert (await client.get("/api/v1/models/nope/access", headers=ADMIN)).status_code == 404

    assert (await client.get("/api/v1/providers", headers=ALICE)).status_code == 403
    body = (await client.get("/api/v1/providers", headers=ADMIN)).json()
    assert {"ollama", "vllm", "bedrock", "anthropic"} <= {p["provider"] for p in body["providers"]}
    assert all("name" in v and "configured" in v and len(v) == 2 for v in body["credentials"]["env_vars"])
    assert isinstance(body["credentials"]["aws_credential_chain"], bool)


async def test_revoke_all_access_for_a_user(client):
    model = {"id": "fake-revoke", "name": "Fake Revoke", "provider": "fake", "model_id": "fake-1", "connection": {}, "is_active": False}
    await client.post("/api/v1/models", json=model, headers=ADMIN)
    await client.post("/api/v1/models/fake-revoke/access", json={"user_id": "carol"}, headers=ADMIN)
    assert (await client.delete("/api/v1/users/carol/access", headers=ALICE)).status_code == 403
    assert (await client.delete("/api/v1/users/carol/access", headers=ADMIN)).status_code == 204
    assert (await client.get("/api/v1/models/fake-revoke/access", headers=ADMIN)).json() == []

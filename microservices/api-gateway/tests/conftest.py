import json
import os
import tempfile

SECRET = "test-secret-that-is-at-least-32-characters-long"
_config = {
    "auth": {"jwt_secret": SECRET},
    "access": {"default_model_ids": ["m1", "m2"]},
    "rate_limit": {"login_max_failures": 3, "login_window_seconds": 60},
}
_path = os.path.join(tempfile.mkdtemp(), "config.test.json")
with open(_path, "w") as f:
    json.dump(_config, f)
os.environ["API_GATEWAY_CONFIG_PATH"] = _path

import asyncio  # noqa: E402

import httpx2  # noqa: E402
import pytest  # noqa: E402
from fastapi import FastAPI, HTTPException, Request  # noqa: E402
from fastapi.responses import JSONResponse, StreamingResponse  # noqa: E402

from app.api.dependencies import get_login_limiter  # noqa: E402
from app.clients.upstream import Upstreams  # noqa: E402
from app.main import create_app  # noqa: E402

ALICE = {
    "id": "u1", "email": "alice@example.com", "username": "alice", "full_name": None,
    "is_active": True, "role": "user", "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z",
}
ADMIN = {**ALICE, "id": "a1", "email": "root@example.com", "username": "root", "role": "admin"}
PASSWORDS = {"alice@example.com": "correct-horse", "root@example.com": "admin-password"}


def make_users_app(db: dict[str, dict]) -> FastAPI:
    app = FastAPI()

    @app.post("/users/authenticate")
    async def authenticate(body: dict):
        user = next((u for u in db.values() if u["email"] == body["email"]), None)
        if not user or not user["is_active"] or PASSWORDS.get(user["email"]) != body["password"]:
            raise HTTPException(401, "Invalid email or password")
        return user

    @app.post("/users", status_code=201)
    async def create(body: dict):
        user = {**ALICE, "id": f"u{len(db) + 1}", "email": body["email"], "username": body["username"], "role": "user"}
        db[user["id"]] = user
        app.state.last_create = body
        return user

    @app.get("/users/{uid}")
    async def get(uid: str):
        if uid not in db:
            raise HTTPException(404, "User not found")
        return db[uid]

    @app.patch("/users/{uid}")
    async def patch(uid: str, body: dict):
        if uid not in db:
            raise HTTPException(404, "User not found")
        db[uid].update(body)
        return db[uid]

    @app.delete("/users/{uid}", status_code=204)
    async def delete(uid: str):
        db.pop(uid, None)

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    return app


def make_models_app() -> FastAPI:
    app = FastAPI()
    app.state.seen = []
    app.state.cancelled = asyncio.Event()

    @app.api_route("/api/v1/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
    async def anything(path: str, request: Request):
        app.state.seen.append(
            {"method": request.method, "path": request.url.path, "query": request.url.query,
             "headers": dict(request.headers), "body": await request.body()}
        )
        if path == "chat/completions" and b'"stream": true' in app.state.seen[-1]["body"]:
            async def events():
                for word in ("Hel", "lo"):
                    yield f'event: content_delta\ndata: {{"content":"{word}"}}\n\n'.encode()
                yield b"event: message_end\ndata: {}\n\n"
            return StreamingResponse(events(), media_type="text/event-stream", headers={"X-Request-ID": "req_1"})
        if path == "models/boom":
            return JSONResponse({"error": {"code": "MODEL_NOT_FOUND", "message": "Model not found."}}, status_code=404)
        return {"ok": True, "path": path}

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    return app


def make_admin_app() -> FastAPI:
    app = FastAPI()

    @app.api_route("/api/v1/admin/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
    async def anything(path: str, request: Request):
        return {"path": path, "auth": request.headers.get("authorization", "")[:7]}

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    return app


def make_conversations_app() -> FastAPI:
    app = FastAPI()

    @app.api_route("/api/v1/conversations/{path:path}", methods=["GET", "PUT", "DELETE"])
    @app.api_route("/api/v1/conversations", methods=["GET", "DELETE"])
    async def anything(request: Request, path: str = ""):
        return {"path": request.url.path, "method": request.method, "auth": request.headers.get("authorization", "")[:7]}

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    return app


@pytest.fixture
def users_db():
    return {"u1": dict(ALICE), "a1": dict(ADMIN)}


@pytest.fixture
def models_app():
    return make_models_app()


@pytest.fixture
async def client(users_db, models_app):
    get_login_limiter.cache_clear()
    app = create_app()
    upstreams = Upstreams(
        users=httpx2.AsyncClient(transport=httpx2.ASGITransport(app=make_users_app(users_db)), base_url="http://users"),
        models=httpx2.AsyncClient(transport=httpx2.ASGITransport(app=models_app), base_url="http://models"),
        admin=httpx2.AsyncClient(transport=httpx2.ASGITransport(app=make_admin_app()), base_url="http://admin"),
        conversations=httpx2.AsyncClient(transport=httpx2.ASGITransport(app=make_conversations_app()), base_url="http://conv"),
    )
    app.state.upstreams = upstreams  # lifespan is not run by ASGITransport
    async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://gateway") as c:
        yield c
    await upstreams.close()


async def login(client, email="alice@example.com"):
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORDS[email]})
    assert r.status_code == 200, r.text
    return r.json()


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}

import json
import os
import tempfile
from datetime import UTC, datetime, timedelta

SECRET = "test-secret-that-is-at-least-32-characters-long"
_path = os.path.join(tempfile.mkdtemp(), "config.test.json")
with open(_path, "w") as f:
    json.dump({"auth": {"jwt_secret": SECRET}}, f)
os.environ["ADMIN_CONFIG_PATH"] = _path

import httpx2  # noqa: E402
import jwt  # noqa: E402
import pytest  # noqa: E402
from fastapi import FastAPI, HTTPException, Request  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402

from app.clients.upstream import Upstreams  # noqa: E402
from app.main import create_app  # noqa: E402


def token(user_id: str, admin: bool, type_: str = "access") -> dict:
    now = datetime.now(UTC)
    claims = {"sub": user_id, "type": type_, "role": ["admin"] if admin else ["user"], "exp": now + timedelta(minutes=5)}
    return {"Authorization": f"Bearer {jwt.encode(claims, SECRET, algorithm='HS256')}"}


ADMIN = token("a1", True)
USER = token("u1", False)

PROVIDERS = {
    "providers": [
        {"provider": "ollama", "connection_schema": {"properties": {"base_url": {"anyOf": [{"type": "string", "format": "uri"}, {"type": "null"}], "title": "Base Url", "default": "http://localhost:11434/"}}}},
        {"provider": "anthropic", "connection_schema": {"properties": {"base_url": {"anyOf": [{"type": "string"}, {"type": "null"}], "default": None}}}},
        {"provider": "bedrock", "connection_schema": {"required": ["region"], "properties": {"region": {"type": "string", "title": "Region", "pattern": "^[a-z]"}, "profile": {"type": "string"}}}},
    ],
    "credentials": {"env_vars": [{"name": "ANTHROPIC_API_KEY", "configured": True}, {"name": "VLLM_API_KEY", "configured": False}], "aws_credential_chain": False},
}


def make_users_app(db: dict) -> FastAPI:
    app = FastAPI()
    app.state.calls = []

    @app.get("/users")
    async def list_users(search: str | None = None, role: str | None = None, is_active: bool | None = None, skip: int = 0, limit: int = 20):
        items = [u for u in db.values()
                 if (role is None or u["role"] == role) and (is_active is None or u["is_active"] == is_active)]
        return {"items": items[skip: skip + limit], "total": len(items)}

    @app.post("/users", status_code=201)
    async def create(body: dict):
        user = {"id": f"u{len(db) + 10}", "role": "user", "is_active": True, **{k: v for k, v in body.items() if k != "password"}}
        db[user["id"]] = user
        return user

    @app.get("/users/{uid}")
    async def get(uid: str):
        if uid not in db:
            raise HTTPException(404, "User not found")
        return db[uid]

    @app.patch("/users/{uid}")
    async def patch(uid: str, body: dict):
        app.state.calls.append(("PATCH", uid, body))
        db[uid].update(body)
        return db[uid]

    @app.delete("/users/{uid}", status_code=204)
    async def delete(uid: str):
        if uid not in db:
            raise HTTPException(404, "User not found")
        del db[uid]

    return app


def make_models_app() -> FastAPI:
    app = FastAPI()
    app.state.calls = []
    models = [
        {"id": "m1", "provider": "ollama", "is_active": True, "health": {"status": "healthy"}},
        {"id": "m2", "provider": "anthropic", "is_active": False, "health": {"status": "unknown"}},
    ]

    def admin_only(request: Request):
        if request.headers.get("authorization", "") == "":
            raise HTTPException(401)

    @app.get("/api/v1/providers")
    async def providers(request: Request):
        admin_only(request)
        return PROVIDERS

    @app.get("/api/v1/models")
    async def list_models():
        return models

    @app.post("/api/v1/models", status_code=201)
    async def create_model(request: Request):
        app.state.calls.append(("POST", "", await request.json(), request.headers.get("authorization")))
        return {"id": "new"}

    @app.api_route("/api/v1/models/{path:path}", methods=["POST", "PUT", "DELETE", "GET"])
    async def model_calls(path: str, request: Request):
        body = await request.body()
        app.state.calls.append((request.method, path, json.loads(body) if body else None, request.headers.get("authorization")))
        if path == "missing":
            return JSONResponse({"error": {"code": "MODEL_NOT_FOUND", "message": "Model not found."}}, status_code=404)
        if request.method == "DELETE":
            return JSONResponse(None, status_code=204)
        return {"id": path.split("/")[0], "ok": True}

    @app.delete("/api/v1/users/{uid}/access", status_code=204)
    async def revoke_all(uid: str, request: Request):
        app.state.calls.append(("DELETE", f"users/{uid}/access", None, request.headers.get("authorization")))

    @app.get("/api/v1/users/{uid}/models")
    async def user_models(uid: str):
        return [{"id": "m1"}]

    return app


@pytest.fixture
def users_db():
    return {
        "a1": {"id": "a1", "role": "admin", "is_active": True},
        "u1": {"id": "u1", "role": "user", "is_active": True},
        "u2": {"id": "u2", "role": "user", "is_active": False},
    }


@pytest.fixture
async def client(users_db):
    app = create_app()
    users_app, models_app = make_users_app(users_db), make_models_app()
    conv_app = FastAPI()
    conv_app.state.calls = []

    @conv_app.delete("/api/v1/conversations/by-user/{uid}", status_code=204)
    async def wipe(uid: str, request: Request):
        conv_app.state.calls.append((uid, request.headers.get("authorization", "")[:7]))

    upstreams = Upstreams(
        conversations=httpx2.AsyncClient(transport=httpx2.ASGITransport(app=conv_app), base_url="http://conv"),
        users=httpx2.AsyncClient(transport=httpx2.ASGITransport(app=users_app), base_url="http://users"),
        models=httpx2.AsyncClient(transport=httpx2.ASGITransport(app=models_app), base_url="http://models"),
    )
    app.state.upstreams = upstreams
    async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://admin") as c:
        c.users_app, c.models_app, c.conv_app = users_app, models_app, conv_app
        yield c
    await upstreams.close()

import jwt

from tests.conftest import SECRET, bearer, login


async def test_login_issues_tokens_orchestration_can_verify(client):
    body = await login(client)
    claims = jwt.decode(body["access_token"], SECRET, algorithms=["HS256"], options={"require": ["sub", "exp"]})
    assert claims["sub"] == "u1" and claims["role"] == ["user"]
    assert body["user"]["email"] == "alice@example.com"
    admin = jwt.decode((await login(client, "root@example.com"))["access_token"], SECRET, algorithms=["HS256"])
    assert admin["role"] == ["admin"]


async def test_login_failure_is_generic_and_rate_limited(client):
    for _ in range(3):
        r = await client.post("/api/v1/auth/login", json={"email": "alice@example.com", "password": "nope"})
        assert r.status_code == 401
        assert r.json()["error"] == {"code": "AUTHENTICATION_FAILED", "message": "Invalid email or password."}
    r = await client.post("/api/v1/auth/login", json={"email": "alice@example.com", "password": "correct-horse"})
    assert r.status_code == 429 and "retry-after" in r.headers


async def test_validation_errors_do_not_echo_password(client):
    r = await client.post("/api/v1/auth/register", json={"email": "bad", "username": "x", "password": "secret-pw"})
    assert r.status_code == 422
    assert "secret-pw" not in r.text


async def test_register_cannot_set_role(client):
    r = await client.post(
        "/api/v1/auth/register",
        json={"email": "new@example.com", "username": "newbie", "password": "long-enough-pw", "role": "admin"},
    )
    assert r.status_code == 422
    r = await client.post(
        "/api/v1/auth/register", json={"email": "new@example.com", "username": "newbie", "password": "long-enough-pw"}
    )
    assert r.status_code == 201 and r.json()["role"] == "user"


async def test_register_grants_default_models(client, models_app):
    r = await client.post(
        "/api/v1/auth/register", json={"email": "new@example.com", "username": "newbie", "password": "long-enough-pw"}
    )
    grants = [c for c in models_app.state.seen if c["path"].endswith("/access")]
    assert [g["path"] for g in grants] == ["/api/v1/models/m1/access", "/api/v1/models/m2/access"]
    assert b'"is_default":true' in grants[0]["body"].replace(b" ", b"") and b'"is_default":false' in grants[1]["body"].replace(b" ", b"")
    assert f'"user_id":"{r.json()["id"]}"' in grants[0]["body"].decode().replace(" ", "")
    token = grants[0]["headers"]["authorization"].removeprefix("Bearer ")
    assert jwt.decode(token, SECRET, algorithms=["HS256"])["role"] == ["admin"]


async def test_refresh_flow_and_token_type_separation(client, users_db):
    body = await login(client)
    # A refresh token is not an access token, and vice versa.
    assert (await client.get("/api/v1/auth/me", headers=bearer(body["refresh_token"]))).status_code == 401
    assert (await client.post("/api/v1/auth/refresh", json={"refresh_token": body["access_token"]})).status_code == 401
    # Downstream services only know the access secret, so they reject a refresh token too.
    try:
        jwt.decode(body["refresh_token"], SECRET, algorithms=["HS256"])
        raise AssertionError("refresh token verified with the access secret")
    except jwt.InvalidSignatureError:
        pass

    r = await client.post("/api/v1/auth/refresh", json={"refresh_token": body["refresh_token"]})
    assert r.status_code == 200
    assert (await client.get("/api/v1/auth/me", headers=bearer(r.json()["access_token"]))).json()["id"] == "u1"

    users_db["u1"]["is_active"] = False
    r = await client.post("/api/v1/auth/refresh", json={"refresh_token": body["refresh_token"]})
    assert r.status_code == 401


async def test_protected_routes_need_a_valid_token(client):
    assert (await client.get("/api/v1/users/u1")).status_code == 401
    assert (await client.get("/api/v1/models")).status_code == 401
    assert (await client.get("/api/v1/models", headers=bearer("garbage"))).status_code == 401
    forged = jwt.encode({"sub": "u1", "type": "access", "exp": 9999999999}, "x" * 40, algorithm="HS256")
    assert (await client.get("/api/v1/models", headers=bearer(forged))).status_code == 401


async def test_users_self_or_admin(client):
    alice = (await login(client))["access_token"]
    admin = (await login(client, "root@example.com"))["access_token"]
    assert (await client.get("/api/v1/users/u1", headers=bearer(alice))).status_code == 200
    assert (await client.get("/api/v1/users/a1", headers=bearer(alice))).status_code == 403
    assert (await client.get("/api/v1/users/u1", headers=bearer(admin))).status_code == 200
    assert (await client.get("/api/v1/users/nope", headers=bearer(admin))).json()["error"]["code"] == "NOT_FOUND"


async def test_privilege_fields_are_admin_only(client, users_db):
    alice = (await login(client))["access_token"]
    admin = (await login(client, "root@example.com"))["access_token"]
    r = await client.patch("/api/v1/users/u1", json={"role": "admin"}, headers=bearer(alice))
    assert r.status_code == 403 and users_db["u1"]["role"] == "user"
    r = await client.patch("/api/v1/users/u1", json={"full_name": "Alice A"}, headers=bearer(alice))
    assert r.status_code == 200 and users_db["u1"]["full_name"] == "Alice A"
    r = await client.patch("/api/v1/users/u1", json={"role": "admin"}, headers=bearer(admin))
    assert r.status_code == 200 and users_db["u1"]["role"] == "admin"
    assert (await client.patch("/api/v1/users/u1", json={"bogus": 1}, headers=bearer(admin))).status_code == 422


async def test_models_read_open_write_admin_only(client, models_app):
    alice = (await login(client))["access_token"]
    admin = (await login(client, "root@example.com"))["access_token"]
    assert (await client.get("/api/v1/models", headers=bearer(alice))).status_code == 200
    assert (await client.post("/api/v1/models", json={}, headers=bearer(alice))).status_code == 403
    assert (await client.post("/api/v1/models/m1/access", json={}, headers=bearer(alice))).status_code == 403
    assert (await client.delete("/api/v1/models/m1", headers=bearer(alice))).status_code == 403
    assert models_app.state.seen[-1]["method"] == "GET"  # blocked calls never reached the service
    assert (await client.post("/api/v1/models", json={"id": "x"}, headers=bearer(admin))).status_code == 200


async def test_user_models_route_checks_ownership(client, models_app):
    alice = (await login(client))["access_token"]
    assert (await client.get("/api/v1/users/a1/models", headers=bearer(alice))).status_code == 403
    r = await client.get("/api/v1/users/u1/models", headers=bearer(alice))
    assert r.status_code == 200 and models_app.state.seen[-1]["path"] == "/api/v1/users/u1/models"


async def test_proxy_forwards_token_query_and_upstream_errors(client, models_app):
    alice = (await login(client))["access_token"]
    r = await client.get("/api/v1/models/boom?x=1", headers={**bearer(alice), "Cookie": "s=1", "X-Evil": "1"})
    assert r.status_code == 404 and r.json()["error"]["code"] == "MODEL_NOT_FOUND"
    seen = models_app.state.seen[-1]
    assert seen["query"] == "x=1" and seen["headers"]["authorization"] == f"Bearer {alice}"
    assert "cookie" not in seen["headers"] and "x-evil" not in seen["headers"]


async def test_chat_stream_is_relayed(client):
    alice = (await login(client))["access_token"]
    chunks = []
    async with client.stream(
        "POST", "/api/v1/chat/completions", content='{"model": "m", "stream": true}',
        headers={**bearer(alice), "Content-Type": "application/json"},
    ) as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream") and r.headers["x-request-id"] == "req_1"
        async for chunk in r.aiter_text():
            chunks.append(chunk)
    text = "".join(chunks)
    assert 'data: {"content":"Hel"}' in text and "event: message_end" in text


async def test_unknown_and_traversal_paths_are_not_forwarded(client, models_app):
    alice = (await login(client))["access_token"]
    assert (await client.get("/api/v1/secret", headers=bearer(alice))).status_code == 404
    assert (await client.post("/api/v1/chat/../models", headers=bearer(alice))).status_code == 403  # the client resolves ".." first; alice may not POST /models
    assert (await client.get("/api/v1/models/%2e%2e/x", headers=bearer(alice))).status_code in (403, 404)
    assert models_app.state.seen == []


async def test_oversized_body_rejected(client, models_app):
    alice = (await login(client))["access_token"]
    r = await client.post("/api/v1/chat/completions", content=b"x" * (2 * 1024 * 1024 + 1), headers=bearer(alice))
    assert r.status_code == 413 and models_app.state.seen == []


async def test_health(client):
    assert (await client.get("/health")).json() == {"status": "ok"}
    r = await client.get("/health/ready")
    assert r.status_code == 200 and r.json()["users"] == "ok"


async def test_admin_api_is_admin_only(client):
    alice = (await login(client))["access_token"]
    admin = (await login(client, "root@example.com"))["access_token"]
    assert (await client.get("/api/v1/admin/users")).status_code == 401
    assert (await client.get("/api/v1/admin/users", headers=bearer(alice))).status_code == 403
    assert (await client.delete("/api/v1/admin/users/u1", headers=bearer(alice))).status_code == 403
    r = await client.get("/api/v1/admin/users", headers=bearer(admin))
    assert r.status_code == 200 and r.json() == {"path": "users", "auth": "Bearer "}
    assert (await client.patch("/api/v1/admin/users/u1", json={}, headers=bearer(admin))).status_code == 200


async def test_conversations_are_forwarded_for_signed_in_users_only(client):
    assert (await client.get("/api/v1/conversations")).status_code == 401
    alice = (await login(client))["access_token"]
    r = await client.get("/api/v1/conversations", headers=bearer(alice))
    assert r.json() == {"path": "/api/v1/conversations", "method": "GET", "auth": "Bearer "}
    r = await client.put("/api/v1/conversations/chat_1", json={"title": "x"}, headers=bearer(alice))
    assert r.json()["path"] == "/api/v1/conversations/chat_1" and r.json()["method"] == "PUT"
    assert (await client.delete("/api/v1/conversations/chat_1", headers=bearer(alice))).status_code == 200
    # The internal admin route is not exposed through the gateway.
    assert (await client.delete("/api/v1/conversations/by-user/u1", headers=bearer(alice))).status_code in (404, 405)
    assert (await client.post("/api/v1/conversations", json={}, headers=bearer(alice))).status_code == 405

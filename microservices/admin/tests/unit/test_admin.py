import pytest

from tests.conftest import ADMIN, USER, token

BASE = "/api/v1/admin"
MODEL = {"name": "Local", "provider": "ollama", "model_id": "llama3:8b", "environment": "local",
         "connection": {"base_url": "http://localhost:11434"}}


@pytest.mark.parametrize("headers", [{}, USER, token("a1", True, "refresh")])
async def test_everything_needs_an_admin_access_token(client, headers):
    for path in ("/overview", "/users", "/models", "/providers"):
        assert (await client.get(BASE + path, headers=headers)).status_code in (401, 403)
    assert (await client.post(BASE + "/models", json=MODEL, headers=headers)).status_code in (401, 403)


async def test_overview(client):
    body = (await client.get(BASE + "/overview", headers=ADMIN)).json()
    assert body["users"] == {"total": 3, "active": 2, "inactive": 1, "admins": 1}
    assert body["models"]["total"] == 2 and body["models"]["active"] == 1
    assert body["models"]["health"] == {"healthy": 1, "unknown": 1}


async def test_provider_catalog_hides_secret_values_and_describes_forms(client):
    r = await client.get(BASE + "/providers", headers=ADMIN)
    providers = {p["id"]: p for p in r.json()["providers"]}
    assert providers["bedrock"]["credential"]["mode"] == "optional_env" and providers["bedrock"]["credential"]["env_vars"] == PROVIDERS_ENV
    assert providers["bedrock"]["connection_fields"][0] == {
        "name": "region", "label": "Region", "type": "string", "required": True, "default": None,
        "description": None, "pattern": "^[a-z]",
    }
    assert providers["ollama"]["connection_fields"][0]["type"] == "string"
    assert providers["anthropic"]["credential"]["env_vars"] == PROVIDERS_ENV
    assert "sk-" not in r.text


PROVIDERS_ENV = [{"name": "ANTHROPIC_API_KEY", "configured": True}, {"name": "VLLM_API_KEY", "configured": False}]


async def test_models_can_only_reference_allowed_env_vars(client):
    ok = {**MODEL, "provider": "anthropic", "model_id": "claude-opus-5-5", "connection": {},
          "credential_ref": {"type": "env", "name": "ANTHROPIC_API_KEY"}}
    assert (await client.post(BASE + "/models", json=ok, headers=ADMIN)).status_code == 201
    sent = client.models_app.state.calls[-1]
    assert sent[0] == "POST" and sent[2]["credential_ref"] == {"type": "env", "name": "ANTHROPIC_API_KEY"} and sent[3].startswith("Bearer ")

    other_var = {**ok, "credential_ref": {"type": "env", "name": "DATABASE_PASSWORD"}}
    r = await client.post(BASE + "/models", json=other_var, headers=ADMIN)
    assert r.status_code == 422 and "not an allowed environment variable" in r.json()["error"]["message"]

    # Secret-manager references and literal keys cannot be sent at all.
    for ref in ({"type": "aws_secrets_manager", "secret_id": "x"}, {"type": "env", "name": "ANTHROPIC_API_KEY", "value": "sk-ant-123"}):
        r = await client.post(BASE + "/models", json={**ok, "credential_ref": ref}, headers=ADMIN)
        assert r.status_code == 422 and "sk-ant-123" not in r.text
    r = await client.post(BASE + "/models", json={**ok, "api_key": "sk-ant-123"}, headers=ADMIN)
    assert r.status_code == 422 and "sk-ant-123" not in r.text


async def test_bedrock_credential_is_optional_and_allowlisted(client):
    bedrock = {**MODEL, "provider": "bedrock", "connection": {"region": "us-east-1"}}
    assert (await client.post(BASE + "/models", json=bedrock, headers=ADMIN)).status_code == 201
    r = await client.put(BASE + "/models/m9", json={**bedrock, "credential_ref": {"type": "env", "name": "NOT_ALLOWED"}}, headers=ADMIN)
    assert r.status_code == 422 and "not an allowed environment variable" in r.json()["error"]["message"]


async def test_unknown_provider_and_upstream_errors_are_reported(client):
    r = await client.post(BASE + "/models", json={**MODEL, "provider": "mystery"}, headers=ADMIN)
    assert r.status_code == 422 and "Unknown provider" in r.json()["error"]["message"]
    r = await client.get(BASE + "/models/missing", headers=ADMIN)
    assert r.status_code == 404 and r.json()["error"]["code"] == "MODEL_NOT_FOUND"


async def test_user_management_and_self_protection(client, users_db):
    r = await client.post(BASE + "/users", headers=ADMIN, json={
        "email": "new@example.com", "username": "newbie", "password": "long-enough-pw", "role": "admin"})
    assert r.status_code == 201 and r.json()["role"] == "admin" and "password" not in r.text

    assert (await client.patch(BASE + "/users/u1", json={"is_active": False}, headers=ADMIN)).status_code == 200
    assert users_db["u1"]["is_active"] is False
    assert (await client.patch(BASE + "/users/u1", json={"is_admin": True}, headers=ADMIN)).status_code == 422

    for call in (
        client.patch(BASE + "/users/a1", json={"is_active": False}, headers=ADMIN),
        client.patch(BASE + "/users/a1", json={"role": "user"}, headers=ADMIN),
        client.delete(BASE + "/users/a1", headers=ADMIN),
    ):
        assert (await call).status_code == 409
    assert users_db["a1"]["role"] == "admin"


async def test_delete_user_revokes_model_grants(client, users_db):
    assert (await client.delete(BASE + "/users/u2", headers=ADMIN)).status_code == 204
    assert "u2" not in users_db
    assert client.models_app.state.calls[-1][:2] == ("DELETE", "users/u2/access")
    assert client.conv_app.state.calls == [("u2", "Bearer ")]  # their saved chats are removed too
    assert (await client.delete(BASE + "/users/nope", headers=ADMIN)).status_code == 404


async def test_grant_and_list_access(client):
    r = await client.put(BASE + "/users/u1/models/m1", json={"is_default": True}, headers=ADMIN)
    assert r.status_code == 200
    method, path, body, _ = client.models_app.state.calls[-1]
    assert (method, path) == ("POST", "m1/access") and body == {"user_id": "u1", "permissions": ["chat", "stream"], "is_default": True}
    assert (await client.put(BASE + "/users/ghost/models/m1", json={}, headers=ADMIN)).status_code == 404
    assert (await client.get(BASE + "/users/u1/models", headers=ADMIN)).json() == [{"id": "m1"}]

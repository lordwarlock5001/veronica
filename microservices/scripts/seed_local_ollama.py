"""Register a local Ollama model in model-orchestration, through the API gateway.

    GATEWAY_ADMIN_EMAIL=you@example.com GATEWAY_ADMIN_PASSWORD=... \
        python scripts/seed_local_ollama.py --model-id llama3:8b

Needs an admin account (see users/scripts/set_role.py). Safe to re-run: an existing
configuration with the same id is replaced. New sign-ups get access automatically through the
gateway's access.default_model_ids; use --grant for users that existed before.
Uses only the standard library."""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request


def call(base: str, method: str, path: str, body=None, token: str | None = None):
    request = urllib.request.Request(
        base + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read() or "null")
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read() or "null")


parser = argparse.ArgumentParser()
parser.add_argument("--gateway", default="http://127.0.0.1:8000")
parser.add_argument("--id", default="ollama-local", help="model configuration id (must match access.default_model_ids)")
parser.add_argument("--name", default=None)
parser.add_argument("--model-id", required=True, help="model name in Ollama, e.g. llama3:8b")
parser.add_argument("--ollama-url", default="http://localhost:11434")
parser.add_argument("--grant", action="append", default=[], metavar="USER_ID", help="also grant this existing user")
args = parser.parse_args()

email, password = os.getenv("GATEWAY_ADMIN_EMAIL"), os.getenv("GATEWAY_ADMIN_PASSWORD")
if not email or not password:
    sys.exit("Set GATEWAY_ADMIN_EMAIL and GATEWAY_ADMIN_PASSWORD.")

status, body = call(args.gateway, "POST", "/api/v1/auth/login", {"email": email, "password": password})
if status != 200:
    sys.exit(f"Login failed ({status}): {body}")
token = body["access_token"]
if body["user"].get("role") != "admin":
    sys.exit("That account is not an admin.")

config = {
    "name": args.name or f"Ollama {args.model_id}",
    "provider": "ollama",
    "model_id": args.model_id,
    "environment": "local",
    "connection": {"base_url": args.ollama_url},
    "parameters": {"temperature": 0.7, "top_p": 0.9, "context_window": 8192},
    "capabilities": {"streaming": True},
}
status, body = call(args.gateway, "POST", "/api/v1/models", {"id": args.id, **config}, token)
if status == 409:
    status, body = call(args.gateway, "PUT", f"/api/v1/models/{args.id}", config, token)
print("model:", status, body.get("id") if isinstance(body, dict) else body)

status, body = call(args.gateway, "POST", f"/api/v1/models/{args.id}/test", None, token)
print("health:", status, body)

for user_id in args.grant:
    status, _ = call(
        args.gateway, "POST", f"/api/v1/models/{args.id}/access",
        {"user_id": user_id, "permissions": ["chat", "stream"], "is_default": True}, token,
    )
    print("grant", user_id, status)

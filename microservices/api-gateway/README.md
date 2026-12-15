# API gateway

The single entry point for the web UI. It handles login, JWT authentication and authorization, and routes requests to the **users** and **model-orchestration** services. The other services should not be reachable from outside; only the gateway is exposed.

```text
web UI ──> api-gateway :8000 ──> users               :8001   (login checks, accounts)
                          ├────> model-orchestration :8002   (models, access, chat SSE)
                          ├────> admin               :8003   (admin panel API, admins only)
                          └────> conversations       :8004   (each user's saved chats)
```

## Setup

```bash
cd microservices/api-gateway
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp config.example.json config.json   # set auth.jwt_secret and the service URLs
python -m app.main                   # http://127.0.0.1:8000, docs at /docs
pytest                               # no external services needed
```

`config.json` is gitignored. Set `API_GATEWAY_CONFIG_PATH` to load it from elsewhere. Docker: `docker run -p 8000:8000 -v "$(pwd)/config.json:/config/config.json:ro" veronica-api-gateway`.

**`auth.jwt_secret`, `issuer`, `audience`, `role_claim` and `admin_role` must match model-orchestration's `auth` block**, because it re-verifies the access token the gateway forwards.

`access.default_model_ids` lists model configuration ids that every new account is granted at registration (the first becomes the default). Register the local Ollama model with `python ../scripts/seed_local_ollama.py --model-id <name from ollama list>` (needs an admin account); use `--grant USER_ID` for accounts created before that.

The first admin: register normally, then run `python scripts/set_role.py you@example.com admin` in `microservices/users`.

## Authentication

- `POST /api/v1/auth/login` returns an **access token** (default 30 min) and a **refresh token** (default 7 days). Send the access token as `Authorization: Bearer <token>`.
- Access tokens carry `sub` (user id), `role` (`["admin"]` or `["user"]`), `type: "access"`, `exp`. Their shape is what model-orchestration expects.
- Refresh tokens are signed with a key derived from the secret, so model-orchestration cannot accept one by mistake. `POST /api/v1/auth/refresh` re-reads the user, so a deactivated account or changed role takes effect at the next refresh.
- Tokens are stateless: there is no server-side logout or revocation. A stolen access token works until it expires. Keep the lifetime short, or add a denylist when you need revocation.
- Failed logins are limited per client IP and email (`rate_limit`), in memory per replica. A wrong email and a wrong password return the same error.

## Routes

| Method | Path | Who | Goes to |
| --- | --- | --- | --- |
| POST | `/api/v1/auth/register` | public | users (role is always `user`) |
| POST | `/api/v1/auth/login` | public | users `/users/authenticate` |
| POST | `/api/v1/auth/refresh` | refresh token | users |
| GET | `/api/v1/auth/me` | signed in | users |
| POST | `/api/v1/auth/password/forgot`, `/password/reset` | public | users |
| GET, PATCH, DELETE | `/api/v1/users/{id}` | self or admin | users. Only an admin may change `is_active` or `role` |
| GET | `/api/v1/users/{id}/models` | self or admin | model-orchestration |
| GET | `/api/v1/models`, `/api/v1/models/{id}` | signed in | model-orchestration (it filters to granted models) |
| POST, PUT, DELETE | `/api/v1/models/...` (register, replace, delete, `/test`, `/access`) | admin | model-orchestration |
| POST | `/api/v1/chat/completions`, `/completions/{id}/cancel` | signed in | model-orchestration (SSE is streamed through) |
| GET, DELETE / GET, PUT, DELETE `{id}` | `/api/v1/conversations`, `/api/v1/conversations/{id}` | signed in (own chats only) | conversations |
| any | `/api/v1/admin/...` | admin | admin service (users, models, providers) |
| GET | `/health`, `/health/ready` | none | liveness / both upstreams reachable |

Anything else returns 404 and is never forwarded. The gateway forwards only the `Authorization`, `Content-Type` and `Accept` headers, and caps request bodies at `app.max_body_bytes`.

Errors use `{"error": {"code", "message"}}`, the same shape as model-orchestration. Validation errors never echo submitted values (passwords).

## Notes

- The users service has no auth of its own, and `/users/authenticate` checks passwords. Keep it on a private network, reachable only from the gateway.
- Chat streaming works through the gateway unchanged. If you put nginx or a load balancer in front, turn off response buffering for `/api/v1/chat/`. Explicit stream cancel needs sticky routing when model-orchestration has several replicas.

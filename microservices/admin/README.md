# Admin service

The API behind the admin panel (`/admin` in the web UI). It manages **users**, **models** and **providers** by calling the users and model-orchestration services. It has no database of its own, and the web UI never calls it directly: the API gateway forwards `/api/v1/admin/*` to it, for admins only.

```text
web UI /admin ──> api-gateway :8000 ──(admin role)──> admin :8003 ──> users :8001
                                                                 └──> model-orchestration :8002
```

## Setup

```bash
cd microservices/admin
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp config.example.json config.json   # same auth.jwt_secret as the gateway
python -m app.main                   # http://127.0.0.1:8003, docs at /docs
pytest                               # no external services needed
```

Set `ADMIN_CONFIG_PATH` to load the config from elsewhere. Add `admin_url` to the gateway's `services` (default `http://127.0.0.1:8003`). Keep this service on a private network: it trusts the gateway's token, and it re-checks the admin role itself.

## API keys are not managed here

Provider API keys (Anthropic, vLLM, ...) are **environment variables of the model-orchestration server**. Nothing in this service, the admin UI or MongoDB ever holds a key:

- A model stores only a reference such as `{"type": "env", "name": "ANTHROPIC_API_KEY"}`.
- The form only offers the variables listed in model-orchestration's `credentials.allowed_env_vars`. It shows whether each one is set (true/false), never its value.
- Literal keys, `api_key` fields and `aws_secrets_manager` references are rejected here (422).
- **Bedrock** takes no per-model credential. It uses the AWS credentials of the model-orchestration server (an IAM role, or `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` in its environment).
- To add or rotate a key, set the variable in that server's environment and restart it. To allow a new variable name, add it to `allowed_env_vars`.

## Endpoints (all under `/api/v1/admin`, admin only)

| Method | Path | Description |
| --- | --- | --- |
| GET | `/overview` | User and model counts, model health |
| GET | `/providers` | Providers with connection fields and credential status (set / not set) |
| GET, POST | `/users` | List (`search`, `role`, `is_active`, `skip`, `limit`) and create (with role) |
| GET, PATCH, DELETE | `/users/{id}` | Read, update (`email`, `username`, `full_name`, `is_active`, `role`), delete (also removes their model grants) |
| GET | `/users/{id}/models` | Models a user can use |
| PUT, DELETE | `/users/{id}/models/{model_id}` | Grant (`permissions`, `is_default`) or revoke access |
| GET, POST | `/models` | List and register model configurations |
| GET, PUT, DELETE | `/models/{id}` | Read, replace, delete |
| POST | `/models/{id}/test` | Connectivity test |
| GET | `/models/{id}/access` | Who can use a model |

Safeguards: an admin cannot deactivate, demote or delete their own account (409), so the system is never left without one.

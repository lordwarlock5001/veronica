# Users microservice

FastAPI + MongoDB service for user operations: create, read, update, delete, and forgot/reset password.

## Setup

```bash
cd microservices/users
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp config.example.json config.json   # then fill in the MongoDB URI and credentials
python -m app.main                   # http://localhost:8001, docs at /docs
```

`config.json` is gitignored because it holds the database credentials. Set `USERS_CONFIG_PATH` to load a config file from somewhere else.

## Docker

The image is built on Debian (`python:3.12-slim-bookworm`) and runs as a non-root user. `config.json` is not copied into the image; mount it at runtime:

```bash
docker build -t veronica-users .
docker run -p 8001:8001 -v "$(pwd)/config.json:/config/config.json:ro" veronica-users
```

From inside the container, `localhost` is the container itself. To reach MongoDB on the host, set `mongodb.uri` to `mongodb://host.docker.internal:27017`.

## CI (Jenkinsfile)

`Jenkinsfile` runs these stages; the agent only needs Docker, because the scanners run as containers.

1. **Code scans (in parallel):** Bandit (Python SAST) and Trivy `fs` (dependency CVEs from `requirements.txt`, secrets, Dockerfile misconfigurations).
2. **Build image:** tagged with the short commit SHA and `latest`.
3. **Image CVE scan:** Trivy on the built image (Debian OS packages and Python libraries).
4. **Push (optional):** set `PUSH_IMAGE` and `REGISTRY`, and add a `docker-registry-creds` credential.

The build fails on HIGH/CRITICAL findings that have a fix available (turn this off with `FAIL_ON_CVE=false`). Full JSON reports are archived with each build under `reports/`.

## Config (`config.json`)

| Key | Meaning |
| --- | --- |
| `mongodb.uri` | MongoDB connection string |
| `mongodb.username` / `password` / `auth_source` | Database credentials (leave `username` empty for no auth) |
| `mongodb.database` | Database name. All Veronica services share one database, `veronica`, and keep prefixed collections: this service uses `veronica_users` and `veronica_password_resets` |
| `password_reset.token_ttl_minutes` | How long a reset token is valid |
| `password_reset.return_token_in_response` | Dev only: return the reset token from `/users/password/forgot`, since no email sender exists yet. Set to `false` in production. |

## Endpoints

| Method | Path | Description |
| --- | --- | --- |
| GET | `/users` | List with `search`, `role`, `is_active`, `skip`, `limit`; returns `{items, total}` (internal, for the admin service) |
| POST | `/users` | Create a user (409 if email or username is taken) |
| GET | `/users/{id}` | Get a user |
| PATCH | `/users/{id}` | Update `email`, `username`, `full_name`, `is_active`, `role` (`user` or `admin`) |
| DELETE | `/users/{id}` | Delete a user and their reset tokens |
| POST | `/users/authenticate` | Internal, for the API gateway: check email and password, return the user (401 on any failure) |
| POST | `/users/password/forgot` | Issue a reset token. Same response whether or not the email exists |
| POST | `/users/password/reset` | Set a new password with a token (single use, expires) |
| GET | `/health` | Liveness check, pings MongoDB |

Users have a `role` (`user` by default). Create the first admin with `python scripts/set_role.py you@example.com admin`. This service has no auth of its own: only the API gateway should be able to reach it.

## Layout

```
app/
  core/          singleton metaclass, config loader, MongoDB client, password hashing
  schemas/       Pydantic models
  repositories/  MongoDB queries
  services/      business logic
  routers/       HTTP endpoints
```

`Config` and `MongoDB` use `SingletonMeta`, so the process shares one config and one Mongo client.

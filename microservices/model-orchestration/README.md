# Model Orchestration Service

One API in front of four LLM providers: **Ollama**, **vLLM**, **AWS Bedrock** and **Anthropic**. Callers chat with a *model configuration id*. They never see which provider serves it, and every provider streams the same SSE events.

Model configurations and per-user access live in MongoDB. Secrets never do: a configuration stores only a *reference* to a secret.

## Setup

```bash
cd microservices/model-orchestration
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp config.example.json config.json   # fill in MongoDB and auth.jwt_secret
python -m app.main                   # http://127.0.0.1:8002, docs at /docs
```

`config.json` is gitignored. Set `MODEL_ORCHESTRATION_CONFIG_PATH` to load it from somewhere else.

To get a token for local testing, run `python scripts/dev_token.py admin_1 --admin` or `python scripts/dev_token.py user_001`.

### Docker

```bash
docker build -t veronica-model-orchestration .
docker run -p 8002:8002 -v "$(pwd)/config.json:/config/config.json:ro" \
  -e ANTHROPIC_API_KEY veronica-model-orchestration
```

## Configuration (`config.json`)

| Section | Key settings |
| --- | --- |
| `mongodb` | `uri`, `username`, `password`, `database`. Shared database `veronica`; this service uses the collections `veronica_models` (model configurations) and `veronica_model_access` (per-user grants) |
| `auth` | `jwt_secret` (32+ chars), `algorithms`, `issuer`, `audience`, `role_claim`, `admin_role` |
| `credentials` | `allowed_env_vars`: the only environment variables a model may reference; `secret_cache_ttl_seconds` |
| `inference` | `request_timeout_seconds` (non-streaming total), `stream_first_token_timeout_seconds`, `stream_idle_timeout_seconds`, `keepalive_interval_seconds`, `health_check_timeout_seconds`, `health_check_interval_seconds` (0 = no background checks) |
| `app` | `port`, `log_level`, `cors_origins` (add the web UI origin, e.g. `http://localhost:5173`) |

### Authentication

Every endpoint expects `Authorization: Bearer <JWT>`, signed with `auth.jwt_secret`. The token needs `sub` (the user id) and `exp`. A user is an admin when the `role` claim is, or contains, `admin`.

The API gateway (`../api-gateway`) issues these tokens at login and forwards them here. Its `auth` settings must match this block. The web UI should call the gateway, not this service.

### Credentials

A model configuration's `credential_ref` points at a secret:

```json
{"type": "env", "name": "ANTHROPIC_API_KEY"}
{"type": "aws_secrets_manager", "secret_id": "veronica/anthropic", "key": "api_key", "region": "us-east-1"}
```

- Environment variables must be listed in `credentials.allowed_env_vars`.
- Secrets Manager values are cached for `secret_cache_ttl_seconds`.
- A `connection` block containing anything secret-looking (keys named `*key*`, `*token*`, `*password*` and similar) is rejected.

## Registering models (admin)

`POST /api/v1/models`, one per provider:

```jsonc
// Ollama: local
{"id": "qwen-coder-local", "name": "Qwen Coder Local", "provider": "ollama", "model_id": "qwen2.5-coder:7b",
 "environment": "local", "connection": {"base_url": "http://localhost:11434"},
 "parameters": {"temperature": 0.7, "top_p": 0.9, "context_window": 8192}}

// vLLM: OpenAI-compatible root; credential_ref only if vLLM runs with --api-key
{"id": "qwen-coder-32b", "name": "Qwen Coder 32B", "provider": "vllm", "model_id": "Qwen/Qwen2.5-Coder-32B-Instruct",
 "environment": "prod", "connection": {"base_url": "http://10.0.1.20:8000/v1"},
 "credential_ref": {"type": "env", "name": "VLLM_API_KEY"},
 "parameters": {"temperature": 0.7, "max_tokens": 4096}}

// Bedrock: uses the AWS credential chain (IAM role in production); optional "profile"
{"id": "bedrock-claude", "name": "Claude on Bedrock", "provider": "bedrock",
 "model_id": "<a Bedrock model or inference profile id>", "environment": "prod",
 "connection": {"region": "us-east-1"}, "parameters": {"max_tokens": 4096}}

// Anthropic: credential_ref optional; without it the SDK reads ANTHROPIC_API_KEY
{"id": "claude-opus", "name": "Claude Opus 5.5", "provider": "anthropic", "model_id": "claude-opus-5-5",
 "environment": "prod", "credential_ref": {"type": "env", "name": "ANTHROPIC_API_KEY"},
 "parameters": {"max_tokens": 16000, "effort": "high"},
 "pricing": {"input_per_million_tokens": 4, "output_per_million_tokens": 20}}
```

Other fields:

| Field | Meaning |
| --- | --- |
| `capabilities` | `{streaming, tools, vision}` |
| `pricing` | Turns on cost estimates in the logs |
| `visibility` | `shared` (default) or `private` |
| `owner_id` | Required for `private`. A private model can only be granted to, and used by, its owner. |
| `is_active` | `false` hides the model from users and blocks chat |

### Provider notes

- **Ollama:** `max_tokens` maps to `num_predict` and `context_window` to `num_ctx`. Any other parameter (`top_k`, `seed`, ...) is passed through as an Ollama option.
- **vLLM:** `context_window` is ignored, because vLLM fixes it at server start.
- **Bedrock:** uses the Converse API, so it works with any Bedrock model. `max_tokens`, `temperature`, `top_p` and `stop` go into `inferenceConfig`; anything else goes into `additionalModelRequestFields`. The connectivity test sends a one-token request, because that is the only check that also proves model access is granted.
- **Anthropic:**
  - Current Claude models reject `temperature`, `top_p` and `top_k`, so the adapter drops them.
  - Use `effort` (`low` to `max`) to trade quality for speed and cost.
  - `max_tokens` defaults to 64000.
  - For Opus 5.5, Sonnet 5.5, Opus 5 and Fable 5.1/5.2, server-side refusal fallbacks (`fallbacks: "default"`) are on by default. A refused request is retried on a fallback model instead of just stopping. Set `"parameters": {"fallbacks": null}` to turn this off.

## API

| Method | Path | Who | Description |
| --- | --- | --- | --- |
| POST | `/api/v1/models` | admin | Register a configuration |
| GET | `/api/v1/models` | any | Admin: all configurations. User: models granted to them (no endpoints, credentials or pricing) |
| GET | `/api/v1/models/{id}` | any | Same split as above |
| PUT | `/api/v1/models/{id}` | admin | Replace a configuration |
| DELETE | `/api/v1/models/{id}` | admin | Delete a configuration and its grants |
| POST | `/api/v1/models/{id}/test` | admin | Connectivity test; records `health` and `last_successful_health_check_at` |
| GET | `/api/v1/models/{id}/access` | admin | List who has access |
| DELETE | `/api/v1/users/{id}/access` | admin | Remove all of a user's grants (account deleted) |
| GET | `/api/v1/providers` | admin | Provider connection schemas and which allowed credential env vars are set (names and true/false only) |
| POST | `/api/v1/models/{id}/access` | admin | Grant (or update) access: `{user_id, permissions: ["chat","stream"], is_default}` |
| GET | `/api/v1/users/{id}/models` | self or admin | Models the user can use |
| DELETE | `/api/v1/models/{id}/access/{user_id}` | admin | Revoke access |
| POST | `/api/v1/chat/completions` | granted users | Chat; `stream: true` for SSE |
| POST | `/api/v1/chat/completions/{request_id}/cancel` | stream owner | Cancel a running stream |
| GET | `/health` | none | Liveness plus a MongoDB ping |

### Chat

```json
POST /api/v1/chat/completions
{"model": "qwen-coder-local", "stream": true,
 "messages": [{"role": "system", "content": "You are a coding assistant."},
              {"role": "user", "content": "Explain Kubernetes deployments."}],
 "parameters": {"temperature": 0.2, "max_tokens": 1024}}
```

- Omit `model` to use the caller's default model.
- `parameters` accepts only `temperature`, `top_p`, `max_tokens` and `stop`. They override the configuration's defaults.
- Non-streaming replies return `{id, model, content, finish_reason, usage}`.

### Streaming (SSE)

```text
event: message_start
data: {"request_id":"req_…","model":"qwen-coder-local"}

event: content_delta
data: {"content":"Hello"}

event: message_end
data: {"finish_reason":"stop","usage":{"input_tokens":16,"output_tokens":15}}
```

- **How a stream ends:** every stream ends with `message_end` or `error` (`data: {"code":"…","message":"…"}`).
- **`finish_reason` values:** `stop`, `length`, `content_filter`, `cancelled` or `other`.
- **Keep-alives:** `: keep-alive` comment lines are sent while the model is thinking, so proxies keep the connection open.
- **Access checks:** access is checked before the stream starts, so `401`, `403` and `404` arrive as normal JSON errors.

**Cancellation:**
- Closing the connection, for example with `AbortController` in the browser, stops the provider request.
- To cancel explicitly, `POST …/completions/{request_id}/cancel`. The stream then ends with `finish_reason: "cancelled"`.
- Explicit cancel only works on the instance that is serving the stream. With several replicas, use sticky sessions or a shared channel.

**Timeouts:**
- No first token within `stream_first_token_timeout_seconds`, or a silence longer than `stream_idle_timeout_seconds`, ends the stream with `REQUEST_TIMEOUT`.
- A provider failure after text was already sent is reported as `STREAM_INTERRUPTED`.

### Errors

Every error has the shape `{"error": {"code", "message"}}`. Codes:

| Code | Meaning |
| --- | --- |
| `PROVIDER_UNAVAILABLE` | Provider down or overloaded (503) |
| `MODEL_NOT_FOUND` | Unknown, inactive or ungranted model (404); the provider does not know the model (502) |
| `INVALID_CONFIGURATION` | Bad request or configuration (400/422); duplicate configuration (409) |
| `AUTHENTICATION_FAILED` | Missing or bad token (401); provider rejected its credentials (502) |
| `ACCESS_DENIED` | No grant, missing permission, or not an admin (403) |
| `REQUEST_TIMEOUT` | Provider too slow (504) |
| `RATE_LIMIT_EXCEEDED` | Provider throttling (429) |
| `STREAM_INTERRUPTED` | Stream broke mid-answer |
| `INTERNAL_ERROR` | Anything else (500) |

Provider failures always return a generic message. The provider's own error text is only logged, never sent to clients, and validation errors never echo submitted values.

## Logging and metrics

Logs are JSON lines. Every chat request logs one `chat_completion` event with:
- `request_id`, `provider`, `model_id`
- `latency_ms`, `ttft_ms`, `generation_ms`
- `input_tokens`, `output_tokens`, `estimated_cost`
- `status` and `error_code`

Request headers and secrets are never logged.

## Design

```text
routes ──> AccessService (who may use what)
       ──> ChatService ──> ModelFactory (cache) ──> FactoryRegistry ──> <Provider>Factory.config()
                │                                                           └─> <Provider>Adapter
                └─> stream_guard (timeouts, cancel, keep-alive) ──> normalized SSE events
```

- **The abstract factory:** `factories/base.py` defines `BaseModelFactory` with `config()` and `chat()`.
  - `config()` validates the provider's `connection` block, resolves credentials and builds the client.
  - `chat()` returns a `ChatResult`, or an async iterator of `ProviderChunk` when streaming.
- **Factories and adapters:** the provider factories are in `factories/`. Each builds a provider adapter (`providers/`), which holds all wire-protocol and SDK code. Provider SDK objects never leave the adapter.
- **One code path for both modes:** non-streaming responses are built from the stream.
- **Caching:** `ModelFactory` caches one configured factory per model configuration, so connection pools are reused. A configuration update (a new `updated_at`) builds a fresh one.

### Adding a provider

1. Write an adapter in `providers/` that subclasses `ProviderAdapter` and implements `stream()` and `health_check()`.
2. Write a factory in `factories/` that subclasses `AdapterBackedFactory`, sets `provider` and `connection_schema`, and implements `config()`.
3. Register it in `factories/__init__.py`.

The chat API, the SSE contract and the frontend need no changes. `tests/fixtures/fake_provider.py` is a complete example in about 60 lines.

## Tests

```bash
pytest tests/unit                                             # no external services
MONGO_TEST_URI=mongodb://127.0.0.1:27017 pytest               # + API tests on a throwaway database
```

- **Unit tests:** each provider adapter runs against mocked transports (the real Anthropic SDK over a mock HTTP transport, and a fake boto3 client for Bedrock). They also cover factory selection, the SSE contract, timeouts, cancellation and client disconnects.
- **Integration tests:** cover the HTTP API and access control on a real MongoDB. If MongoDB isn't reachable, they are skipped.

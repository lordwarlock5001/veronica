# Review guide

How to review pull requests in this repository. `CLAUDE.md` describes the architecture; this file says what to look for.

## What to report

Report problems introduced or made worse by the pull request, in this order:

- **Blocker:** security holes, leaked secrets, data loss, one user reaching another user's data, broken login or chat streaming.
- **Should fix:** bugs, unhandled errors, broken contracts between services, changed behavior with no test.
- **Nit:** naming, style, small cleanups. At most 5, and skip them if there are blockers.

For each finding give the file and line, what goes wrong and with which input, and a suggested fix. Check the surrounding code before reporting; if you are not sure, say so. If there is nothing to report, say that in one line.

## Security rules (blockers)

- No keys, tokens, passwords or connection strings with credentials in code, docs, tests or example configs. `config.json` and `.env` are never committed.
- Provider API keys exist only as environment variables of `model-orchestration`. MongoDB, the admin API and the admin UI store the variable's name and show only whether it is set.
- The API gateway is the only exposed service. A new route needs an explicit auth and role check. Unknown paths return 404 and are never forwarded.
- Admin routes are enforced on the server. A check only in the web UI (`AdminRoute`) is not enough.
- `users` has no auth of its own. Flag anything that would expose it beyond the gateway.
- Every query in `conversations` is scoped by the user id from the token, never one from the request body or path. The only exception is the admin-only delete by user.
- Chat text, passwords, request headers and secrets are never logged.
- Errors sent to clients use `{"error": {"code", "message"}}`, with no provider error text and no echo of submitted values.

## Microservices (`microservices/`)

- The gateway's `auth` settings must stay compatible with those of the services that verify its tokens.
- Each service touches only its own `veronica_` collections.
- Keep the layering: routers, then services, then repositories.
- No blocking I/O inside `async` code.
- A new config key is added to `config.example.json` and the service README.
- A provider change keeps the SSE contract: every stream ends with `message_end` or `error`. Timeouts, cancel and client disconnect still work.
- Changes in behavior come with `pytest` tests that need no external services.

## Web UI (`web-ui/`)

- Only `services/apiClient.js` calls the backend.
- Streaming can be stopped with `AbortController`, and chats are saved only when no stream is active.
- No mock fallbacks and no artificial delays.
- Model output is never rendered as raw HTML.
- Colors and type sizes come from `styles/tokens.css`; class names are BEM-style.
- Plain JavaScript and CSS. Question any new dependency.

## VS Code extension (`vscode-extension/`)

Model output and MCP server results are untrusted input. Treat these as blockers:

- A file write, command or MCP tool call that runs without the approval or allow rule it needs.
- A way around the command deny list, protected files or the workspace-only path check (including symlinks, `..` and chained commands).
- Model output inserted into the webview as HTML.
- A token stored outside `SecretStorage`, or sent to the model or the log.

The extension has no runtime dependencies and no build step. Logic changes come with `npm test` tests.

## Do not report

These are known and intentional unless the pull request makes them worse:

- Tokens are stateless, with no server-side revocation.
- Login rate limiting is in memory, per replica.
- Saving a conversation is last-write-wins.
- `password_reset.return_token_in_response` exists for local development.
- Terraform, Ansible, Ollama and vLLM setup folders are not built yet.
- Fake secrets in tests and placeholders in `config.example.json`, as long as they are clearly not real.
- Formatting preferences. The repository has no lint config.

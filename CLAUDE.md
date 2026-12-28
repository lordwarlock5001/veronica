# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project status

Early development. The frontend (`web-ui/`), the microservices (`microservices/`) and the VS Code extension (`vscode-extension/`) exist. `terraform/` deploys the app to EKS for a single user (see `terraform/README.md`; no GPU or vLLM yet). The other infrastructure parts (Ansible, Ollama, vLLM, MCP) are still planned, as described in `README` (no file extension). There are no tests or lint config yet.

## Web UI (`web-ui/`)

React 19 + Vite + React Router, plain JavaScript and CSS (no TypeScript, no CSS framework). Run commands from `web-ui/`:

```bash
npm install
npm run dev      # http://localhost:5173
npm run build    # also the quickest way to catch import or syntax errors
```

Needs the microservices running (see `microservices/api-gateway/README.md`). Login, accounts and models come from the API gateway. Chats are saved on the server through `services/conversationService.js` (`ChatContext` loads them at login and saves a chat once its response finishes). `localStorage` (`veronica.*` keys) holds only the session tokens, the selected model and MCP servers.

Architecture:
- `context/ChatContext.jsx` owns the chat state and the streaming lifecycle: send, retry, stop (AbortController), and batching chunks per animation frame. Chats are saved only when no stream is active. `ChatProvider` is keyed by user id in `ProtectedRoute`, so its state resets when a different user logs in.
- `services/apiClient.js` is the only code that calls the backend: it attaches the JWT and refreshes it once on a 401. `services/chatService.js` streams `/api/v1/chat/completions` from the gateway (SSE events `content_delta`, `message_end`, `error`). There is no mock fallback. Keep the client free of artificial delays.
- The admin panel is at `/admin` (`pages/admin/`, `components/admin/`, `services/adminService.js`). Nothing in the chat app links to it, and `AdminRoute` sends non-admins back to `/`. The server enforces admin-only access regardless.
- Markdown goes through `react-markdown` + `remark-gfm`. Code blocks are rendered from the `pre` override in `MarkdownRenderer.jsx` using Prism-light. New languages must be registered in `services/syntaxLanguages.js`. Token colors live in `styles/markdown.css` (`useInlineStyles={false}`).
- Styling: the design tokens in `styles/tokens.css` define the palette and type scale, so use those variables rather than new hex values (brand palette #37353E / #44444E / #715A5A / #D3DAD9, dark mode only). There's one stylesheet per area, all imported from `styles/index.css`. Classes use BEM-style names (`block__element--modifier`).
- The model list comes from `GET /api/v1/models` (`services/modelService.js`). MCP servers and the welcome suggestions are still dummy data in `services/mockData.js`.

## Microservices (`microservices/`)

FastAPI services, each with its own `config.json` (gitignored), `Dockerfile` and README: `api-gateway` (:8000), `users` (:8001), `model-orchestration` (:8002), `admin` (:8003, the admin panel's API, reached only through the gateway), `conversations` (:8004, each user's saved chats). The gateway is the only service the UI talks to. It issues and verifies JWTs, applies role checks, and proxies to the others, so its `auth` settings must match model-orchestration's. Run `pytest` from a service directory (the gateway's tests need no external services).

MongoDB: one database, `veronica`, shared by the services, with prefixed collections: `veronica_users`, `veronica_password_resets` (users) and `veronica_models`, `veronica_model_access` (model-orchestration), `veronica_conversations` (conversations). Each service touches only its own collections.

Provider API keys live only in environment variables of the model-orchestration server. MongoDB, the admin API and the admin UI never hold or show a key; a model stores just the variable's name.

## VS Code extension (`vscode-extension/`)

A Claude Code / Copilot-style agent in the sidebar that uses Veronica models through the API gateway (the only backend it calls). Plain JavaScript, no dependencies, no build: open the folder and press F5. `npm test` (from that folder) runs the tests. The chat API has no native tool calling, so the model requests tools with `<tool name="...">` tags (`src/parser.js`) and `src/agent.js` runs the loop. Permission rules live in `src/permissions.js` (deny list wins, protected files, workspace-only paths) and writes and commands ask for approval in the chat. See its README.

## What Veronica is

A self-hosted LLM deployment and infrastructure automation platform for **coding-focused open-source LLMs**, with two deployment targets:

- **Local development**: Ollama runs models locally for experimentation and for validating integrations before production.
- **Production**: AWS GPU EC2 instances, provisioned with **Terraform**, configured with **Ansible**, and serving models with **vLLM**. Models are exposed through an inference API.

**MCP (Model Context Protocol)** sits on top of model serving, so deployed models can reach external tools and data (GitHub repos, docs, APIs, dev tooling).

Production flow: Terraform provisions the GPU EC2 instance → Ansible configures it and installs vLLM → vLLM serves the model → MCP servers connect it to external tools and data.

## Planned layout (from README)

- `terraform/`: reusable `modules/`, per-environment roots in `environments/{dev,prod}/`, and a top-level `main.tf`
- `ansible/`: `inventory/`, `playbooks/`, `roles/`, `ansible.cfg`
- `ollama/`: local inference setup docs
- `vllm/`: `Dockerfile` and docs for the production inference image
- `mcp/`: `servers/` (MCP server implementations) and `config/`
- `scripts/` and `docs/`

Follow this layout when creating these components unless the user says otherwise. The `.gitignore` covers Python artifacts (`__pycache__`, `.venv/`, `.ipynb_checkpoints/`) and `.env`, which suggests Python tooling (for example, for MCP servers).

## Roadmap order

Repo structure → local Ollama → evaluate coding LLMs → Terraform GPU modules → Ansible playbooks → automated vLLM install → first AWS deployment → inference API → MCP server/client → MCP tools and data sources → monitoring/logging → GPU and inference optimization.

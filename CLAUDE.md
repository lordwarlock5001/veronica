# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project status

Early development. Only the frontend (`web-ui/`) exists so far. The infrastructure parts (Terraform, Ansible, Ollama, vLLM, MCP) are still planned, as described in `README` (no file extension). There are no tests or lint config yet.

## Web UI (`web-ui/`)

React 19 + Vite + React Router, plain JavaScript and CSS (no TypeScript, no CSS framework). Run commands from `web-ui/`:

```bash
npm install
npm run dev      # http://localhost:5173
npm run build    # also the quickest way to catch import or syntax errors
```

Demo login: `demo@veronica.dev` / `veronica123`. Everything is frontend-only and kept in `localStorage` under `veronica.*` keys (auth, chats per user, selected model, MCP servers).

Architecture:
- `context/ChatContext.jsx` owns the chat state and the streaming lifecycle: send, retry, stop (AbortController), and batching chunks per animation frame. Chats are saved only when no stream is active. `ChatProvider` is keyed by user id in `ProtectedRoute`, so its state resets when a different user logs in.
- `services/chatService.js` talks to an **OpenAI-compatible SSE endpoint** (`VITE_API_URL` + `/v1/chat/completions`, the format vLLM serves). If no URL is set or the fetch fails, it uses `services/mockStreamApi.js`, which returns a real streamed `Response`. Keep the client free of artificial delays; only the mock may pace output.
- Markdown goes through `react-markdown` + `remark-gfm`. Code blocks are rendered from the `pre` override in `MarkdownRenderer.jsx` using Prism-light. New languages must be registered in `services/syntaxLanguages.js`. Token colors live in `styles/markdown.css` (`useInlineStyles={false}`).
- Styling: the design tokens in `styles/tokens.css` define the palette and type scale, so use those variables rather than new hex values (brand palette #37353E / #44444E / #715A5A / #D3DAD9, dark mode only). There's one stylesheet per area, all imported from `styles/index.css`. Classes use BEM-style names (`block__element--modifier`).
- Model options and MCP servers are dummy data in `services/mockData.js`.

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

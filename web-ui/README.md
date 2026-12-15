# Veronica web UI

Frontend for Veronica, a self-hosted coding assistant. It's built with React, Vite, React Router and Lucide icons. It talks only to the **API gateway** (`microservices/api-gateway`), which handles login and forwards chat and model requests.

## Run it

1. Start MongoDB, and Ollama if you want a local model (`ollama serve`).
2. Start the three services from `microservices/` (users :8001, model-orchestration :8002, api-gateway :8000). See `microservices/api-gateway/README.md` for the config.
3. Register the local Ollama model once: `python microservices/scripts/seed_local_ollama.py --model-id <a model from "ollama list">`.
4. Start the UI:

```bash
npm install
npm run dev      # http://localhost:5173
npm run build    # production build in dist/
```

The gateway URL defaults to `http://localhost:8000`; override it with `VITE_API_URL` (see `.env.example`). The gateway must list the UI's origin in `app.cors_origins`.

## What lives where

- **Server:** accounts, passwords, model configurations and which user may use which model.
- **Server:** also each user's chat history (conversations service, MongoDB). Chats load when you log in and are saved after each response finishes. If saving fails, a notice appears in the chat header and it retries.
- **Browser (`localStorage`, `veronica.*` keys):** the login session (access and refresh token), the selected model and the dummy MCP servers. Chats saved in the browser by earlier versions are not imported. Tokens in `localStorage` can be read by any script on the page, so keep the app free of third-party scripts.

## Admin panel

Admins open `http://localhost:5173/admin` directly. It is not linked from the chat app, and other users are redirected to `/`. It has a dashboard, user management (add, edit, deactivate, delete, per-user model access), model management (add, edit, test, per-model access) and a providers page. It needs the admin service running (`microservices/admin`). Deleting a user also deletes their saved chats; admins can't read anyone's chats. API keys can't be entered or viewed there: a model only picks the name of a server-side environment variable.

## Streaming

`src/services/chatService.js` posts to `/api/v1/chat/completions` and reads the Server-Sent Events: `content_delta` events carry text, `message_end` ends the stream, `error` reports a failure. Aborting the request (the Stop button) closes the connection, which also stops the model on the server.

- `src/services/apiClient.js` adds the access token to every request and, on a 401, renews it once with the refresh token and retries. If the refresh token is rejected too, the user is sent back to the login page.
- The model list comes from `GET /api/v1/models`, so users only see models an admin granted them.
- The client has no timers. Chunks are rendered as they arrive, and chunks that land in the same animation frame are batched into one render.
- There is no mock fallback: if the server is down, the UI says so.

## Layout

```
src/
  pages/        Login, Signup, Chat, Settings, admin/ (admin panel)
  components/   auth/, layout/ (sidebar, history), chat/, mcp/, common/
  context/      AuthContext, ChatContext (chats + streaming), McpContext
  services/     api client, auth, models, chat streaming, storage, mock data (MCP, suggestions), syntax languages
  hooks/        auto-scroll, copy, click-outside
  styles/       tokens.css (palette and type) plus one stylesheet per area
```

The colors live in `src/styles/tokens.css` and are based on the brand palette: #37353E, #44444E, #715A5A and #D3DAD9.

# Veronica web UI

Frontend for Veronica, a self-hosted coding assistant. It's built with React, Vite, React Router and Lucide icons. Everything runs in the browser, and there's no backend yet.

## Run it

```bash
npm install
npm run dev      # http://localhost:5173
npm run build    # production build in dist/
npm run preview  # serve the production build
```

Log in with the demo account `demo@veronica.dev` / `veronica123`, or create an account. Accounts, chats, the selected model and MCP servers are kept in `localStorage`. Authentication is frontend-only and stores passwords in plain text, so don't use real passwords.

## Streaming

`src/services/chatService.js` streams replies with `fetch` and `ReadableStream`. It reads OpenAI-compatible server-sent events (`data: {"choices":[{"delta":{"content":"…"}}]}` ending with `data: [DONE]`), which is the format vLLM's `/v1/chat/completions` endpoint uses.

- Set `VITE_API_URL` (see `.env.example`) to point at a real backend.
- If `VITE_API_URL` is empty or the backend can't be reached, the app uses `src/services/mockStreamApi.js`. The mock returns a real `Response` with a streamed body, so it goes through the same parsing code.
- The client has no timers. Chunks are rendered as they arrive, and chunks that land in the same animation frame are batched into one render. Only the mock paces its output (`MOCK_TOKEN_INTERVAL_MS`) to act like a model producing tokens.
- Send a message containing "simulate error" to see how errors are shown.

## Layout

```
src/
  pages/        Login, Signup, Chat, Settings
  components/   auth/, layout/ (sidebar, history), chat/, mcp/, common/
  context/      AuthContext, ChatContext (chats + streaming), McpContext
  services/     auth, storage, chat streaming, mock stream, mock data, syntax languages
  hooks/        auto-scroll, copy, click-outside
  styles/       tokens.css (palette and type) plus one stylesheet per area
```

The colors live in `src/styles/tokens.css` and are based on the brand palette: #37353E, #44444E, #715A5A and #D3DAD9.

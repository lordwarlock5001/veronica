# Veronica Code (VS Code extension)

A coding agent in the VS Code sidebar, in the spirit of Claude Code or Copilot, that runs on **your Veronica models**
(through the API gateway). It can read and search your project, edit files, run commands and read the editor's
errors, and it asks you before it changes anything.

No build step and no dependencies: it is plain JavaScript.

## Run it

1. Start the Veronica services (see `microservices/api-gateway/README.md`). The gateway is on `http://localhost:8000`.
2. Open this folder (`vscode-extension/`) in VS Code (1.150 or newer) and press **F5**. A second window opens with the extension.
3. In that window, open a project folder, find **Veronica** in the **secondary side bar on the right** (open it with `Cmd+Alt+B`, or run **Veronica: Focus on Chat View**) and sign in with your Veronica account.
4. Pick a model (the ones an admin granted you) and ask for something: *"why does `calc.py` print the wrong total? fix it"*.

To install it permanently: `npm run package` creates a `.vsix`; install it with **Extensions: Install from VSIX**.

## What it can do

| Tool | What | Asks first? |
| --- | --- | --- |
| `read_file`, `list_files`, `search` | Read and look through the project | No |
| `get_diagnostics` | The errors and warnings VS Code shows (Problems panel) | No |
| `write_file`, `edit_file` | Create or change files. You can open a diff first | **Yes** |
| `run_command` | Run a shell command in the workspace folder | **Yes**, unless allow-listed |

### Sending code to Veronica

- Select code, right-click, **Send Selection to Veronica**. Or right-click a file (in the editor, a tab, or the Explorer) and choose **Send File to Veronica**.
  The code appears as a chip above the message box; add your question and send. Send with no question and it analyses the code.
- Files are sent **in full** up to `veronica.maxAttachmentChars` (default 12000 characters, to fit an 8192-token model).
  A longer file is cut and the agent is told, so it can read the rest with `read_file`.
- **Veronica: Analyse Whole Project** sends the project's file list and has the agent read the key files itself.
  A model can't hold a whole project at once, so it reads in pieces. Protected files are never sent.

Also: right-click a selection for **Veronica: Explain Selection** / **Fix Selection**, or run
**Veronica: Analyse and Debug This File** from the command palette. **Stop** cancels the model and any running command.

The file open in the editor (or just the lines you selected) is sent with your message, so "explain this file" works.
The chip above the message box shows which file; click it to leave the file out. Protected files are never sent.
Press **+** to add more files from the workspace or from anywhere on your computer. The model picker is grouped by provider.

## MCP servers

Click the plug icon at the top of the sidebar (or run **Veronica: Add MCP Server**) and pick:

- **GitHub**: needs a [personal access token](https://github.com/settings/tokens). Give it only the access you need.
- **Apify**: needs your Apify API token.
- **Local server (command)** or **Remote server (URL)** for any other MCP server.
- **Paste JSON**: the `{"mcpServers": {...}}` block that servers publish for Claude and other agents.

Then just ask, for example *"list my open pull requests"*. Every MCP tool call asks first; **Allow this tool for this
chat** stops it asking again until New Chat. Tokens are kept in VS Code SecretStorage and are never sent to the model.
A local server is a program that runs on your computer with your rights, so only add ones you trust. Servers are saved
per user, never per workspace. Tools only are supported (no MCP resources or prompts, and no browser sign-in: use a token).

Servers with many tools use a lot of a small model's context. Raise `veronica.maxContextChars` for large models.

## Permissions

Every change shows an approval card in the chat:

- **Allow**: this once. **Always allow this command** adds it to `veronica.commands.allow`.
  For edits the button is **Allow edits for this chat**, which lasts until you start a new chat.
- **Deny**: the model is told, and is instructed not to retry.
- **View diff**: opens VS Code's diff editor with the proposed change.

Rules, all in Settings (search "Veronica"):

- `veronica.commands.deny`: commands that are **never run and never offered** (`sudo *`, `rm -rf *`, `git push*`, `* | sh`, ...).
  Each part of a chained command is checked.
- `veronica.commands.allow`: commands that run without asking (default: read-only git, `ls`, `pwd`). Only plain commands
  count; anything with `;`, `&&`, `|`, `>`, `$(...)` is still asked about.
- `veronica.protectedFiles`: files the agent can't read, search, list or change (`.env`, `config.json`, keys, `.git/**`).
- `veronica.autoApprove.edits`: apply edits without asking (off by default).
- Files outside the opened folder are always refused, including through symlinks and `..`.

This is a guard rail against a model that is too eager, **not a sandbox**: an approved command runs with your own rights.
Read what you approve.

## Settings

| Setting | Default | |
| --- | --- | --- |
| `veronica.gatewayUrl` | `http://localhost:8000` | The API gateway |
| `veronica.maxAttachmentChars` | 12000 | Most code attached to one message |
| `veronica.maxSteps` | 15 | Tool calls per message before it pauses |
| `veronica.maxContextChars` | 24000 | Size of the conversation sent to the model; older turns are dropped past it (the seeded `ollama-local` has an 8192-token window) |
| `veronica.commandTimeoutSeconds` | 120 | A command is killed after this long |

## How it works

- Sign-in uses the gateway's `/api/v1/auth/login`. Tokens are kept in VS Code **SecretStorage** and refreshed on a 401.
  The extension talks only to the gateway, like the web UI. Provider API keys never reach it.
- The chat API streams text only (no native tool calling), so the model asks for tools with a small tag format
  (`<tool name="run_command">npm test</tool>`; file contents go in the tag body, not JSON). The agent stops the stream at the
  first complete tool tag, checks the rules, runs it, and sends the result back as the next message (`src/agent.js`).
- Small local models follow this less reliably than hosted ones. If one keeps writing malformed tags, try a larger model.
- Command output also goes to the **Veronica Code** output channel (`Veronica: Show Command Output`).
- The conversation lives in memory only. It is not saved to the server, and **New Chat** clears it.

## Layout

```
extension.js        sidebar view, commands, approval and diff plumbing
src/agent.js        the loop: model -> tool call -> permission check -> result
src/tools.js        read/search/diagnostics/write/edit/run, path and symlink checks
src/permissions.js  allow/deny matching and protected files (pure, tested)
src/mcp.js          MCP client (stdio and HTTP) and server list; src/mcpUi.js the pickers
src/parser.js       tool tag and SEARCH/REPLACE parsing (pure, tested)
src/api.js          gateway client: login, refresh, models, SSE chat
media/              webview UI (DOM only, nothing from the model is inserted as HTML)
test/               npm test
```

## Tests

`npm test` runs 31 tests (parser, permissions, the agent loop with a fake model, and the tools against a stubbed `vscode`).
The webview and the real VS Code integration (sidebar, diff editor, SecretStorage) are only checked by running it with F5.

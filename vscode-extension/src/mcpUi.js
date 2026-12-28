'use strict';
// Adding and managing MCP servers with VS Code's own pickers and input boxes.

const vscode = require('vscode');
const { parseServersJson, splitCommand } = require('./mcp');

/**
 * Server settings live in the extension's global state, tokens in SecretStorage. Deliberately
 * not in workspace settings: opening a repository must never be able to start a command.
 */
function createStore(context) {
  const key = (name) => `veronica.mcp.${name}`;
  return {
    list: () => context.globalState.get('mcpServers', []),
    save: (servers) => context.globalState.update('mcpServers', servers),
    getSecrets: async (name) => JSON.parse((await context.secrets.get(key(name))) ?? 'null'),
    setSecrets: (name, value) => (value ? context.secrets.store(key(name), JSON.stringify(value)) : context.secrets.delete(key(name))),
  };
}

const ask = (options) => vscode.window.showInputBox({ ignoreFocusOut: true, ...options });
const askToken = (prompt, placeHolder) => ask({ prompt, placeHolder, password: true });

const PRESETS = [
  { id: 'github', label: '$(github) GitHub', description: 'Repositories, issues and pull requests',
    url: 'https://api.githubcopilot.com/mcp/', token: 'GitHub personal access token (stored encrypted by VS Code)' },
  { id: 'apify', label: '$(globe) Apify', description: 'Web scraping and automation Actors',
    url: 'https://mcp.apify.com', token: 'Apify API token (stored encrypted by VS Code)' },
  { id: 'command', label: '$(terminal) Local server (command)', description: 'For example: npx -y some-mcp-server' },
  { id: 'url', label: '$(link) Remote server (URL)' },
  { id: 'json', label: '$(json) Paste JSON', description: 'The {"mcpServers": …} block from a server’s instructions' },
];

/** Returns the servers to add as [{server, secrets}], or null if the user backed out. */
async function promptForServer() {
  const preset = await vscode.window.showQuickPick(PRESETS, { placeHolder: 'Add an MCP server' });
  if (!preset) return null;

  if (preset.token) {
    const token = await askToken(preset.token);
    if (!token) return null;
    return [{ server: { name: preset.id, url: preset.url }, secrets: { headers: { Authorization: `Bearer ${token.trim()}` } } }];
  }
  if (preset.id === 'json') {
    await vscode.window.showInformationMessage('Copy the server’s JSON, then continue.', { modal: true }, 'Read from clipboard');
    return parseServersJson(await vscode.env.clipboard.readText());
  }

  const name = await ask({ prompt: 'A short name for this server', placeHolder: 'my-server' });
  if (!name) return null;
  if (preset.id === 'url') {
    const url = await ask({ prompt: 'Server URL', placeHolder: 'https://example.com/mcp' });
    if (!url) return null;
    const token = await askToken('Token, sent as "Authorization: Bearer …" (leave empty if none)');
    if (token === undefined) return null;
    return [{ server: { name, url }, secrets: { headers: token ? { Authorization: `Bearer ${token.trim()}` } : {} } }];
  }
  const line = await ask({ prompt: 'Command that starts the server', placeHolder: 'npx -y some-mcp-server' });
  if (!line) return null;
  const variables = await askToken('Environment variables, if any: KEY=value KEY2=value', 'API_KEY=…');
  if (variables === undefined) return null;
  const env = Object.fromEntries(splitCommand(variables).filter((v) => v.includes('=')).map((v) => [v.slice(0, v.indexOf('=')), v.slice(v.indexOf('=') + 1)]));
  const [command, ...args] = splitCommand(line);
  return [{ server: { name, command, args }, secrets: { env } }];
}

async function connect(manager, name) {
  const server = manager.list().find((s) => s.name === name);
  try {
    const client = await vscode.window.withProgress(
      { location: vscode.ProgressLocation.Notification, title: `Connecting to ${name}…` },
      () => manager.connect(server),
    );
    vscode.window.showInformationMessage(`${name} connected: ${client.tools.length} tools.`);
  } catch (error) {
    vscode.window.showErrorMessage(`${name}: ${error.message}`);
  }
}

async function addServer(manager) {
  try {
    const added = await promptForServer();
    for (const { server, secrets } of added ?? []) {
      // A command runs with the user's rights, so show exactly what will run.
      if (server.command) {
        const line = [server.command, ...server.args].join(' ');
        const ok = await vscode.window.showWarningMessage(
          `Run this program on your computer for "${server.name}"?\n\n${line}`, { modal: true }, 'Run it',
        );
        if (ok !== 'Run it') continue;
      }
      await manager.add(server, secrets);
      await connect(manager, server.name);
    }
  } catch (error) {
    vscode.window.showErrorMessage(`Could not add the server: ${error.message}`);
  }
}

async function manageServers(manager) {
  const add = { label: '$(add) Add server…', add: true };
  const servers = manager.list().map((s) => {
    const client = manager.clients.get(s.name);
    const state = !s.enabled ? 'disabled' : client ? `${client.tools.length} tools` : manager.errors.get(s.name) ?? 'not connected yet';
    return { label: s.name, description: state, detail: s.url ?? [s.command, ...s.args].join(' '), server: s };
  });
  const picked = await vscode.window.showQuickPick([add, ...servers], { placeHolder: 'MCP servers' });
  if (!picked) return;
  if (picked.add) return addServer(manager);

  const { name, enabled } = picked.server;
  const action = await vscode.window.showQuickPick(
    [...(enabled ? ['Reconnect', 'Show tools', 'Disable'] : ['Enable']), 'Remove'],
    { placeHolder: name },
  );
  if (action === 'Disable') await manager.setEnabled(name, false);
  if (action === 'Remove') await manager.remove(name);
  if (action === 'Enable') await manager.setEnabled(name, true);
  if (action === 'Reconnect') manager.disconnect(name);
  if (action === 'Enable' || action === 'Reconnect') await connect(manager, name);
  if (action === 'Show tools') {
    if (!manager.clients.has(name)) await connect(manager, name);
    const tools = manager.clients.get(name)?.tools ?? [];
    await vscode.window.showQuickPick(tools.map((t) => ({ label: t.name, detail: t.description })), { placeHolder: `${name} tools` });
  }
}

module.exports = { createStore, addServer, manageServers };

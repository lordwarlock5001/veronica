'use strict';
const vscode = require('vscode');
const crypto = require('crypto');
const path = require('path');
const { VeronicaApi } = require('./src/api');
const { Agent } = require('./src/agent');
const { createTools } = require('./src/tools');
const { isProtected } = require('./src/permissions');
const { McpManager } = require('./src/mcp');
const { createStore, addServer, manageServers } = require('./src/mcpUi');

const DIFF_SCHEME = 'veronica-diff';

function getConfig() {
  const c = vscode.workspace.getConfiguration('veronica');
  return {
    gatewayUrl: c.get('gatewayUrl'),
    model: c.get('model'),
    maxSteps: c.get('maxSteps'),
    maxContextChars: c.get('maxContextChars'),
    maxAttachmentChars: c.get('maxAttachmentChars'),
    commandTimeoutSeconds: c.get('commandTimeoutSeconds'),
    autoApproveEdits: c.get('autoApprove.edits'),
    commandsAllow: c.get('commands.allow'),
    commandsDeny: c.get('commands.deny'),
    protectedFiles: c.get('protectedFiles'),
  };
}

/** A notebook as readable text: its cells, without outputs (they can be huge, such as images). */
function notebookDocument(notebook) {
  const text = notebook
    .getCells()
    .map((cell, i) => {
      const kind = cell.kind === vscode.NotebookCellKind.Markup ? 'markdown' : cell.document.languageId;
      return `# Cell ${i + 1} (${kind})\n${cell.document.getText()}`;
    })
    .join('\n\n');
  return { uri: notebook.uri, isNotebook: true, cellCount: notebook.cellCount, lineCount: text.split('\n').length, getText: () => text };
}

const isNotebookUri = (uri) => uri.fsPath.toLowerCase().endsWith('.ipynb');

async function openDocument(uri) {
  return isNotebookUri(uri)
    ? notebookDocument(await vscode.workspace.openNotebookDocument(uri))
    : vscode.workspace.openTextDocument(uri);
}

class ChatViewProvider {
  constructor(context, output) {
    this.context = context;
    this.api = new VeronicaApi(context.secrets, () => getConfig().gatewayUrl);
    this.pending = new Map(); // approval id -> { resolve, diff }
    this.diffs = new Map(); // "<id>:before|after" -> text
    this.models = [];
    this.attachments = new Map(); // id -> { label, text }
    this.user = null;
    this.view = null;
    this.lastEditor = vscode.window.activeTextEditor;
    this.includeCurrent = true;
    this.mcp = new McpManager(createStore(context));
    const tools = createTools({ getConfig, output });

    this.agent = new Agent({
      api: this.api,
      tools: {
        prepare: async (call) => (['mcp', 'mcp_describe'].includes(call.name) ? this.mcp.prepare(call) : tools.prepare(call)),
      },
      getConfig,
      getEnv: () => ({
        workspaceName: vscode.workspace.workspaceFolders?.[0]?.name,
        platform: process.platform,
        // At most a third of the context, so there is room left for the conversation.
        mcp: this.mcp.catalog(Math.floor(getConfig().maxContextChars / 3)),
      }),
      allowCommand: async (command) => {
        const config = vscode.workspace.getConfiguration('veronica');
        const list = config.get('commands.allow') ?? [];
        const cmd = command.trim().replace(/\s+/g, ' ');
        if (!list.includes(cmd)) await config.update('commands.allow', [...list, cmd], vscode.ConfigurationTarget.Global);
      },
      ui: {
        post: (message) => this.post(message),
        approve: (request) => this.requestApproval(request),
        cancelApprovals: () => this.cancelApprovals(),
      },
    });

    // Read-only provider for the "view diff" editor.
    this.disposables = [
      vscode.workspace.registerTextDocumentContentProvider(DIFF_SCHEME, {
        provideTextDocumentContent: (uri) => this.diffs.get(uri.query) ?? '',
      }),
      vscode.window.onDidChangeActiveTextEditor((editor) => {
        if (editor) this.lastEditor = editor;
        if (editor?.document.uri.scheme === 'file') this.lastUri = editor.document.uri;
        this.postCurrentFile();
      }),
      vscode.window.onDidChangeVisibleTextEditors(() => this.postCurrentFile()),
      vscode.window.onDidChangeActiveNotebookEditor((editor) => {
        if (editor) this.lastUri = editor.notebook.uri;
        this.postCurrentFile();
      }),
      vscode.window.tabGroups.onDidChangeTabs(() => this.postCurrentFile()),
      vscode.window.tabGroups.onDidChangeTabGroups(() => this.postCurrentFile()),
    ];
  }

  dispose() {
    this.agent.stop();
    this.mcp.dispose();
    this.disposables.forEach((d) => d.dispose());
  }

  resolveWebviewView(view) {
    this.view = view;
    const media = vscode.Uri.joinPath(this.context.extensionUri, 'media');
    view.webview.options = { enableScripts: true, localResourceRoots: [media] };
    view.webview.html = this.html(view.webview, media);
    view.webview.onDidReceiveMessage((m) => this.onMessage(m));
    view.onDidDispose(() => {
      this.view = null;
    });
  }

  post(message) {
    this.view?.webview.postMessage(message);
  }

  html(webview, media) {
    const nonce = crypto.randomBytes(16).toString('base64');
    const uri = (file) => webview.asWebviewUri(vscode.Uri.joinPath(media, file));
    return `<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src ${webview.cspSource}; script-src 'nonce-${nonce}';">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<link rel="stylesheet" href="${uri('main.css')}">
</head><body>
<section id="login" hidden>
  <h2>Sign in to Veronica</h2>
  <p class="muted" id="gateway"></p>
  <form id="loginForm">
    <input id="email" type="email" placeholder="Email" autocomplete="username" required>
    <input id="password" type="password" placeholder="Password" autocomplete="current-password" required>
    <button type="submit" id="loginBtn">Sign in</button>
    <p class="error" id="loginError" role="alert"></p>
  </form>
  <button class="link" id="settingsBtn">Change gateway URL</button>
</section>
<section id="chat" hidden>
  <header>
    <span class="brand">Veronica</span>
    <button class="icon" id="mcp" title="MCP servers" aria-label="MCP servers"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M5.5 2v3M10.5 2v3M4 5h8v3a4 4 0 0 1-8 0zM8 12v2.500"/></svg></button>
    <button class="icon" id="newChat" title="New chat" aria-label="New chat"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M13 8.5v4a1 1 0 0 1-1 1H3.500a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h4M12 2l2 2-6 6H6V8z"/></svg></button>
    <button class="icon" id="logout" title="Sign out" aria-label="Sign out"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M6 2.500H3.500a1 1 0 0 0-1 1v9a1 1 0 0 0 1 1H6M10 5l3 3-3 3M13 8H6"/></svg></button>
  </header>
  <div id="messages" aria-live="polite">
    <div id="empty">
      <h2>What can I help you build?</h2>
      <p class="muted">The file you have open is included. Add more with +.</p>
      <button type="button" class="suggestion">Explain the current file</button>
      <button type="button" class="suggestion">Find bugs in the current file</button>
      <button type="button" class="suggestion">Write tests for the current file</button>
    </div>
  </div>
  <form id="composer">
    <div id="context">
      <button type="button" id="current" class="chip chip--current" hidden></button>
      <div id="chips" aria-label="Attached code"></div>
    </div>
    <textarea id="input" rows="1" aria-label="Message" placeholder="Ask Veronica to read, explain, debug or change code…"></textarea>
    <div class="toolbar">
      <button type="button" class="icon" id="addFiles" title="Add files" aria-label="Add files"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 3v10M3 8h10"/></svg></button>
      <select id="model" aria-label="Model"></select>
      <button type="submit" class="round" id="send" title="Send (Enter)" aria-label="Send"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 13V3M4 7l4-4 4 4"/></svg></button>
      <button type="button" class="round" id="stop" title="Stop" aria-label="Stop" hidden><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M5 5h6v6H5z"/></svg></button>
    </div>
  </form>
</section>
<script nonce="${nonce}" src="${uri('main.js')}"></script>
</body></html>`;
  }

  async sendState() {
    const session = await this.api.getSession();
    this.user = session?.user ?? null;
    if (!session) {
      this.post({ type: 'state', signedIn: false, gatewayUrl: getConfig().gatewayUrl });
      return;
    }
    await this.loadModels();
  }

  async loadModels() {
    try {
      this.models = await this.api.listModels();
    } catch (error) {
      if (error.status === 401) return this.post({ type: 'state', signedIn: false, gatewayUrl: getConfig().gatewayUrl });
      this.models = [];
      this.post({ type: 'error', text: error.message });
    }
    const wanted = getConfig().model;
    const selected = this.models.find((m) => m.id === wanted) ?? this.models.find((m) => m.isDefault) ?? this.models[0];
    this.selected = selected?.id ?? null;
    this.post({ type: 'state', signedIn: true, user: this.user, models: this.models, selected: this.selected });
    this.postCurrentFile();
  }

  async onMessage(m) {
    switch (m.type) {
      case 'ready':
        return this.sendState();
      case 'login':
        try {
          this.user = await this.api.login(m.email, m.password);
          await this.loadModels();
        } catch (error) {
          this.post({ type: 'loginError', text: error.message });
        }
        return undefined;
      case 'logout':
        this.agent.reset();
        await this.api.logout();
        return this.sendState();
      case 'selectModel':
        this.selected = m.id;
        return vscode.workspace.getConfiguration('veronica').update('model', m.id, vscode.ConfigurationTarget.Global);
      case 'newChat':
        this.agent.reset();
        return this.post({ type: 'cleared' });
      case 'send':
        return this.send(m.text, { includeEditor: true });
      case 'removeAttachment':
        this.attachments.delete(m.id);
        return this.postAttachments();
      case 'stop':
        return this.agent.stop();
      case 'mcp':
        return manageServers(this.mcp);
      case 'addFiles':
        return this.pickFiles();
      case 'toggleCurrentFile':
        this.includeCurrent = !this.includeCurrent;
        return this.postCurrentFile();
      case 'approve':
        return this.settle(m.id, m.decision);
      case 'viewDiff':
        return this.showDiff(m.id);
      case 'openSettings':
        return vscode.commands.executeCommand('workbench.action.openSettings', '@ext:veronica.veronica-code');
      default:
        return undefined;
    }
  }

  /** Path of a file relative to the folder the tools work in (the first workspace folder), or null. */
  toolPath(uri) {
    const root = vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;
    if (!root) return null;
    const rel = path.relative(root, uri.fsPath);
    return rel === '..' || rel.startsWith(`..${path.sep}`) || path.isAbsolute(rel) ? null : rel.split(path.sep).join('/');
  }

  /**
   * The file the user is working on, as { document, selection }, or null. Like Copilot, it stays
   * attached when something else (a chat panel, preview, settings or output) covers the editor.
   */
  async currentFile() {
    const isFile = (uri) => uri && ['file', 'untitled'].includes(uri.scheme);
    const { activeTextEditor: active, visibleTextEditors: visible } = vscode.window;
    if (isFile(active?.document.uri)) return active;

    const groups = vscode.window.tabGroups;
    const isFileTab = (input) => input instanceof vscode.TabInputText || input instanceof vscode.TabInputNotebook;
    const textUri = (tab) => (isFileTab(tab?.input) && isFile(tab.input.uri) ? tab.input.uri : null);
    const open = groups.all.flatMap((g) => g.tabs).map(textUri).filter(Boolean);
    const last = this.lastUri ?? this.lastEditor?.document.uri;
    const uri =
      textUri(groups.activeTabGroup.activeTab) ??
      open.find((u) => u.toString() === last?.toString()) ??
      visible.find((e) => isFile(e.document.uri))?.document.uri ??
      groups.all.map((g) => textUri(g.activeTab)).find(Boolean) ??
      open[0];
    if (!uri) return null;
    this.lastUri = uri;

    if (isNotebookUri(uri)) return this.notebookFile(uri);

    const same = (e) => e?.document.uri.toString() === uri.toString();
    const editor = visible.find(same) ?? (same(this.lastEditor) ? this.lastEditor : null);
    if (editor) return editor;
    try {
      return { document: await openDocument(uri), selection: { isEmpty: true } };
    } catch {
      return null; // not a text file
    }
  }

  /** The notebook at `uri`. If lines are selected in one of its cells, only those are used. */
  async notebookFile(uri) {
    try {
      const notebook = await vscode.workspace.openNotebookDocument(uri);
      const document = notebookDocument(notebook);
      const cell = vscode.window.activeTextEditor;
      const inThisNotebook = cell && notebook.getCells().some((c) => c.document === cell.document);
      if (!inThisNotebook || cell.selection.isEmpty) return { document, selection: { isEmpty: true } };
      return { document: { ...document, getText: (s) => (s ? cell.document.getText(s) : document.getText()) }, selection: cell.selection };
    } catch {
      return null;
    }
  }

  isProtectedUri(uri) {
    const patterns = getConfig().protectedFiles;
    const names = [vscode.workspace.asRelativePath(uri, false), uri.fsPath].map((p) => p.split('\\').join('/').replace(/^\//, ''));
    return names.some((name) => isProtected(name, patterns));
  }

  async postCurrentFile() {
    const uri = (await this.currentFile())?.document.uri;
    this.post({
      type: 'currentFile',
      name: uri ? path.basename(uri.fsPath) : null,
      path: uri ? vscode.workspace.asRelativePath(uri) : null,
      enabled: this.includeCurrent,
      isProtected: uri ? this.isProtectedUri(uri) : false,
    });
  }

  /** The open file (its content, or the selected lines), sent along with the user's message. */
  async editorContext() {
    const editor = this.includeCurrent ? await this.currentFile() : null;
    if (!editor) return { text: '', label: null };
    const { document, selection } = editor;
    if (this.isProtectedUri(document.uri)) return { text: '', label: null };

    const rel = document.uri.scheme === 'file' ? this.toolPath(document.uri) : null;
    const name = rel ?? vscode.workspace.asRelativePath(document.uri);
    let access = rel
      ? 'Use exactly this path with your tools.'
      : 'It is outside the workspace (or unsaved), so your tools cannot open it: work from the content below.';
    if (document.isNotebook) access += ' It is a Jupyter notebook, shown below cell by cell. On disk it is JSON, so do not rewrite it as plain code.';

    const selected = !selection.isEmpty;
    const text = selected ? document.getText(selection) : document.getText();
    const { maxAttachmentChars, maxContextChars } = getConfig();
    const max = Math.min(maxAttachmentChars, Math.floor(maxContextChars / 2));
    const body = text.length > max ? `${text.slice(0, max)}\n… [cut. Read the rest with read_file.]` : text;
    const what = selected
      ? `The user selected lines ${selection.start.line + 1}-${selection.end.line + 1}:`
      : `Its content (${document.isNotebook ? `${document.cellCount} cells` : `${document.lineCount} lines`}):`;
    const context = `[Current file in the editor: "${name}". If the user says "this file" or "the current file", they mean it. ${access}]\n${what}\n\`\`\`\n${body}\n\`\`\`\n\n`;
    return { text: context, label: vscode.workspace.asRelativePath(document.uri) };
  }

  /** The + button: pick files from the workspace, or browse the computer. */
  async pickFiles() {
    const browse = { label: '$(folder-opened) Browse this computer…', alwaysShow: true, browse: true };
    const exclude = '**/{node_modules,.git,.venv,venv,__pycache__,dist,build,.next,coverage}/**';
    const found = await vscode.workspace.findFiles('**/*', exclude, 2000);
    const items = found
      .filter((uri) => !this.isProtectedUri(uri))
      .map((uri) => ({ label: path.basename(uri.fsPath), description: vscode.workspace.asRelativePath(uri), uri }))
      .sort((a, b) => a.description.localeCompare(b.description));
    const picked = await vscode.window.showQuickPick([browse, ...items], {
      canPickMany: true,
      matchOnDescription: true,
      placeHolder: 'Add files to your message',
    });
    if (!picked?.length) return;
    let uris = picked.filter((p) => p.uri).map((p) => p.uri);
    if (picked.some((p) => p.browse)) {
      uris = uris.concat((await vscode.window.showOpenDialog({ canSelectMany: true, openLabel: 'Add to Veronica' })) ?? []);
    }
    if (uris.length) await this.attachFiles(uris);
  }

  postAttachments() {
    this.post({ type: 'attachments', items: [...this.attachments].map(([id, a]) => ({ id, label: a.label, chars: a.text.length, cut: a.cut })) });
  }

  /** Adds code to the next message. Whole files are sent in full up to veronica.maxAttachmentChars. */
  async attach({ label, text, kind }) {
    const max = getConfig().maxAttachmentChars;
    const cut = text.length > max ? text.length - max : 0;
    const body = cut ? `${text.slice(0, max)}\n… [${cut} more characters not attached. Use read_file with start_line to read the rest.]` : text;
    this.attachments.set(crypto.randomUUID(), { label, text: `[${kind}: ${label}]\n\`\`\`\n${body}\n\`\`\`\n`, cut });
    await vscode.commands.executeCommand('veronica.chat.focus');
    this.postAttachments();
    if (cut) this.post({ type: 'notice', text: `${label} is larger than the ${max}-character limit, so ${cut} characters were left out. The agent can read the rest.` });
  }

  async attachSelection() {
    const editor = vscode.window.activeTextEditor;
    if (!editor || editor.selection.isEmpty) return vscode.window.showInformationMessage('Select some code first.');
    const rel = vscode.workspace.asRelativePath(editor.document.uri);
    const s = editor.selection;
    return this.attach({ label: `${rel}:${s.start.line + 1}-${s.end.line + 1}`, text: editor.document.getText(s), kind: 'Selected code' });
  }

  async attachFiles(uris) {
    if (!uris.length) {
      const doc = vscode.window.activeTextEditor?.document;
      if (!doc || doc.uri.scheme !== 'file') return vscode.window.showInformationMessage('Open a file first.');
      uris = [doc.uri];
    }
    for (const uri of uris) {
      const rel = vscode.workspace.asRelativePath(uri);
      if (this.isProtectedUri(uri)) {
        vscode.window.showWarningMessage(`${rel} is protected (veronica.protectedFiles), so it can't be sent.`);
        continue;
      }
      try {
        const doc = await openDocument(uri);
        await this.attach({ label: `${rel} (${doc.isNotebook ? `${doc.cellCount} cells` : `${doc.lineCount} lines`})`, text: doc.getText(), kind: 'File' });
      } catch {
        vscode.window.showWarningMessage(`${rel} can't be read as text.`);
      }
    }
  }

  /** A file list of the project, so the model can plan which files to read. */
  async projectOverview() {
    const folder = vscode.workspace.workspaceFolders?.[0];
    if (!folder) return null;
    const exclude = '**/{node_modules,.git,.venv,venv,__pycache__,dist,build,.next,coverage,.idea,*.vsix}/**';
    const found = await vscode.workspace.findFiles(new vscode.RelativePattern(folder, '**/*'), exclude, 400);
    const files = found
      .map((u) => vscode.workspace.asRelativePath(u, false))
      .filter((f) => !isProtected(f, getConfig().protectedFiles))
      .sort();
    return `Workspace "${folder.name}", ${files.length}${found.length >= 400 ? '+' : ''} files:\n${files.join('\n')}`;
  }

  async send(text, { includeEditor = false } = {}) {
    text = text.trim();
    const attached = [...this.attachments.values()].map((a) => a.text).join('\n');
    if ((!text && !attached) || this.agent.running || this.preparing) return;
    if (!this.selected) return this.post({ type: 'error', text: 'No model is available. Ask an admin to grant you one.' });
    if (!text) text = 'Analyse this code: explain what it does, find bugs and risks, and suggest improvements.';

    const labels = [...this.attachments.values()].map((a) => a.label);
    const { text: context, label: current } = includeEditor ? await this.editorContext() : { text: '', label: null };
    const sent = current && !labels.some((l) => l.startsWith(current)) ? [...labels, current] : labels;
    this.post({ type: 'user', text, files: sent });
    this.attachments.clear();
    this.postAttachments();
    this.preparing = true;
    try {
      this.post({ type: 'busy', value: true });
      for (const failed of await this.mcp.connectAll()) {
        this.post({ type: 'notice', text: `MCP server ${failed.name} is unavailable: ${failed.error}` });
      }
    } finally {
      this.preparing = false;
    }
    await this.agent.run(attached ? `${attached}\n${text}` : text, { model: this.selected, context });
  }

  /** Used by the editor commands: opens the sidebar and sends a prepared prompt. */
  async ask(prompt) {
    await vscode.commands.executeCommand('veronica.chat.focus');
    if (!(await this.api.getSession())) {
      vscode.window.showInformationMessage('Sign in to Veronica first.');
      return;
    }
    if (!this.models.length) await this.loadModels();
    await this.send(prompt, { includeEditor: true });
  }

  async askAboutProject() {
    const overview = await this.projectOverview();
    if (!overview) return vscode.window.showInformationMessage('Open a folder first.');
    await this.ask(
      `${overview}\n\nAnalyse this whole project. Read the main entry points, config and a few key modules with your tools, then explain the architecture, how the parts connect, and any bugs, risks or missing tests you notice. Read files before judging them.`,
    );
  }

  // ---- approvals ----

  requestApproval({ id, category, title, detail, diff }) {
    if (diff) {
      this.diffs.set(`${id}:before`, diff.before);
      this.diffs.set(`${id}:after`, diff.after);
    }
    return new Promise((resolve) => {
      this.pending.set(id, { resolve, diff });
      this.post({
        type: 'approval',
        id,
        category,
        title,
        detail,
        canDiff: Boolean(diff),
        always: { command: 'Always allow this command', mcp: 'Allow this tool for this chat' }[category] ?? 'Allow edits for this chat',
      });
      // Make sure the user notices even if the sidebar is collapsed.
      this.view?.show?.(true);
    });
  }

  settle(id, decision) {
    const entry = this.pending.get(id);
    if (!entry) return;
    this.pending.delete(id);
    this.diffs.delete(`${id}:before`);
    this.diffs.delete(`${id}:after`);
    entry.resolve(['once', 'always'].includes(decision) ? decision : 'deny');
  }

  cancelApprovals() {
    for (const id of [...this.pending.keys()]) this.settle(id, 'deny');
  }

  async showDiff(id) {
    const entry = this.pending.get(id);
    if (!entry?.diff) return;
    const make = (side) => vscode.Uri.from({ scheme: DIFF_SCHEME, path: `/${entry.diff.path}`, query: `${id}:${side}` });
    await vscode.commands.executeCommand('vscode.diff', make('before'), make('after'), `${entry.diff.path} (proposed change)`, {
      preview: true,
      preserveFocus: true,
    });
  }
}

function activate(context) {
  const output = vscode.window.createOutputChannel('Veronica Code');
  const provider = new ChatViewProvider(context, output);

  context.subscriptions.push(
    output,
    provider,
    vscode.window.registerWebviewViewProvider('veronica.chat', provider, { webviewOptions: { retainContextWhenHidden: true } }),
    vscode.commands.registerCommand('veronica.newChat', () => provider.onMessage({ type: 'newChat' })),
    vscode.commands.registerCommand('veronica.signOut', () => provider.onMessage({ type: 'logout' })),
    vscode.commands.registerCommand('veronica.stop', () => provider.agent.stop()),
    vscode.commands.registerCommand('veronica.attachSelection', () => provider.attachSelection()),
    vscode.commands.registerCommand('veronica.attachFile', (uri, all) => {
      const uris = (Array.isArray(all) && all.length ? all : uri ? [uri] : []).filter((u) => u?.scheme === 'file');
      return provider.attachFiles(uris);
    }),
    vscode.commands.registerCommand('veronica.analyseProject', () => provider.askAboutProject()),
    vscode.commands.registerCommand('veronica.addMcpServer', () => addServer(provider.mcp)),
    vscode.commands.registerCommand('veronica.mcpServers', () => manageServers(provider.mcp)),
    vscode.commands.registerCommand('veronica.showOutput', () => output.show()),
    vscode.commands.registerCommand('veronica.explainSelection', () => provider.ask('Explain the selected code.')),
    vscode.commands.registerCommand('veronica.fixSelection', () =>
      provider.ask('Find and fix the problem in the selected code. Check the diagnostics first, and explain the cause.'),
    ),
    vscode.commands.registerCommand('veronica.debugFile', () =>
      provider.ask('Analyse the file I have open: check its diagnostics, find bugs, and propose fixes.'),
    ),
    vscode.workspace.onDidChangeConfiguration((e) => {
      if (e.affectsConfiguration('veronica.gatewayUrl')) provider.sendState();
    }),
  );
}

function deactivate() {}

module.exports = { activate, deactivate, ChatViewProvider };

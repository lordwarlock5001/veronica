'use strict';
// Which file gets attached to a message, against a stubbed `vscode`.
const test = require('node:test');
const assert = require('node:assert/strict');
const Module = require('module');

const uri = (name) => ({ scheme: 'file', fsPath: `/work/${name}`, toString: () => `file:///work/${name}` });
const doc = (name) => ({ uri: uri(name), lineCount: 1, getText: () => `content of ${name}` });
class TabInputText {
  constructor(u) { this.uri = u; }
}
const tab = (name) => ({ input: new TabInputText(uri(name)) });
class TabInputNotebook {
  constructor(u) { this.uri = u; }
}
const cell = (kind, languageId, text) => ({ kind, document: { languageId, getText: () => text } });
const cells = [cell(1, 'markdown', '# Title'), cell(2, 'python', 'print(1)')];
const window = {};
const vscode = {
  TabInputText,
  TabInputNotebook,
  NotebookCellKind: { Markup: 1, Code: 2 },
  window,
  workspace: {
    workspaceFolders: [{ uri: { fsPath: '/work' }, name: 'work' }],
    asRelativePath: (u) => u.fsPath.replace('/work/', ''),
    openNotebookDocument: async (u) => ({ uri: u, cellCount: cells.length, getCells: () => cells }),
    openTextDocument: async (u) => doc(u.fsPath.replace('/work/', '')),
    getConfiguration: () => ({
      get: (key) => ({ protectedFiles: ['**/.env'], maxAttachmentChars: 1000, maxContextChars: 4000 })[key],
    }),
  },
};
const load = Module._load;
Module._load = (request, ...rest) => (request === 'vscode' ? vscode : load(request, ...rest));
const { ChatViewProvider } = require('../extension');

function setup({ active, tabs = [], activeTab, last }) {
  window.activeTextEditor = active;
  window.visibleTextEditors = active ? [active] : [];
  const group = { tabs, activeTab };
  window.tabGroups = { all: [group], activeTabGroup: group };
  return Object.assign(Object.create(ChatViewProvider.prototype), { includeCurrent: true, lastEditor: last });
}
const editor = (name) => ({ document: doc(name), selection: { isEmpty: true } });

test('attaches the content of the active file', async () => {
  const { text, label } = await setup({ active: editor('a.py') }).editorContext();
  assert.equal(label, 'a.py');
  assert.match(text, /content of a\.py/);
});

test('keeps the last file when another kind of tab covers it', async () => {
  const other = { input: {} }; // a webview, such as a chat panel
  const view = setup({ tabs: [tab('b.py'), tab('a.py'), other], activeTab: other, last: editor('a.py') });
  assert.equal((await view.editorContext()).label, 'a.py');
});

test('finds an open file even if no editor was seen yet', async () => {
  const view = setup({ tabs: [tab('a.py')], activeTab: tab('a.py') });
  assert.match((await view.editorContext()).text, /content of a\.py/);
});

test('attaches nothing for a protected file, a switched-off chip or no open file', async () => {
  assert.equal((await setup({ active: editor('.env') }).editorContext()).text, '');
  assert.equal((await setup({}).editorContext()).text, '');
  const off = setup({ active: editor('a.py') });
  off.includeCurrent = false;
  assert.equal((await off.editorContext()).text, '');
});

test('attaches an open notebook as its cells', async () => {
  const notebook = { input: new TabInputNotebook(uri('n.ipynb')) };
  const { text, label } = await setup({ tabs: [notebook], activeTab: notebook }).editorContext();
  assert.equal(label, 'n.ipynb');
  assert.match(text, /# Cell 1 \(markdown\)\n# Title/);
  assert.match(text, /# Cell 2 \(python\)\nprint\(1\)/);
});

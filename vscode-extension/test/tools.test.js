'use strict';
// Runs src/tools.js against a tiny stand-in for the `vscode` module, in a temp workspace.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const os = require('os');
const path = require('path');
const Module = require('module');

const root = fs.mkdtempSync(path.join(os.tmpdir(), 'veronica-ws-'));
const outside = fs.mkdtempSync(path.join(os.tmpdir(), 'veronica-out-'));

const vscodeStub = {
  workspace: {
    workspaceFolders: [{ uri: { fsPath: root } }],
    openTextDocument: async (uri) => {
      const text = fs.readFileSync(uri.fsPath, 'utf8');
      return { getText: () => text, lineCount: text.split('\n').length, validateRange: (r) => r, save: async () => true };
    },
    asRelativePath: (u) => path.relative(root, u.fsPath),
    applyEdit: async (edit) => { for (const [file, content] of edit.writes) fs.writeFileSync(file, content); return true; },
    fs: { createDirectory: async (u) => fs.mkdirSync(u.fsPath, { recursive: true }) },
    findFiles: async () => [],
  },
  Uri: { file: (fsPath) => ({ fsPath }) },
  Range: class { constructor(...a) { this.a = a; } },
  Position: class {},
  RelativePattern: class {},
  WorkspaceEdit: class {
    constructor() { this.writes = new Map(); }
    replace(uri, _r, text) { this.writes.set(uri.fsPath, text); }
    createFile() {}
    insert(uri, _p, text) { this.writes.set(uri.fsPath, text); }
  },
  languages: { getDiagnostics: () => [] },
  DiagnosticSeverity: { Error: 0, Warning: 1 },
};
const load = Module._load;
Module._load = function (request, ...rest) { return request === 'vscode' ? vscodeStub : load.call(this, request, ...rest); };
const { createTools } = require('../src/tools');
Module._load = load;

const output = { append() {}, appendLine() {} };
const config = { protectedFiles: ['**/.env', '**/config.json'], commandTimeoutSeconds: 5 };
const tools = createTools({ getConfig: () => config, output });
const prep = (name, args = {}, body = '') => tools.prepare({ name, args, body });

fs.writeFileSync(path.join(root, 'a.py'), 'line1\nline2\nline3\n');
fs.writeFileSync(path.join(root, '.env'), 'SECRET=1');
fs.writeFileSync(path.join(outside, 'secret.txt'), 'nope');
fs.symlinkSync(outside, path.join(root, 'link'));

test('reads a file with a line range', async () => {
  const out = await (await prep('read_file', { path: 'a.py', start_line: '2', end_line: '2' })).run();
  assert.match(out, /lines 2-2 of 4/);
  assert.match(out, /line2/);
  assert.doesNotMatch(out, /line1/);
});

test('refuses paths outside the workspace, via .., absolute paths and symlinks', async () => {
  for (const p of ['../x', path.join(outside, 'secret.txt'), 'link/secret.txt']) {
    await assert.rejects(prep('read_file', { path: p }), /outside the workspace|resolves outside/, p);
  }
});

test('refuses protected files for every tool', async () => {
  await assert.rejects(prep('read_file', { path: '.env' }), /protected/);
  await assert.rejects(prep('write_file', { path: 'sub/config.json' }, '{}'), /protected/);
  await assert.rejects(prep('edit_file', { path: '.env' }, ''), /protected/);
});

test('edit_file changes the file only when the SEARCH text is found exactly once', async () => {
  const edit = await prep('edit_file', { path: 'a.py' }, '<<<<<<< SEARCH\nline2\n=======\nLINE TWO\n>>>>>>> REPLACE');
  assert.equal(edit.category, 'write');
  assert.equal(edit.diff.after, 'line1\nLINE TWO\nline3\n');
  assert.equal(fs.readFileSync(path.join(root, 'a.py'), 'utf8'), 'line1\nline2\nline3\n'); // not applied yet
  await edit.run();
  assert.equal(fs.readFileSync(path.join(root, 'a.py'), 'utf8'), 'line1\nLINE TWO\nline3\n');

  await assert.rejects(prep('edit_file', { path: 'a.py' }, '<<<<<<< SEARCH\nmissing\n=======\nx\n>>>>>>> REPLACE'), /not found/);
  await assert.rejects(prep('edit_file', { path: 'a.py' }, '<<<<<<< SEARCH\nline\n=======\nx\n>>>>>>> REPLACE'), /not found|appears/);
  await assert.rejects(prep('edit_file', { path: 'a.py' }, 'just text'), /No SEARCH\/REPLACE/);
});

test('write_file creates folders and files, but only when run', async () => {
  const w = await prep('write_file', { path: 'new/dir/b.txt' }, 'hello');
  assert.equal(w.category, 'write');
  assert.ok(!fs.existsSync(path.join(root, 'new')));
  await w.run();
  assert.equal(fs.readFileSync(path.join(root, 'new/dir/b.txt'), 'utf8'), 'hello');
});

test('run_command runs in the workspace, captures output and the exit code', async () => {
  const c = await prep('run_command', {}, 'pwd && echo err 1>&2 && exit 3');
  assert.equal(c.category, 'command');
  const out = await c.run(new AbortController().signal);
  assert.match(out, new RegExp(fs.realpathSync(root).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')));
  assert.match(out, /err/);
  assert.match(out, /exit code 3/);
});

test('run_command can be stopped', async () => {
  const c = await prep('run_command', {}, 'sleep 30');
  const ctrl = new AbortController();
  const started = Date.now();
  const pending = c.run(ctrl.signal);
  setTimeout(() => ctrl.abort(), 100);
  assert.match(await pending, /stopped by the user/);
  assert.ok(Date.now() - started < 5000);
});

test('unknown tools and empty commands are errors for the model', async () => {
  await assert.rejects(prep('delete_everything'), /Unknown tool/);
  await assert.rejects(prep('run_command', {}, '  '), /empty/);
});

test('a missing file gives the model a way to recover', async () => {
  await assert.rejects(async () => (await prep('read_file', { path: 'nope/a.py' })).run(), /does not exist.*list_files or search/);
});

test('edit_file tolerates indentation differences, and a bad block returns the file to copy from', async () => {
  fs.writeFileSync(path.join(root, 'p.py'), 'def f(n):\n    if n < 2:\n        return True\n    return False\n');
  const fuzzy = await prep('edit_file', { path: 'p.py' }, '<<<<<<< SEARCH\nif n < 2:\nreturn True\n=======\n    if n < 2:\n        return False\n>>>>>>> REPLACE');
  assert.match(fuzzy.diff.after, /if n < 2:\n        return False\n    return False/);
  await assert.rejects(prep('edit_file', { path: 'p.py' }, 'return maybe'), /Current content of p\.py:\ndef f\(n\)/);
  await assert.rejects(prep('edit_file', { path: 'p.py' }, '<<<<<<< SEARCH\nnot there\n=======\nx\n>>>>>>> REPLACE'), /not found in p\.py\. Current content|was not found in p\.py|not found/);
});

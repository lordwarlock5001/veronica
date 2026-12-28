'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const http = require('http');
const { McpManager, parseServersJson, splitCommand } = require('../src/mcp');
const { parseToolCall } = require('../src/parser');
const { Agent } = require('../src/agent');

const TOOLS = [{ name: 'echo', description: 'Echoes text. More words.', inputSchema: { properties: { text: {} }, required: ['text'] } }];

// How the fake servers answer. `env` shows that the stored secret reached the server.
function answer(m, secret) {
  if (m.method === 'tools/list') return { tools: TOOLS };
  if (m.method === 'tools/call') return { content: [{ type: 'text', text: `${m.params.arguments.text} ${secret}` }] };
  return {};
}

const STDIO_SERVER = `
const answer = ${answer.toString()};
const TOOLS = ${JSON.stringify(TOOLS)};
require('readline').createInterface({ input: process.stdin }).on('line', (line) => {
  const m = JSON.parse(line);
  if (m.id !== undefined) console.log(JSON.stringify({ jsonrpc: '2.0', id: m.id, result: answer(m, process.env.SECRET) }));
});`;

function memoryStore() {
  let servers = [];
  const secrets = new Map();
  return {
    list: () => servers,
    save: async (next) => (servers = next),
    getSecrets: async (name) => secrets.get(name),
    setSecrets: async (name, value) => secrets.set(name, value),
  };
}

const call = (body) => parseToolCall(`<tool name="mcp" server="s" tool="echo">${body}</tool>`);

test('a local server: connect, list and call a tool', async (t) => {
  const manager = new McpManager(memoryStore());
  t.after(() => manager.dispose());
  await manager.add({ name: 's', command: process.execPath, args: ['-e', STDIO_SERVER] }, { env: { SECRET: 'tok' } });
  assert.deepEqual(await manager.connectAll(), []);
  assert.match(manager.catalog(5000), /- s: echo\(text\*\) - Echoes text/);
  const prepared = manager.prepare(call('{"text": "hi"}'));
  assert.equal(prepared.category, 'mcp');
  assert.equal(await prepared.run(), 'hi tok');
  assert.throws(() => manager.prepare(call('not json')), /JSON object/);
});

test('a remote server: session id, token and event-stream answers', async (t) => {
  const seen = [];
  const server = http.createServer((req, res) => {
    let body = '';
    req.on('data', (c) => (body += c));
    req.on('end', () => {
      const m = JSON.parse(body);
      seen.push([m.method, req.headers['mcp-session-id']]);
      if (m.id === undefined) return res.writeHead(202).end();
      res.writeHead(200, { 'Content-Type': 'text/event-stream', 'Mcp-Session-Id': 'abc' });
      res.end(`event: message\ndata: ${JSON.stringify({ jsonrpc: '2.0', id: m.id, result: answer(m, req.headers.authorization) })}\n\n`);
    });
  });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const manager = new McpManager(memoryStore());
  t.after(() => { manager.dispose(); server.closeAllConnections(); server.close(); });
  await manager.add({ name: 's', url: `http://127.0.0.1:${server.address().port}/mcp` }, { headers: { Authorization: 'Bearer t' } });
  assert.deepEqual(await manager.connectAll(), []);
  assert.equal(await manager.prepare(call('{"text": "yo"}')).run(), 'yo Bearer t');
  assert.deepEqual(seen.at(-1), ['tools/call', 'abc']);
});

test('refuses a token over plain http and reports a server that will not start', async () => {
  const manager = new McpManager(memoryStore());
  await assert.rejects(manager.add({ name: 's', url: 'http://example.com/mcp' }), /https/);
  await manager.add({ name: 's', command: 'no-such-program-here', args: [] });
  assert.match((await manager.connectAll())[0].error, /Could not start|exited/);
});

test('reads the usual mcpServers JSON and quoted commands', () => {
  const [entry] = parseServersJson('{"mcpServers": {"x": {"command": "npx", "args": ["-y", "p"], "env": {"K": "v"}}}}');
  assert.deepEqual(entry, { server: { name: 'x', command: 'npx', args: ['-y', 'p'] }, secrets: { env: { K: 'v' } } });
  assert.deepEqual(splitCommand('npx -y "a b"'), ['npx', '-y', 'a b']);
});

test('an MCP tool asks first, until allowed for the chat', async () => {
  let asked = 0;
  const agent = new Agent({
    tools: { prepare: async () => ({ category: 'mcp', key: 's/echo', title: 's', run: async () => 'ok' }) },
    getConfig: () => ({}),
    ui: { post: () => {}, approve: async () => (++asked, 'always') },
  });
  await agent.useTool({ name: 'mcp', args: {} });
  await agent.useTool({ name: 'mcp', args: {} });
  assert.equal(asked, 1);
  agent.reset();
  agent.stopped = false;
  await agent.useTool({ name: 'mcp', args: {} });
  assert.equal(asked, 2);
});

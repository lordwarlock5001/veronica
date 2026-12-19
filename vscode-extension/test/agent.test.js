'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { Agent } = require('../src/agent');

const config = {
  maxSteps: 5, maxContextChars: 24000, autoApproveEdits: false,
  commandsAllow: ['ls'], commandsDeny: ['git push*'],
};

// A fake model: each call to streamChat plays the next scripted reply, in small chunks.
function setup(replies, { approvals = [], tools } = {}) {
  const posts = [];
  const sent = [];
  const asked = [];
  const allowed = [];
  const api = {
    async streamChat({ messages, signal, onChunk }) {
      sent.push(messages);
      const reply = replies.shift() ?? 'done';
      for (let i = 0; i < reply.length; i += 7) {
        if (signal.aborted) throw Object.assign(new Error('aborted'), { name: 'AbortError' });
        onChunk(reply.slice(i, i + 7));
        await Promise.resolve();
      }
      if (signal.aborted) throw Object.assign(new Error('aborted'), { name: 'AbortError' });
      return 'stop';
    },
  };
  const ran = [];
  const fakeTools = tools ?? {
    async prepare({ name, args, body }) {
      if (name === 'run_command') return { category: 'command', title: 'Run', detail: body, command: body, run: async () => (ran.push(body), 'ok out') };
      if (name === 'edit_file') return { category: 'write', title: 'Edit', run: async () => (ran.push('edit'), 'edited') };
      return { category: 'read', title: `Read ${args.path}`, run: async () => 'file text' };
    },
  };
  const agent = new Agent({
    api, tools: fakeTools, getConfig: () => config,
    getEnv: () => ({ workspaceName: 'w', platform: 'test' }),
    allowCommand: async (c) => allowed.push(c),
    ui: { post: (m) => posts.push(m), approve: async (r) => (asked.push(r), approvals.shift() ?? 'deny'), cancelApprovals() {} },
  });
  return { agent, posts, sent, asked, ran, allowed };
}

test('answers in plain text with no tools', async () => {
  const t = setup(['Hello there']);
  await t.agent.run('hi', { model: 'm' });
  assert.deepEqual(t.agent.history.map((m) => m.role), ['user', 'assistant']);
  assert.equal(t.sent[0][0].role, 'system');
});

test('runs a read tool, feeds the result back, then finishes', async () => {
  const t = setup(['Looking.\n<tool name="read_file" path="a.py" />', 'It prints hi.']);
  await t.agent.run('explain a.py', { model: 'm' });
  assert.equal(t.sent.length, 2);
  const last = t.sent[1].at(-1);
  assert.equal(last.role, 'user');
  assert.match(last.content, /<tool_result name="read_file">\nfile text/);
  assert.equal(t.asked.length, 0);
});

test('stops the model at the end of a tool call and ignores what follows', async () => {
  const t = setup(['<tool name="read_file" path="a" /> and then I imagine the file says X', 'ok']);
  await t.agent.run('x', { model: 'm' });
  assert.equal(t.agent.history[1].content, '<tool name="read_file" path="a" />');
});

test('a command that is not allow-listed waits for approval, and a denial is reported to the model', async () => {
  const t = setup(['<tool name="run_command">npm test</tool>', 'Ok, I will not.'], { approvals: ['deny'] });
  await t.agent.run('test', { model: 'm' });
  assert.equal(t.asked.length, 1);
  assert.deepEqual(t.ran, []);
  assert.match(t.sent[1].at(-1).content, /user denied/);
});

test('an approved command runs; "always" remembers it', async () => {
  const t = setup(['<tool name="run_command">npm test</tool>', 'done'], { approvals: ['always'] });
  await t.agent.run('test', { model: 'm' });
  assert.deepEqual(t.ran, ['npm test']);
  assert.deepEqual(t.allowed, ['npm test']);
});

test('an allow-listed command runs without asking; a denied one is never offered', async () => {
  const t = setup(['<tool name="run_command">ls</tool>', '<tool name="run_command">git push</tool>', 'done']);
  await t.agent.run('x', { model: 'm' });
  assert.deepEqual(t.ran, ['ls']);
  assert.equal(t.asked.length, 0);
  assert.match(t.sent[2].at(-1).content, /Denied: Blocked by the deny list/);
});

test('edits ask once; "always" allows later edits in the same chat', async () => {
  const t = setup(['<tool name="edit_file" path="a">x</tool>', '<tool name="edit_file" path="a">y</tool>', 'done'], { approvals: ['always'] });
  await t.agent.run('x', { model: 'm' });
  assert.equal(t.asked.length, 1);
  assert.deepEqual(t.ran, ['edit', 'edit']);
  t.agent.reset();
  assert.equal(t.agent.sessionEdits, false);
});

test('a tool error goes back to the model instead of ending the run', async () => {
  const tools = { prepare: async () => { throw new Error('"x" is protected'); } };
  const t = setup(['<tool name="read_file" path=".env" />', 'I cannot read that.'], { tools });
  await t.agent.run('x', { model: 'm' });
  assert.match(t.sent[1].at(-1).content, /Error: "x" is protected/);
});

test('pauses after maxSteps', async () => {
  const t = setup(Array(10).fill('<tool name="read_file" path="a" />'));
  await t.agent.run('loop', { model: 'm' });
  assert.equal(t.sent.length, config.maxSteps);
  assert.ok(t.posts.some((p) => p.type === 'notice' && /Paused/.test(p.text)));
});

test('old turns are dropped to fit the context limit, keeping the latest user message', async () => {
  const t = setup(['a']);
  t.agent.history = [
    { role: 'user', content: 'x'.repeat(20000) }, { role: 'assistant', content: 'y'.repeat(20000) },
  ];
  await t.agent.run('latest question', { model: 'm' });
  const sent = t.sent[0];
  assert.equal(sent.at(-1).content, 'latest question');
  assert.ok(sent.every((m) => m.content.length < 20000));
});

test('the open-file context goes with the latest request only', () => {
  const agent = new Agent({ getConfig: () => ({ maxContextChars: 1000 }) });
  agent.history = [
    { role: 'user', content: 'first' },
    { role: 'assistant', content: 'ok' },
    { role: 'user', content: 'second', context: '[file]\n' },
  ];
  assert.deepEqual(agent.trimmed('').messages.map((m) => m.content), ['first', 'ok', '[file]\nsecond']);
  assert.ok(agent.trimmed('').messages.every((m) => !('context' in m)));
});

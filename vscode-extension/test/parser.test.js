'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { parseToolCall, stripTools, parseEditBlocks } = require('../src/parser');

test('parses a self-closing tool with attributes', () => {
  const c = parseToolCall('Let me look.\n<tool name="read_file" path="src/a.py" start_line="1" />');
  assert.equal(c.name, 'read_file');
  assert.deepEqual(c.args, { path: 'src/a.py', start_line: '1' });
});

test('parses a tool with a body and reports where it ends', () => {
  const text = 'ok <tool name="run_command">npm test</tool> trailing guess';
  const c = parseToolCall(text);
  assert.equal(c.body, 'npm test');
  assert.equal(text.slice(0, c.end), 'ok <tool name="run_command">npm test</tool>');
});

test('keeps file content raw, and removes one wrapping code fence', () => {
  const c = parseToolCall('<tool name="write_file" path="a.js">\n```js\nconst a = "<b>";\n```\n</tool>');
  assert.equal(c.body, 'const a = "<b>";');
  const md = parseToolCall('<tool name="write_file" path="a.md">\n# T\n```js\nx\n```\ntext\n</tool>');
  assert.equal(md.body, '# T\n```js\nx\n```\ntext');
});

test('an incomplete tool call is not a call', () => {
  assert.equal(parseToolCall('<tool name="run_command">npm te'), null);
  assert.equal(parseToolCall('no tools here'), null);
});

test('accepts single-quoted attributes', () => {
  assert.equal(parseToolCall("<tool name='list_files' path='.' />").args.path, '.');
});

test('stripTools hides complete and half-written tool blocks', () => {
  assert.equal(stripTools('Reading.\n<tool name="read_file" path="a" />'), 'Reading.');
  assert.equal(stripTools('Reading.\n<tool name="run_command">np'), 'Reading.');
  assert.equal(stripTools('Reading <to'), 'Reading');
  assert.equal(stripTools('a < b and 2 <tool'), 'a < b and 2');
});

test('parses SEARCH/REPLACE blocks, including an empty replacement', () => {
  const body = '<<<<<<< SEARCH\nold 1\nold 2\n=======\nnew\n>>>>>>> REPLACE\n<<<<<<< SEARCH\ngone\n=======\n>>>>>>> REPLACE';
  assert.deepEqual(parseEditBlocks(body), [
    { search: 'old 1\nold 2', replace: 'new' },
    { search: 'gone', replace: '' },
  ]);
});

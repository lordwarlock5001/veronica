'use strict';
// Parses the tool calls a model writes in its reply. The Veronica chat API streams plain text
// (no native tool-calling), so tools are requested with a small tag format:
//
//   <tool name="read_file" path="src/app.py" />
//   <tool name="run_command">npm test</tool>
//
// File contents and commands go in the body, so the model never has to escape them as JSON.

const ATTR = '[\\w-]+=(?:"[^"]*"|\'[^\']*\')';
const TOOL_RE = new RegExp(`<tool\\b((?:\\s+${ATTR})*)\\s*(?:/>|>([\\s\\S]*?)</tool>)`);
const TOOL_RE_ALL = new RegExp(TOOL_RE.source, 'g');

function parseAttrs(source) {
  const attrs = {};
  for (const m of source.matchAll(/([\w-]+)=(?:"([^"]*)"|'([^']*)')/g)) attrs[m[1]] = m[2] ?? m[3];
  return attrs;
}

// A model sometimes wraps a whole body in one ``` fence. Remove it for contents that are code.
function unfence(body) {
  const m = /^```[^\n]*\n([\s\S]*?)\n?```\s*$/.exec(body);
  return m && !m[1].includes('```') ? m[1] : body;
}

function cleanBody(name, raw) {
  if (raw === undefined) return '';
  let body = raw.replace(/^\r?\n/, '').replace(/\r?\n$/, '');
  if (name === 'run_command') body = unfence(body.trim()).trim();
  else if (name === 'write_file') body = unfence(body);
  return body;
}

/** The first complete tool call in `text`, or null. `end` is the index just after its closing tag. */
function parseToolCall(text) {
  const m = TOOL_RE.exec(text);
  if (!m) return null;
  const { name, ...args } = parseAttrs(m[1]);
  if (!name) return null;
  return { name, args, body: cleanBody(name, m[2]), start: m.index, end: m.index + m[0].length };
}

/** Text to show the user: tool blocks (and a half-written one at the end) are removed. */
function stripTools(text) {
  return text
    .replace(TOOL_RE_ALL, '')
    .replace(/<tool\b[\s\S]*$/, '')
    .replace(/<(?:t(?:o(?:o)?)?)?$/, '')
    .replace(/\n{3,}/g, '\n\n')
    .trim();
}

/** Reads the SEARCH/REPLACE blocks of an edit_file body. */
function parseEditBlocks(body) {
  const re = /<<<<<<< SEARCH\r?\n([\s\S]*?)\r?\n=======\r?\n([\s\S]*?)\r?\n?>>>>>>> REPLACE/g;
  return [...body.matchAll(re)].map((m) => ({ search: m[1], replace: m[2] }));
}

module.exports = { parseToolCall, stripTools, parseEditBlocks };

'use strict';
// The agent loop: send the conversation to the model, and if it asks for a tool, check the
// permission rules, run it, give the result back, and repeat until it answers in plain text.
// It has no VS Code dependency; everything it needs is passed in, so it can be tested.

const { parseToolCall, stripTools } = require('./parser');
const { decideCommand } = require('./permissions');

const MAX_RESULT_CHARS = 12000;

function systemPrompt({ workspaceName, platform, mcp = '' }) {
  return `You are Veronica Code, a coding assistant working inside VS Code on the user's project.
Workspace: ${workspaceName || '(no folder open)'} (${platform}). Paths are relative to the workspace root.

You can act with tools. To use one, write a tool block. Write ONE tool block per reply, then stop. The result comes back in the next message. Never invent a result.

<tool name="read_file" path="src/app.py" start_line="1" end_line="120" />   (the line range is optional)
<tool name="list_files" path="src" />
<tool name="search" pattern="regex" path="src" />   (path is optional)
<tool name="get_diagnostics" path="src/app.py" />   (the editor's errors and warnings; path is optional)
<tool name="write_file" path="src/new.py">
the complete file content
</tool>
<tool name="edit_file" path="src/app.py">
exact existing lines
</tool>
<tool name="run_command">npm test</tool>

Rules:
- Never ask the user to paste a file or code. Get it yourself with read_file, list_files or search.
- Do the task with tools instead of describing what you would do.
- Look before you change: ALWAYS read_file first, in an earlier reply, then edit. For a small file (under about 80 lines) prefer write_file with the complete corrected content: it is the most reliable. For a larger file use edit_file; the SEARCH lines must be copied exactly from what read_file returned.
- write_file, edit_file and run_command need the user's approval and can be denied. If one is denied, do not repeat it; ask what to do or take another approach.
- Never read or write secrets (.env files, keys, config.json).
- When the task is done, answer in plain text with a short summary and no tool block. Be concise.${mcp}`;
}

class Agent {
  /**
   * @param {object} deps
   * @param {object} deps.api            VeronicaApi (streamChat)
   * @param {object} deps.tools          createTools() result (prepare)
   * @param {() => object} deps.getConfig
   * @param {{post: Function, approve: Function}} deps.ui
   * @param {(command: string) => Promise<void>} deps.allowCommand  remembers "always allow"
   * @param {() => {workspaceName: string, platform: string}} deps.getEnv
   */
  constructor({ api, tools, getConfig, ui, allowCommand, getEnv }) {
    Object.assign(this, { api, tools, getConfig, ui, allowCommand, getEnv });
    this.history = [];
    this.sessionEdits = false;
    this.sessionTools = new Set(); // MCP tools allowed for this chat
    this.controller = null;
    this.running = false;
    this.stopped = false;
  }

  reset() {
    this.stop();
    this.history = [];
    this.sessionEdits = false;
    this.sessionTools.clear();
  }

  stop() {
    this.stopped = true;
    this.controller?.abort();
    this.ui.cancelApprovals?.();
  }

  // Keep the prompt inside the model's context window by dropping the oldest turns first.
  trimmed(system) {
    const limit = this.getConfig().maxContextChars;
    const size = (m) => m.content.length + (m.context?.length ?? 0);
    let total = system.length + this.history.reduce((n, m) => n + size(m), 0);
    let start = 0;
    while (total > limit && start < this.history.length - 1) total -= size(this.history[start++]);
    // Begin on a user turn so the model never sees a reply with its question cut off.
    while (start < this.history.length - 1 && this.history[start].role !== 'user') start++;
    const messages = this.history.slice(start).map((m) => ({ role: m.role, content: `${m.context ?? ''}${m.content}` }));
    return { messages, dropped: start };
  }

  /** `context` (the open file) is sent with this request only, so old copies don't fill the context window. */
  async run(userText, { model, context = '' }) {
    if (this.running) return;
    this.running = true;
    this.stopped = false;
    for (const m of this.history) delete m.context;
    this.history.push({ role: 'user', content: userText, context });
    this.ui.post({ type: 'busy', value: true });

    try {
      for (let step = 0; step < this.getConfig().maxSteps; step++) {
        const reply = await this.streamReply(model);
        if (reply === null) return; // stopped
        const call = parseToolCall(reply);
        this.history.push({ role: 'assistant', content: call ? reply.slice(0, call.end) : reply });
        if (!call) return;

        const result = await this.useTool(call);
        if (result === null) return; // stopped
        this.history.push({ role: 'user', content: `<tool_result name="${call.name}">\n${result}\n</tool_result>` });
      }
      this.ui.post({ type: 'notice', text: `Paused after ${this.getConfig().maxSteps} steps. Send a message to continue.` });
    } catch (error) {
      this.ui.post({ type: 'error', text: error.message });
    } finally {
      this.running = false;
      this.controller = null;
      this.ui.post({ type: 'busy', value: false });
    }
  }

  /** Streams one model reply. Returns its text, or null if the user stopped it. */
  async streamReply(model) {
    const system = systemPrompt(this.getEnv());
    const { messages, dropped } = this.trimmed(system);
    if (dropped) this.ui.post({ type: 'notice', text: 'The oldest messages no longer fit the model’s context and were left out.' });

    this.controller = new AbortController();
    const controller = this.controller;
    let text = '';
    let stoppedForTool = false;
    this.ui.post({ type: 'assistantStart' });

    try {
      await this.api.streamChat({
        model,
        messages: [{ role: 'system', content: system }, ...messages],
        signal: controller.signal,
        onChunk: (chunk) => {
          text += chunk;
          this.ui.post({ type: 'assistantText', text: stripTools(text) });
          // Once a tool call is complete, the rest of the reply is not wanted (it would be guesses).
          if (!stoppedForTool && parseToolCall(text)) {
            stoppedForTool = true;
            controller.abort();
          }
        },
      });
    } catch (error) {
      if (error.name !== 'AbortError') throw error;
      if (!stoppedForTool) return null;
    } finally {
      this.ui.post({ type: 'assistantEnd' });
    }
    return text;
  }

  /** Runs one tool call under the permission rules. Returns the text for the model, or null if stopped. */
  async useTool(call) {
    const id = `t${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
    let prepared;
    try {
      prepared = await this.tools.prepare(call);
    } catch (error) {
      this.ui.post({ type: 'tool', id, title: `${call.name} ${call.args.path ?? ''}`.trim(), status: 'error', text: error.message });
      return `Error: ${error.message}`;
    }

    const config = this.getConfig();
    let decision = { action: 'allow' };
    if (prepared.category === 'command') decision = decideCommand(prepared.command, { allow: config.commandsAllow, deny: config.commandsDeny });
    else if (prepared.category === 'write' && !(config.autoApproveEdits || this.sessionEdits)) decision = { action: 'ask' };
    else if (prepared.category === 'mcp' && !this.sessionTools.has(prepared.key)) decision = { action: 'ask' };

    if (decision.action === 'deny') {
      this.ui.post({ type: 'tool', id, title: prepared.title, detail: prepared.detail, status: 'denied', text: decision.reason });
      return `Denied: ${decision.reason} Do not retry this; choose another approach or ask the user.`;
    }

    if (decision.action === 'ask') {
      const answer = await this.ui.approve({
        id,
        category: prepared.category,
        title: prepared.title,
        detail: prepared.detail,
        diff: prepared.diff,
      });
      if (this.stopped) return null;
      if (answer === 'deny') {
        this.ui.post({ type: 'tool', id, title: prepared.title, detail: prepared.detail, status: 'denied', text: 'You denied this.' });
        return 'The user denied this action. Do not retry it. Ask what they would like instead.';
      }
      if (answer === 'always') {
        if (prepared.category === 'command') await this.allowCommand(prepared.command);
        else if (prepared.category === 'mcp') this.sessionTools.add(prepared.key);
        else this.sessionEdits = true;
      }
    } else {
      this.ui.post({ type: 'tool', id, title: prepared.title, detail: prepared.detail, status: 'running' });
    }

    this.controller = new AbortController();
    const signal = this.controller.signal;
    try {
      let result = await prepared.run(signal);
      if (signal.aborted) {
        this.ui.post({ type: 'tool', id, title: prepared.title, detail: prepared.detail, status: 'error', text: 'Stopped.' });
        return null;
      }
      if (result.length > MAX_RESULT_CHARS) result = `${result.slice(0, MAX_RESULT_CHARS)}\n… [cut]`;
      this.ui.post({ type: 'tool', id, title: prepared.title, detail: prepared.detail, status: 'ok', text: result });
      return result;
    } catch (error) {
      this.ui.post({ type: 'tool', id, title: prepared.title, detail: prepared.detail, status: 'error', text: error.message });
      return `Error: ${error.message}`;
    }
  }
}

module.exports = { Agent, systemPrompt };

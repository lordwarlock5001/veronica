/* Webview for the Veronica sidebar. Everything is built with DOM nodes and textContent,
   so nothing the model writes is ever interpreted as HTML. */
(function () {
  const vscode = acquireVsCodeApi();
  const $ = (id) => document.getElementById(id);
  const els = {
    login: $('login'), chat: $('chat'), messages: $('messages'), model: $('model'), input: $('input'),
    send: $('send'), stop: $('stop'), loginError: $('loginError'), loginBtn: $('loginBtn'), gateway: $('gateway'),
  };

  function h(tag, props = {}, ...children) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(props)) {
      if (k === 'class') el.className = v;
      else if (k === 'text') el.textContent = v;
      else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v);
    }
    for (const c of children) if (c) el.append(c);
    return el;
  }

  // ---- minimal markdown: fenced code, inline code, bold, paragraphs ----
  function inline(text, parent) {
    const re = /(`[^`\n]+`|\*\*[^*\n]+\*\*)/g;
    let last = 0;
    for (const m of text.matchAll(re)) {
      parent.append(text.slice(last, m.index));
      const token = m[0];
      parent.append(token.startsWith('`') ? h('code', { text: token.slice(1, -1) }) : h('strong', { text: token.slice(2, -2) }));
      last = m.index + token.length;
    }
    parent.append(text.slice(last));
  }

  function codeBlock(code, lang) {
    const copy = h('button', { class: 'copy', text: 'Copy', type: 'button' });
    copy.addEventListener('click', () => {
      navigator.clipboard?.writeText(code);
      copy.textContent = 'Copied';
      setTimeout(() => (copy.textContent = 'Copy'), 1200);
    });
    return h('div', { class: 'code' }, h('div', { class: 'code__bar' }, h('span', { text: lang || 'code' }), copy), h('pre', {}, h('code', { text: code })));
  }

  function render(target, text) {
    target.replaceChildren();
    const parts = text.split(/```/);
    parts.forEach((part, i) => {
      if (i % 2 === 1) {
        const nl = part.indexOf('\n');
        const lang = nl === -1 ? '' : part.slice(0, nl).trim();
        target.append(codeBlock(nl === -1 ? part : part.slice(nl + 1).replace(/\n$/, ''), lang));
        return;
      }
      for (const para of part.split(/\n{2,}/)) {
        if (!para.trim()) continue;
        const p = h('p');
        para.split('\n').forEach((line, j) => {
          if (j) p.append(document.createElement('br'));
          inline(line, p);
        });
        target.append(p);
      }
    });
  }

  // ---- messages ----
  let chipCount = 0;
  let current = null; // the assistant bubble being streamed
  let currentText = '';
  const tools = new Map(); // tool id -> card

  const scroll = () => { els.messages.scrollTop = els.messages.scrollHeight; };
  const add = (el) => { $('empty').hidden = true; els.messages.append(el); scroll(); return el; };

  const PROVIDERS = { anthropic: 'Claude', bedrock: 'AWS Bedrock', vllm: 'vLLM', ollama: 'Ollama', other: 'Other' };

  function modelOptions(models) {
    if (!models.length) return [h('option', { value: '', text: 'No model available' })];
    const order = Object.keys(PROVIDERS);
    const rank = (id) => (order.includes(id) ? order.indexOf(id) : order.length - 1);
    const ids = [...new Set(models.map((m) => m.provider))].sort((a, b) => rank(a) - rank(b) || a.localeCompare(b));
    return ids.map((id) => h('optgroup', { label: PROVIDERS[id] || id },
      ...models.filter((m) => m.provider === id).map((m) => h('option', { value: m.id, text: m.name }))));
  }

  function autosize() {
    els.input.style.height = 'auto';
    els.input.style.height = `${Math.min(els.input.scrollHeight, 180)}px`;
  }

  function setBusy(busy) {
    els.messages.classList.toggle('is-busy', busy);
    els.send.hidden = busy;
    els.stop.hidden = !busy;
    els.input.disabled = false;
  }

  function toolCard(m) {
    let card = tools.get(m.id);
    if (!card) {
      card = h('div', { class: 'tool' });
      tools.set(m.id, card);
      add(card);
    }
    const status = { running: 'Running…', ok: 'Done', error: 'Failed', denied: 'Denied' }[m.status] || m.status;
    card.className = `tool tool--${m.status}`;
    card.replaceChildren(...[
      h('div', { class: 'tool__head' }, h('strong', { text: m.title }), h('span', { class: 'badge', text: status })),
      m.detail ? h('pre', { class: 'tool__detail', text: m.detail }) : null,
      m.text ? h('details', {}, h('summary', { text: 'Output' }), h('pre', { text: m.text })) : null,
    ].filter(Boolean));
    scroll();
  }

  function approvalCard(m) {
    const done = (decision, label) => {
      vscode.postMessage({ type: 'approve', id: m.id, decision });
      card.replaceChildren(h('div', { class: 'tool__head' }, h('strong', { text: m.title }), h('span', { class: 'badge', text: label })));
    };
    const card = h('div', { class: 'tool tool--ask', role: 'alertdialog', 'aria-label': 'Approval needed' },
      h('div', { class: 'tool__head' }, h('strong', { text: m.title }), h('span', { class: 'badge', text: 'Needs approval' })),
      m.detail ? h('pre', { class: 'tool__detail', text: m.detail }) : null,
      h('div', { class: 'actions' },
        h('button', { text: 'Allow', onclick: () => done('once', 'Approved') }),
        h('button', { class: 'secondary', text: m.always, onclick: () => done('always', 'Approved') }),
        h('button', { class: 'secondary danger', text: 'Deny', onclick: () => done('deny', 'Denied') }),
        m.canDiff ? h('button', { class: 'link', text: 'View diff', onclick: () => vscode.postMessage({ type: 'viewDiff', id: m.id }) }) : null,
      ),
    );
    tools.set(m.id, card); // the result card reuses this slot
    add(card);
  }

  // ---- messages from the extension ----
  window.addEventListener('message', ({ data: m }) => {
    switch (m.type) {
      case 'state':
        els.login.hidden = m.signedIn;
        els.chat.hidden = !m.signedIn;
        if (!m.signedIn) {
          els.gateway.textContent = `Gateway: ${m.gatewayUrl}`;
          els.loginBtn.disabled = false;
          break;
        }
        els.model.replaceChildren(...modelOptions(m.models));
        if (m.selected) els.model.value = m.selected;
        break;
      case 'loginError':
        els.loginError.textContent = m.text;
        els.loginBtn.disabled = false;
        break;
      case 'user':
        add(h('div', { class: 'msg msg--user' },
          h('div', { text: m.text }),
          m.files?.length ? h('div', { class: 'msg__files' }, ...m.files.map((f) => h('span', { class: 'chip', title: f, text: f }))) : null));
        break;
      case 'assistantStart':
        currentText = '';
        current = add(h('div', { class: 'msg msg--assistant' }));
        break;
      case 'assistantText':
        currentText = m.text;
        if (current) { render(current, currentText); scroll(); }
        break;
      case 'assistantEnd':
        if (current && !currentText) current.remove();
        current = null;
        break;
      case 'approval': approvalCard(m); break;
      case 'tool': toolCard(m); break;
      case 'notice': add(h('div', { class: 'notice', text: m.text })); break;
      case 'error': add(h('div', { class: 'notice notice--error', role: 'alert', text: m.text })); break;
      case 'attachments':
        chipCount = m.items.length;
        $('chips').replaceChildren(...m.items.map((i) => h('span', { class: 'chip', title: `${i.chars} characters${i.cut ? ' (cut)' : ''}` },
          h('span', { text: i.label }),
          h('button', { class: 'chip__x', type: 'button', 'aria-label': `Remove ${i.label}`, text: '\u00d7', onclick: () => vscode.postMessage({ type: 'removeAttachment', id: i.id }) }))));
        break;
      case 'currentFile': {
        const chip = $('current');
        chip.hidden = !m.name;
        const off = !m.enabled || m.isProtected;
        chip.classList.toggle('is-off', off);
        chip.disabled = m.isProtected;
        chip.textContent = m.name ? `${off ? '+' : '\u2713'} ${m.name} \u00b7 ${m.isProtected ? 'protected' : 'current file'}` : '';
        chip.title = m.isProtected ? `${m.path} is protected and is never sent`
          : `${m.path}: ${m.enabled ? 'included with your message. Click to leave it out.' : 'not included. Click to include it.'}`;
        chip.setAttribute('aria-pressed', String(!off));
        break;
      }
      case 'busy': setBusy(m.value); break;
      case 'cleared':
        els.messages.replaceChildren($('empty'));
        $('empty').hidden = false;
        tools.clear();
        break;
      default:
    }
  });

  // ---- user input ----
  $('loginForm').addEventListener('submit', (e) => {
    e.preventDefault();
    els.loginError.textContent = '';
    els.loginBtn.disabled = true;
    vscode.postMessage({ type: 'login', email: $('email').value, password: $('password').value });
    $('password').value = '';
  });
  $('settingsBtn').addEventListener('click', () => vscode.postMessage({ type: 'openSettings' }));
  $('logout').addEventListener('click', () => vscode.postMessage({ type: 'logout' }));
  $('newChat').addEventListener('click', () => vscode.postMessage({ type: 'newChat' }));
  els.model.addEventListener('change', () => vscode.postMessage({ type: 'selectModel', id: els.model.value }));
  els.stop.addEventListener('click', () => vscode.postMessage({ type: 'stop' }));

  function submit() {
    const text = els.input.value.trim();
    if ((!text && !chipCount) || els.send.hidden) return;
    vscode.postMessage({ type: 'send', text });
    els.input.value = '';
    autosize();
  }
  $('composer').addEventListener('submit', (e) => { e.preventDefault(); submit(); });
  els.input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); submit(); }
  });

  els.input.addEventListener('input', autosize);
  $('mcp').addEventListener('click', () => vscode.postMessage({ type: 'mcp' }));
  $('addFiles').addEventListener('click', () => vscode.postMessage({ type: 'addFiles' }));
  $('current').addEventListener('click', () => vscode.postMessage({ type: 'toggleCurrentFile' }));
  for (const button of document.querySelectorAll('.suggestion')) {
    button.addEventListener('click', () => { els.input.value = button.textContent; submit(); });
  }

  vscode.postMessage({ type: 'ready' });
})();

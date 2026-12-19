'use strict';
// Talks to the Veronica API gateway (the same endpoints the web UI uses).
// Tokens are kept in VS Code's SecretStorage, never in settings or on disk in plain text.

const SESSION_KEY = 'veronica.session';

class ApiError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

async function readError(response) {
  let body = null;
  try {
    body = await response.json();
  } catch {
    // Not JSON.
  }
  return new ApiError(body?.error?.message || `The server responded with status ${response.status}.`, response.status);
}

// Server-Sent Events: message_start, content_delta*, then message_end or error.
function handleEvent(raw, onChunk) {
  let event = 'message';
  const data = [];
  for (const line of raw.split('\n')) {
    if (line.startsWith('event:')) event = line.slice(6).trim();
    else if (line.startsWith('data:')) data.push(line.slice(5).trimStart());
  }
  if (!data.length) return null;
  const payload = JSON.parse(data.join('\n'));
  if (event === 'content_delta' && payload.content) onChunk(payload.content);
  if (event === 'error') throw new ApiError(payload.message ?? 'The model stopped with an error.');
  return event === 'message_end' ? payload.finish_reason ?? 'stop' : null;
}

class VeronicaApi {
  /**
   * @param {import('vscode').SecretStorage} secrets
   * @param {() => string} getBaseUrl
   */
  constructor(secrets, getBaseUrl) {
    this.secrets = secrets;
    this.getBaseUrl = () => getBaseUrl().replace(/\/$/, '');
    this.refreshing = null;
  }

  async getSession() {
    const raw = await this.secrets.get(SESSION_KEY);
    try {
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }

  setSession(session) {
    return this.secrets.store(SESSION_KEY, JSON.stringify(session));
  }

  async logout() {
    await this.secrets.delete(SESSION_KEY);
  }

  async raw(path, { method = 'GET', body, signal, token, headers = {} } = {}) {
    try {
      return await fetch(`${this.getBaseUrl()}${path}`, {
        method,
        signal,
        headers: {
          ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
          ...headers,
        },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
    } catch (error) {
      if (error.name === 'AbortError') throw error;
      throw new ApiError(`Can't reach the Veronica gateway at ${this.getBaseUrl()}. Is it running?`);
    }
  }

  async login(email, password) {
    const response = await this.raw('/api/v1/auth/login', {
      method: 'POST',
      body: { email: email.trim().toLowerCase(), password },
    });
    if (!response.ok) throw await readError(response);
    const data = await response.json();
    const user = { id: data.user?.id, name: data.user?.name ?? data.user?.username, email: data.user?.email, role: data.user?.role };
    await this.setSession({ accessToken: data.access_token, refreshToken: data.refresh_token, user });
    return user;
  }

  async refresh() {
    this.refreshing ??= (async () => {
      const session = await this.getSession();
      if (!session?.refreshToken) throw new ApiError('Your session has expired. Sign in again.', 401);
      const response = await this.raw('/api/v1/auth/refresh', { method: 'POST', body: { refresh_token: session.refreshToken } });
      if (!response.ok) {
        const error = await readError(response);
        if (error.status === 401) await this.logout();
        throw error;
      }
      const data = await response.json();
      await this.setSession({ ...session, accessToken: data.access_token });
      return data.access_token;
    })().finally(() => {
      this.refreshing = null;
    });
    return this.refreshing;
  }

  /** Authenticated request. Renews the access token once on a 401. Returns the Response. */
  async fetch(path, options = {}) {
    let token = (await this.getSession())?.accessToken;
    if (!token) throw new ApiError('Sign in to Veronica to continue.', 401);
    let response = await this.raw(path, { ...options, token });
    if (response.status === 401) {
      token = await this.refresh();
      response = await this.raw(path, { ...options, token });
    }
    if (!response.ok) throw await readError(response);
    return response;
  }

  async listModels() {
    const models = await (await this.fetch('/api/v1/models')).json();
    return models
      .filter((m) => m.is_active !== false)
      .map((m) => ({ id: m.id, name: m.name, provider: m.provider ?? 'other', modelId: m.model_id, isDefault: Boolean(m.is_default) }));
  }

  /**
   * Streams a completion. Aborting `signal` closes the connection, which also stops the model.
   * @returns {Promise<string>} the finish reason
   */
  async streamChat({ model, messages, signal, onChunk }) {
    const response = await this.fetch('/api/v1/chat/completions', {
      method: 'POST',
      headers: { Accept: 'text/event-stream' },
      body: { model, messages, stream: true },
      signal,
    });
    if (!response.body) throw new ApiError('The model server sent an empty response.');

    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = '';
    let finish = null;
    try {
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += value.replace(/\r\n/g, '\n');
        const events = buffer.split('\n\n');
        buffer = events.pop();
        for (const event of events) finish = handleEvent(event, onChunk) ?? finish;
      }
    } finally {
      reader.releaseLock();
    }
    if (!finish) throw new ApiError('The response ended unexpectedly.');
    return finish;
  }
}

module.exports = { VeronicaApi, ApiError };

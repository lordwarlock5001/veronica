// Talks to the Veronica API gateway, the only backend the UI calls. It keeps the session
// (tokens and user) in localStorage, attaches the access token, and renews it once on a 401.
import { readJSON, writeJSON, removeKey } from './storage';

export const API_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/$/, '');

export class ApiError extends Error {
  constructor(message, { status = 0, code = 'UNKNOWN' } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

export const getSession = () => readJSON('session', null);
export const setSession = (session) => writeJSON('session', session);

const expiredListeners = new Set();
export function onSessionExpired(listener) {
  expiredListeners.add(listener);
  return () => expiredListeners.delete(listener);
}

export function clearSession({ expired = false } = {}) {
  removeKey('session');
  if (expired) expiredListeners.forEach((listener) => listener());
}

async function readError(response) {
  let body = null;
  try {
    body = await response.json();
  } catch {
    // Not JSON (a proxy error page, for example).
  }
  const error = body?.error;
  const details = Array.isArray(error?.details) ? error.details.map((d) => d.message).join(' ') : '';
  return new ApiError([error?.message, details].filter(Boolean).join(' ') || `The server responded with status ${response.status}.`, {
    status: response.status,
    code: error?.code,
  });
}

let refreshing = null;

// One refresh at a time, so several requests failing together don't each spend the refresh token.
function refreshAccessToken() {
  refreshing ??= (async () => {
    const session = getSession();
    if (!session?.refreshToken) throw new ApiError('Your session has expired.', { status: 401 });
    const response = await rawFetch('/api/v1/auth/refresh', { method: 'POST', body: { refresh_token: session.refreshToken } });
    if (!response.ok) throw await readError(response);
    const data = await response.json();
    setSession({ ...session, accessToken: data.access_token });
    return data.access_token;
  })().finally(() => {
    refreshing = null;
  });
  return refreshing;
}

async function rawFetch(path, { method = 'GET', body, signal, token, headers = {} } = {}) {
  try {
    return await fetch(`${API_URL}${path}`, {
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
    throw new ApiError('Can’t reach the Veronica server. Check that it is running.', { code: 'NETWORK' });
  }
}

/** Fetch with auth. Returns the Response (so streams work); throws ApiError on a non-2xx status. */
export async function apiFetch(path, { auth = true, ...options } = {}) {
  let token = auth ? getSession()?.accessToken : undefined;
  if (auth && !token) throw new ApiError('Log in to continue.', { status: 401 });

  let response = await rawFetch(path, { ...options, token });
  if (auth && response.status === 401) {
    try {
      token = await refreshAccessToken();
    } catch (error) {
      if (error.name === 'AbortError') throw error;
      // Only a rejected refresh ends the session; a network error just fails this request.
      if (error.status === 401) clearSession({ expired: true });
      throw error;
    }
    response = await rawFetch(path, { ...options, token });
  }
  if (!response.ok) throw await readError(response);
  return response;
}

export async function apiJson(path, options) {
  const response = await apiFetch(path, options);
  return response.status === 204 ? null : response.json();
}

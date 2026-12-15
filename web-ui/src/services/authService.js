// Account calls go through the API gateway. Passwords are never stored in the browser.
import { apiJson, clearSession, getSession, setSession } from './apiClient';

function toUser(apiUser) {
  return {
    id: apiUser.id,
    name: apiUser.full_name || apiUser.username,
    username: apiUser.username,
    email: apiUser.email,
    role: apiUser.role,
  };
}

export function getSessionUser() {
  return getSession()?.user ?? null;
}

export async function login(email, password) {
  const data = await apiJson('/api/v1/auth/login', {
    method: 'POST',
    auth: false,
    body: { email: email.trim().toLowerCase(), password },
  });
  const user = toUser(data.user);
  setSession({ accessToken: data.access_token, refreshToken: data.refresh_token, user });
  return user;
}

// The API wants a unique username; the form only asks for a name, so one is derived from the email.
function usernameFrom(email, suffix = '') {
  const base = email.split('@')[0].replace(/[^a-zA-Z0-9_.-]/g, '').slice(0, 24).padEnd(3, '0');
  return `${base}${suffix}`;
}

export async function signup({ name, email, password }) {
  const normalized = email.trim().toLowerCase();
  for (let attempt = 0; ; attempt++) {
    try {
      await apiJson('/api/v1/auth/register', {
        method: 'POST',
        auth: false,
        body: {
          email: normalized,
          username: usernameFrom(normalized, attempt ? Math.random().toString(36).slice(2, 6) : ''),
          full_name: name.trim(),
          password,
        },
      });
      break;
    } catch (error) {
      const usernameTaken = error.status === 409 && /username/i.test(error.message);
      if (!usernameTaken || attempt >= 3) {
        if (error.status === 409) throw new Error('An account with this email already exists. Log in instead.');
        throw error;
      }
    }
  }
  return login(normalized, password);
}

export function logout() {
  clearSession();
}

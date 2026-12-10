// Frontend-only authentication for the prototype. Passwords are stored in
// localStorage in plain text, so this must be replaced before any real use.
import { readJSON, writeJSON, removeKey, createId } from './storage';

export const DEMO_ACCOUNT = {
  name: 'Demo User',
  email: 'demo@veronica.dev',
  password: 'veronica123',
};

function getUsers() {
  const users = readJSON('users', null);
  if (users) return users;
  const seeded = [{ id: 'user_demo', ...DEMO_ACCOUNT }];
  writeJSON('users', seeded);
  return seeded;
}

function toPublicUser({ id, name, email }) {
  return { id, name, email };
}

export function getSessionUser() {
  const session = readJSON('session', null);
  if (!session) return null;
  const user = getUsers().find((u) => u.id === session.userId);
  return user ? toPublicUser(user) : null;
}

export function login(email, password) {
  const normalized = email.trim().toLowerCase();
  const user = getUsers().find((u) => u.email.toLowerCase() === normalized);
  if (!user || user.password !== password) {
    throw new Error('That email and password don’t match an account.');
  }
  writeJSON('session', { userId: user.id, createdAt: Date.now() });
  return toPublicUser(user);
}

export function signup({ name, email, password }) {
  const users = getUsers();
  const normalized = email.trim().toLowerCase();
  if (users.some((u) => u.email.toLowerCase() === normalized)) {
    throw new Error('An account with this email already exists. Log in instead.');
  }
  const user = { id: createId('user'), name: name.trim(), email: normalized, password };
  writeJSON('users', [...users, user]);
  writeJSON('session', { userId: user.id, createdAt: Date.now() });
  return toPublicUser(user);
}

export function logout() {
  removeKey('session');
}

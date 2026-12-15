// Saved conversations live on the server (MongoDB, `veronica_conversations`), one set per user.
// The gateway only ever returns the signed-in user's own chats.
import { apiJson } from './apiClient';

const BASE = '/api/v1/conversations';

/** Most recent conversations with their messages, newest activity first. */
export async function listConversations() {
  const { items } = await apiJson(`${BASE}?limit=200`);
  return items;
}

/** Create or replace one conversation. The id is chosen by the client. */
export function saveConversation(chat) {
  const { id, title, createdAt, updatedAt, messages } = chat;
  return apiJson(`${BASE}/${encodeURIComponent(id)}`, { method: 'PUT', body: { title, createdAt, updatedAt, messages } });
}

export function deleteConversation(id) {
  return apiJson(`${BASE}/${encodeURIComponent(id)}`, { method: 'DELETE' });
}

export function deleteAllConversations() {
  return apiJson(BASE, { method: 'DELETE' });
}

// Admin panel API (gateway: /api/v1/admin/*, admin role only). Provider API keys are never sent
// or received here: a model only names a server-side environment variable.
import { apiJson } from './apiClient';

const BASE = '/api/v1/admin';

function query(params = {}) {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') search.set(key, value);
  });
  const text = search.toString();
  return text ? `?${text}` : '';
}

const send = (method, path, body) => apiJson(`${BASE}${path}`, { method, body });

export const getOverview = () => send('GET', '/overview');
export const getProviders = () => send('GET', '/providers');

export const listUsers = (params) => send('GET', `/users${query(params)}`);
export const createUser = (body) => send('POST', '/users', body);
export const updateUser = (id, body) => send('PATCH', `/users/${id}`, body);
export const deleteUser = (id) => send('DELETE', `/users/${id}`);
export const listUserModels = (id) => send('GET', `/users/${id}/models`);
export const grantModel = (userId, modelId, body = {}) => send('PUT', `/users/${userId}/models/${modelId}`, body);
export const revokeModel = (userId, modelId) => send('DELETE', `/users/${userId}/models/${modelId}`);

export const listModels = () => send('GET', '/models');
export const createModel = (body) => send('POST', '/models', body);
export const updateModel = (id, body) => send('PUT', `/models/${id}`, body);
export const deleteModel = (id) => send('DELETE', `/models/${id}`);
export const testModel = (id) => send('POST', `/models/${id}/test`);
export const listModelAccess = (id) => send('GET', `/models/${id}/access`);

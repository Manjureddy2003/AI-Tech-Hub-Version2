const defaultApiBaseUrl =
  typeof window === 'undefined'
    ? 'http://localhost:8000'
    : `${window.location.protocol}//${window.location.hostname}:8000`;

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || defaultApiBaseUrl
).replace(/\/$/, '');

const AUTH_STORAGE_KEY = 'ai-career-hub-auth-token';


async function requestJson(path, options = {}) {
  const token = localStorage.getItem(AUTH_STORAGE_KEY) || '';
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options.headers || {}),
    },
  });

  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }

  if (!response.ok) {
    const detail = data?.detail || data?.error || `Request failed with ${response.status}`;
    throw new Error(detail);
  }

  return data;
}


export async function getJson(path) {
  return requestJson(path);
}


export async function postJson(path, body = {}) {
  return requestJson(path, {
    method: 'POST',
    body: JSON.stringify(body),
  });
}


export async function putJson(path, body = {}) {
  return requestJson(path, {
    method: 'PUT',
    body: JSON.stringify(body),
  });
}


export async function patchJson(path, body = {}) {
  return requestJson(path, {
    method: 'PATCH',
    body: JSON.stringify(body),
  });
}


export async function deleteJson(path) {
  return requestJson(path, {
    method: 'DELETE',
  });
}

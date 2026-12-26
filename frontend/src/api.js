export const API = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '')
export const WS = (import.meta.env.VITE_WS_BASE_URL || API.replace(/^http/, 'ws')).replace(/\/$/, '')

export async function request(path, { token, body, method = body ? 'POST' : 'GET' } = {}) {
  const response = await fetch(API + '/api' + path, {
    method,
    headers: {
      ...(body ? { 'Content-Type': 'application/json' } : {}),
      ...(token ? { Authorization: 'Bearer ' + token } : {}),
    },
    ...(body ? { body: JSON.stringify(body) } : {}),
  })
  const data = await response.json()
  if (!response.ok) {
    const message = typeof data.detail === 'string' ? data.detail : 'Please check your input.'
    const error = new Error(message)
    error.status = response.status
    throw error
  }
  return data
}

export function readStorage(key, fallback) {
  try {
    const value = localStorage.getItem(key)
    return value ? JSON.parse(value) : fallback
  } catch { return fallback }
}

export function writeStorage(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value)) } catch { /* Storage may be disabled. */ }
}

const BASE = import.meta.env.VITE_API_BASE || 'http://127.0.0.1:5000'

async function getJson(path) {
  const res = await fetch(`${BASE}${path}`)
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error(body.error || `${res.status} ${res.statusText}`)
  }
  return res.json()
}

export function getStats() {
  return getJson('/api/stats')
}

export function search(query, page = 1) {
  return getJson(`/api/search?q=${encodeURIComponent(query)}&page=${page}`)
}

export function getClusters() {
  return getJson('/api/clusters')
}

export function getStatus() {
  return getJson('/api/status')
}

export async function assignCluster(text) {
  const res = await fetch(`${BASE}/api/cluster`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text }),
  })
  const body = await res.json()
  if (!res.ok) throw new Error(body.error || `${res.status} ${res.statusText}`)
  return body
}

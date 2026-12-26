const CACHE_NAME = 'krikbuzz-live-v1'
const SHELL_ASSETS = ['/', '/index.html', '/manifest.json', '/icon.svg']

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(SHELL_ASSETS)).then(() => self.skipWaiting()),
  )
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  )
})

self.addEventListener('fetch', (event) => {
  const { request } = event
  if (request.method !== 'GET') return
  const url = new URL(request.url)

  // Network-First with Cache-Fallback for match scorecards and the app shell.
  const isMatchApi = url.pathname.startsWith('/api/matches') && !url.pathname.includes('/chat')
  const isSameOrigin = url.origin === self.location.origin
  if (!isSameOrigin && !isMatchApi) return

  event.respondWith(
    fetch(request)
      .then((response) => {
        if (response.ok && (isMatchApi || isSameOrigin)) {
          const copy = response.clone()
          caches.open(CACHE_NAME).then((cache) => cache.put(request, copy)).catch(() => {})
        }
        return response
      })
      .catch(() => caches.match(request).then((cached) => cached || (request.mode === 'navigate' ? caches.match('/index.html') : Response.error()))),
  )
})

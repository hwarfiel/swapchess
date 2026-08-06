const CACHE_NAME = 'swapchess-cache-v3';
const urlsToCache = [
  '/',
  '/manifest.json',
  '/script.js',
  '/static/stylesheet.css',
  '/static/content.css',
  '/static/logo.png',
];

// Files that exist for crawlers and ad networks. They must always reflect what
// the server currently says, so they never go through the cache.
const BYPASS_PATHS = ['/ads.txt', '/robots.txt', '/sitemap.xml'];

// Install: pre-cache the app shell. Use individual requests via allSettled so
// one failure doesn't reject the whole install (addAll is all-or-nothing).
self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE_NAME).then(cache =>
      Promise.allSettled(urlsToCache.map(url => cache.add(url)))
    ).then(() => self.skipWaiting())
  );
});

// Activate: drop old caches.
self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys().then(keys =>
      Promise.all(keys.filter(k => k !== CACHE_NAME).map(k => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

// Fetch strategy:
//  - Never touch API calls, WebSocket upgrades, or cross-origin requests —
//    always go to the network.
//  - Everything else: network-first, falling back to cache when offline.
self.addEventListener('fetch', event => {
  const { request } = event;
  const url = new URL(request.url);

  if (request.method !== 'GET' || url.origin !== self.location.origin ||
      url.pathname.startsWith('/api/') || url.pathname.startsWith('/ws/') ||
      BYPASS_PATHS.indexOf(url.pathname) !== -1) {
    return; // let the browser handle it normally
  }

  event.respondWith(
    fetch(request)
      .then(response => {
        const copy = response.clone();
        caches.open(CACHE_NAME).then(cache => cache.put(request, copy)).catch(() => {});
        return response;
      })
      .catch(() => caches.match(request).then(r => r || caches.match('/')))
  );
});

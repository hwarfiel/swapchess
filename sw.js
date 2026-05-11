const CACHE_NAME = 'my-site-cache-v1';
const urlsToCache = [
  '/',
  '/static/stylesheet.css',
];

// 1. Install Event: Caches your core files
self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then(cache => cache.addAll(urlsToCache))
  );
});

// 2. Activate Event: Cleans up old caches
self.addEventListener('activate', event => {
  console.log('Service Worker activated');
});

// 3. Fetch Event: Intercepts network requests to serve cached content
self.addEventListener('fetch', event => {
  event.respondWith(
    caches.match(event.request)
      .then(response => response || fetch(event.request))
  );
});

if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js')
      .then(reg => console.log('Service Worker registered!', reg))
      .catch(err => console.log('Registration failed:', err));
  });
}

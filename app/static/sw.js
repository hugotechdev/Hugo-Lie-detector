const CACHE = 'tia-shell-v5-4-1';
self.addEventListener('install', e =>
  e.waitUntil(
    caches
      .open(CACHE)
      .then(c =>
        c.addAll([
          '/assets/style.css?v=5.4.1',
          '/assets/app.js?v=5.4.1',
          '/assets/camera.js?v=5.4.1',
          '/assets/device.js?v=5.4.1',
          '/assets/conversation.js?v=5.4.1',
          '/assets/live-pcm.js?v=5.4.1',
          '/assets/icon.png?v=5.4.1',
          '/assets/icon-512.png?v=5.4.1',
          '/assets/manifest.webmanifest?v=5.4.1'
        ])
      )
      .then(() => self.skipWaiting())
  )
);
self.addEventListener('activate', e =>
  e.waitUntil(
    caches
      .keys()
      .then(keys => Promise.all(keys.filter(k => k !== CACHE && k.startsWith('tia-shell')).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  )
);
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (
    e.request.method === 'GET' &&
    u.origin === self.location.origin &&
    u.pathname.startsWith('/assets/') &&
    u.pathname !== '/assets/sw.js'
  ) {
    e.respondWith(fetch(e.request).catch(() => caches.match(e.request)));
  }
});

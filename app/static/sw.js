const CACHE='tia-shell-v2-0-2';
self.addEventListener('install',e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(['/assets/style.css?v=2.0.2','/assets/app.js?v=2.0.2','/assets/icon.png','/assets/icon-512.png','/assets/manifest.webmanifest'])).then(()=>self.skipWaiting())));
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k!==CACHE&&k.startsWith('tia-shell')).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',e=>{const u=new URL(e.request.url);if(e.request.method==='GET'&&u.origin===self.location.origin&&u.pathname.startsWith('/assets/')&&u.pathname!=='/assets/sw.js'){e.respondWith(fetch(e.request).catch(()=>caches.match(e.request)));}});

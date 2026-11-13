/* Metis service worker.
   It exists so Chrome offers "Install app" and so the installed app shows a clear offline
   page instead of the browser error. It does NOT cache anything: an earlier portal worker
   froze an old app.js into its cache and kept serving it after deploy, and API responses
   are per-user data that must never be stored. Page loads go to the network first; only
   when the network fails is the built-in offline page shown. Every other request (API calls,
   POSTs, assets) is left to the browser untouched. */
const OFFLINE_HTML = `<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#141311"><title>Metis — offline</title>
<style>body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;
background:#141311;color:#f5f5f4;font:16px system-ui,sans-serif;text-align:center}
main{max-width:22rem;padding:1.5rem}h1{color:#f59e0b;margin:0 0 .5rem}
p{color:#a8a29e}button{margin-top:1rem;padding:.6rem 1.2rem;border-radius:.5rem;
border:1px solid #f59e0b;background:transparent;color:#f5f5f4;font:inherit}</style></head>
<body><main><h1>Metis</h1><p>Metis can't be reached right now. Check that Tailscale is
connected, then try again.</p><button onclick="location.reload()">Retry</button></main>
</body></html>`;

self.addEventListener("install", function (event) {
  event.waitUntil(self.skipWaiting());
});

self.addEventListener("activate", function (event) {
  event.waitUntil(
    caches.keys()
      .then(function (keys) { return Promise.all(keys.map(function (key) { return caches.delete(key); })); })
      .then(function () { return self.clients.claim(); })
  );
});

self.addEventListener("fetch", function (event) {
  const request = event.request;
  if (request.method !== "GET" || request.mode !== "navigate") {
    return;
  }
  event.respondWith(
    fetch(request).catch(function () {
      return new Response(OFFLINE_HTML, {
        status: 503,
        headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" }
      });
    })
  );
});

/* MediCare service worker — makes the site installable + gives an offline screen.
   Health data (/api/*) is NEVER cached: it always goes straight to the network. */
const VERSION = "mc-v1";
const SHELL = [
  "/offline",
  "/static/css/style.css",
  "/static/img/logo.svg",
  "/static/img/icon-192.png",
];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== location.origin) return;

  // Pages: always fresh from network; offline → friendly screen
  if (req.mode === "navigate") {
    e.respondWith(fetch(req).catch(() => caches.match("/offline")));
    return;
  }

  // Static files: serve cached copy instantly, refresh it in the background
  if (url.pathname.startsWith("/static/")) {
    e.respondWith(
      caches.open(VERSION).then(async (cache) => {
        const hit = await cache.match(req);
        const net = fetch(req).then((res) => {
          if (res.ok) cache.put(req, res.clone());
          return res;
        }).catch(() => hit);
        return hit || net;
      })
    );
  }
  // everything else (API) → browser default, no caching
});
const CACHE_NAME = "jhonreal-shell-v12";
const OFFLINE_SHELL_URL = "/assets/offline.html?v=20261230-m6-5";
const APP_ASSETS = [
  "/assets/css/custom.css?v=20261230-m6-5",
  "/assets/icons/cashbook.svg",
  "/assets/icons/cashbook-192.png",
  "/assets/icons/cashbook-512.png",
  "/assets/manifest.webmanifest?v=20261230-m6-5",
  "/assets/js/pwa.js?v=20261230-m6-5",
  OFFLINE_SHELL_URL,
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE_NAME).then((cache) => cache.addAll(APP_ASSETS)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))),
    ),
  );
  self.clients.claim();
});

self.addEventListener("message", (event) => {
  if (event.data?.type === "SKIP_WAITING") self.skipWaiting();
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== self.location.origin) return;
  if (event.request.mode === "navigate" && url.pathname === "/workspace") {
    event.respondWith(
      fetch(event.request).catch(async () => {
        const cache = await caches.open(CACHE_NAME);
        return (await cache.match(OFFLINE_SHELL_URL)) || Response.error();
      }),
    );
    return;
  }
  if (!url.pathname.startsWith("/assets/")) return;

  const isVersionedAsset = url.searchParams.has("v");
  event.respondWith((async () => {
    if (isVersionedAsset) {
      const cache = await caches.open(CACHE_NAME);
      try {
        const response = await fetch(event.request, { cache: "reload" });
        if (response.ok) await cache.put(event.request, response.clone());
        return response;
      } catch {
        const cached = await cache.match(event.request) || await caches.match(url.pathname);
        return cached || new Response("This app asset is not available offline.", {
          status: 503,
          headers: { "Content-Type": "text/plain; charset=utf-8" },
        });
      }
    }
    return (await caches.match(event.request)) || fetch(event.request);
  })());
});

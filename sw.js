const CACHE_NAME = "my-ai-office-pwa-v2";
const STATIC_ASSETS = [
  "./",
  "./index.html",
  "./manifest.json",
  "./gas-adapter.js",
  "./bg-am.jpg",
  "./bg-pm.jpg",
  "./bg-night.jpg",
  "./bg-rain.jpg",
  "./bg-snow.jpg",
  "./chars/grok.webp",
  "./chars/muse.webp",
  "./v4/grok-idle.webp",
  "./v4/muse-idle.webp",
  "./icon-192.png",
  "./icon-512.png"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) =>
      /* 한 파일이 실패해도 나머지는 캐시한다 */
      Promise.all(STATIC_ASSETS.map((u) => cache.add(u).catch(() => {})))
    ).catch(() => {})
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const url = event.request.url;
  /* 실시간 데이터·날씨 API 는 캐시하지 않는다 */
  if (url.includes("script.google.com") || url.includes("script.googleusercontent.com")
    || url.includes("api.open-meteo.com")
    || /\/api\/(refresh|pipe)$/.test(url)) {
    return;
  }
  event.respondWith(
    fetch(event.request).catch(() => caches.match(event.request))
  );
});

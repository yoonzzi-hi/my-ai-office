/* MY AI OFFICE v9.0 — service worker
 *
 * Cache policy (reconstruction-plan §5.5 + claude-design §0-4):
 *   - every cache this worker creates is named  my-ai-office-pwa-v9-<build>
 *   - activate only deletes caches that start with that same prefix
 *     (CacheStorage is shared per origin — v8.4's my-ai-office-pwa-v6 cache and
 *     any other repository on the same github.io account are left untouched)
 *   - install is all-or-nothing: the whole v9 manifest must succeed or the old
 *     version keeps running
 *   - GAS (script.google.com / googleusercontent.com) and /api/(refresh|pipe)
 *     requests are never intercepted or cached
 *   - preview paths containing /proto- (e.g. /my-ai-office/proto-v91/) are never
 *     intercepted or cached: they must always come straight from the network
 */
const PREFIX = 'my-ai-office-pwa-v9-';
const MANIFEST_URL = 'data/v9/cache-manifest.json';
// build marker — bumped together with data/v9/cache-manifest.json so a new
// build also re-installs this worker (a byte-identical sw.js is never re-run)
const BUILD = '934d2e58b3';
let CACHE_NAME = PREFIX + BUILD;

self.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    const res = await fetch(MANIFEST_URL, { cache: 'no-store' });
    if (!res.ok) throw new Error('v9 manifest ' + res.status);
    const manifest = await res.json();
    // sw.js 와 매니페스트의 빌드가 어긋나면 설치하지 않는다(둘을 함께 올리는 규칙)
    if (manifest.build !== BUILD) throw new Error('v9 build mismatch ' + manifest.build + ' != ' + BUILD);
    CACHE_NAME = PREFIX + manifest.build;
    const cache = await caches.open(CACHE_NAME);
    // HTTP 캐시의 옛 사본을 새 캐시에 담지 않도록 reload 로 받는다(A2)
    await cache.addAll(manifest.files.map((f) => new Request(f, { cache: 'reload' })));
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    const mine = keys.filter((k) => k.startsWith(PREFIX));
    await Promise.all(mine.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)));
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (url.hostname === 'script.google.com' || url.hostname.indexOf('googleusercontent.com') !== -1) return;
  if (/\/api\/(refresh|pipe)$/.test(url.pathname)) return;
  // /proto- 미리보기 경로는 서비스 워커가 절대 가로채거나 캐시하지 않는다(항상 최신 네트워크 응답)
  if (url.pathname.indexOf('/proto-') !== -1) return;

  event.respondWith((async () => {
    const cache = await caches.open(CACHE_NAME);
    const hit = await cache.match(req, { ignoreSearch: true });
    if (hit) return hit;
    try {
      const res = await fetch(req);
      if (res && res.ok) cache.put(req, res.clone());
      return res;
    } catch (err) {
      // 문서 탐색일 때만 index.html 로 떨어뜨린다 — 이미지·JSON 요청에 HTML을 주면
      // 디코딩 오류가 나고 그 오류가 캐시에 남는다(A3)
      if (req.mode === 'navigate') {
        const fallback = await cache.match('index.html');
        if (fallback) return fallback;
      }
      throw err;
    }
  })());
});

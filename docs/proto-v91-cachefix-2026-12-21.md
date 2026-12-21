# proto-v91 서비스 워커 캐시 우회 + v4 즉시 확인 경로 (2026-12-21)

## 원인
사용자 실기기 영상에서 상단 배지가 `v9.1-proto-p1` · `5FPS` · `keyboard (747, 333.5)`(v1)로 표시됨.
`/my-ai-office/` 스코프 `sw.js`가 `/proto-v91/` 요청까지 가로채 `cache.match(req, { ignoreSearch: true })`로
캐시 우선 응답했고, 첫 방문 때 저장된 v1 `index.html`·`layout.json`·에셋이 `?ts=`·`?v=`와 무관하게 계속 반환됨.

## 수정 (운영 v9.0 앱 UI/로직/에셋 무변경)
1. `sw.js`
   - fetch 핸들러의 `/api/(refresh|pipe)$/` 체크 바로 아래에
     `if (url.pathname.indexOf('/proto-') !== -1) return;` 추가 — `/proto-` 미리보기는 서비스 워커가 절대 가로채거나 캐시하지 않음.
   - `BUILD` `ecf97bc899` → **`579db8c266`**, `data/v9/cache-manifest.json` `build` 동일 갱신(135 files).
     새 워커 activate 시 기존 `my-ai-office-pwa-v9-ecf97bc899` 캐시 삭제 + `skipWaiting`/`clients.claim`.
   - `tools/build_cache_manifest.py`가 매니페스트 파일들에 더해 `sw.js`(BUILD 줄 정규화)도 해시에 포함하도록 변경
     → 워커 정책 변경만으로도 빌드가 바뀌고, 재실행 시 같은 해시(멱등).
2. `proto-v91/index.html`
   - `ASSET_VER = 'fix4'` — `loadImage()` 이미지 URL과 `layout.json` 요청에 `?v=fix4` 부여(HTTP 캐시 우회).
3. `proto-v91-v4/`
   - `proto-v91/` v4 내용물의 동일 정적 미러. 구 SW(`ecf97bc899`)가 제어 중인 폰의 첫 클릭에서도
     새 경로라 캐시 미스 → 바로 v4 표시.
   - 열기: `https://yoonzzi-hi.github.io/my-ai-office/proto-v91-v4/`

## 검증 (`qa/proto-v4-cachefix-verify-{local,live}.json`, 스크린샷 `downloads/v91-sw-cache-fix-2026-12-21/`)
- **로컬 구 SW 재현**: HEAD(구 `sw.js` `ecf97bc899`) + v1 `proto-v91/`(커밋 `2ed4bde`)로 구 SW가 v1을 캐시
  → 배지 `v9.1-proto-p1`·`5fps`·`center (747, 333.5)` 재현 확인.
- **배포 전환(같은 브라우저·구 SW 제어 중)**: `proto-v91-v4/` 첫 방문 → `v9.1-proto-p1-fix4`·`8fps`·keyboard x=728,y=320 정상.
- **새 SW 활성화**: 구 캐시 `ecf97bc899` 삭제, `my-ai-office-pwa-v9-579db8c266`만 남음 → `proto-v91/` 재방문 시 v4 정상,
  `fromServiceWorker=false`, 새 캐시에 `/proto-` URL 0건.
- **라이브(GitHub Pages)**: 구 캐시 이름에 오염 항목을 심은 뒤 본앱 로드 → 새 SW 활성·구 캐시 삭제 확인.
  `proto-v91-v4/`·`proto-v91/` 모두 `proto-v91 · v9.1-proto-p1-fix4 (2026-12-21)` · `playing 8fps` ·
  `keyboard center (746.85, 329.28)`(layout `keyboard` x=728, y=320) · 콘솔/페이지 오류 0 · 4xx/5xx 0.

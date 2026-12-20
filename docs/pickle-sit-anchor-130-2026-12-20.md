# MY AI OFFICE v9.0 — 피클 `sit` 앵커 [128,130] 추가 하향 (2026-12-20 3차)

사용자 실기기 확인 뒤 요청:

> "피클 더 내려줘"

직전 라운드([hud-footer-2026-12-20.md](hud-footer-2026-12-20.md), sit anchor `162→[128,150]`, `v9-actors-007`, 빌드 `8146608114`)에 이은 3차 보정이다.
(`archive/v8.4`, `archive/v9.1` 브랜치·태그는 건드리지 않음 · `rebuild/v9.0` 과 `main` 만 갱신)

---

## 1. 피클 `sit` 앵커 `[128,150] → [128,130]`

- `data/v9/actors.json` — `pickle.poses.sit.SW.anchor` **`[128, 150]` → `[128, 130]`**
  - `actorsVersion`: `v9-actors-007` → **`v9-actors-008`**
  - `anchorNote` 갱신: 스프라이트 하단(192)보다 62px 위 = 몸통이 좌석 안으로 **24.18px** 들어감
  - 나머지 7명(`boss`·`wife`·`gpt`·`gemini`·`claude`·`grok`·`muse`) sit anchor `[128,190]` 불변
  - 피클 `sit.headAnchor [128,28]`·`walk` 4방향·`idle`·에셋 PNG 변경 없음
- `drawRect.y = seat.contact.y − anchor.y × 0.39` → 150→130 으로 스프라이트가 **7.80px 더 아래**로 내려간다.

### 실측 (`ai_desk_1:seat_1` · 논리 1200×800 캔버스 px)

| 요소 | 화면 y | 비고 |
|---|---|---|
| 좌석 hip line (`seat.contact.y`) | 308.53 | 불변 |
| chair-seat 레이어 | 330 – 347 | order `chair-back → actor → chair-seat → desk` |
| 좌석 바닥선 (`seat.screenGround.y`) | 338.32 | 불변 |
| 이전 스프라이트 하단 (anchor 150) | 324.91 | chair-seat 위 5.09px · 바닥선 위 13.41px → 떠 보임 |
| **새 스프라이트 하단 (anchor 130)** | **332.71** | `308.53 + (192−130)×0.39` · chair-seat(330~347) 안 2.71px · 바닥선 위 5.61px |

- `seatChecks(pickle)`: `floatingPx 0` · `sitSinkPx 24.18` · `footExposurePx 0` · `orderOK true` · `cycles 0` · `duplicateRender 0` — **pass**
- 8인 `seatChecks` 전원 pass (나머지 7명 `sitSinkPx 0`)

### 126~132 후보 클로즈업 비교 (3배 확대 · 로컬)

| anchor | 스프라이트 하단 | sitSinkPx | 판독 |
|---|---|---|---|
| 150 (이전) | 324.91 | 16.38 | 몸통 아랫부분·발이 좌판 위로 드러나 떠 보임 |
| 132 | 331.93 | 23.40 | 좌판 안에 닿으나 아랫부분이 아직 살짝 위 |
| **130 (채택)** | **332.71** | **24.18** | 아랫부분이 좌판(330~) 안에 닿고 책상 뒤로 자연스럽게 들어감 · 얼굴·태블릿이 책상에 묻히지 않음 |
| 128 | 333.49 | 24.96 | 태블릿·손 아랫부분이 책상 상판에 닿기 시작 |
| 126 | 334.27 | 25.74 | 태블릿·손이 책상 상판 뒤로 더 파묻힘 |

→ 얼굴·태블릿이 책상/모니터에 어색하게 파묻히지 않으면서 좌판에 확실히 닿는 **`[128,130]`** 채택.
(회의 단체석 `collab_table:seat_tl` 에서도 150 대비 의자 안으로 더 들어가 앉은 모습 확인)

## 2. 검증 스크립트 기준값 갱신

- `tools/run_pickle_sit_stroll_test.py` — anchor `[128,130]` · `actorsVersion v9-actors-008` · `sitSinkPx 24.18` (±0.3) · check 이름 `static_pickleAnchor130`·`static_actorsVersion008`·`pickleSink24_2`·`actorsVersion008`·`liveActors008`
- `tools/run_hud_footer_test.py` — 같은 기준값 갱신 (`static_pickleAnchor130`·`static_actorsVersion008`·`pickleSink24_2`·`actorsVersion008`·`liveActors008`)
- `tools/run_v93_pickle_test.py` — 하드코딩 `actorsVersion` `v9-actors-007` → `v9-actors-008`

## 3. 서비스워커 · 캐시 빌드

- `tools/build_cache_manifest.py` 재실행 → `data/v9/cache-manifest.json` **build `2a8dbbf2c5` · 97 files** (추가·삭제 파일 없음)
- `sw.js` `const BUILD = '2a8dbbf2c5'` (매니페스트 build 와 일치)

## 4. 검증 결과

| 항목 | 로컬 | 라이브 (GitHub Pages) |
|---|---|---|
| `run_hud_footer_test.py` | **44 / 44** (`ok: true`) | **47 / 47** (`ok: true`) |
| `run_pickle_sit_stroll_test.py` | **37 / 37** (`ok: true`) | **40 / 40** (`ok: true`) |
| `run_v93_pickle_test.py` | **28 / 28** (`ok: true`) | **34 / 34** (`ok: true`) |
| 정적 | actorsVersion `v9-actors-008` · pickle anchor `[128,130]` · 나머지 7명 `[128,190]` · BUILD==manifest `2a8dbbf2c5` · 97 files | 라이브 `sw.js`/매니페스트 `2a8dbbf2c5` · `actors.json` `v9-actors-008` · anchor `[128,130]` |
| 좌석 검사 8인 | 8/8 pass · 피클 부양 0 · `sitSinkPx 24.18` · 발 노출 0 · orderOK · cycles 0 · 중복 0 | 동일 (데스크톱 1280×1000 · 모바일 390×844 DPR2) |
| 하단 표시창(8인 착석) | 아래 8/8 · 겹침 0 · 밖 0 · 캐릭터 가림 0 | 동일 |
| 산책·걷기 | 4방향 SW/SE/NW/NE · 프레임 0~3 · 복귀 seated · seatChecks pass | 동일 |
| 캐시 | — | 새 컨텍스트에서 `my-ai-office-pwa-v9-2a8dbbf2c5` 생성 (데스크톱·모바일) |
| 오류 | 콘솔 0 · 페이지 오류 0 · 요청 실패 0 · HTTP 4xx/5xx 0 | 동일 (데스크톱·모바일) |

결과 JSON: `qa/evidence/hud-footer-test-results.json` · `hud-footer-live-check.json` · `pickle-stroll-test-results.json` · `pickle-stroll-live-check.json` · `v93-pickle-test-results.json` · `v93-pickle-live-check.json`

### 스크린샷 (`qa/evidence/`)

- `hud-footer-live-{desktop|mobile}-pickle-sit.png` — 라이브 피클 `sit` `[128,130]` 클로즈업 (3배 확대)
- `hud-footer-live-{desktop|mobile}-page-seated.png` — 라이브 전체 화면 (8인 착석)
- `hud-footer-live-{desktop|mobile}-canvas-seated.png` · `-ai-desks-2x.png` — 라이브 캔버스 전체 · AI 책상 6인 확대
- `pickle-stroll-live-{desktop|mobile}-pickle-sit.png` · `-page-sit.png` — 라이브 산책 테스트의 sit 클로즈업 · 전체 화면
- 위 파일들의 로컬(`hud-footer-local-*` · `pickle-stroll-local-*` · `v93-pickle-local-*`) 대응본도 같은 anchor 로 갱신
- 후보 비교 이미지(작업용, 레포 밖): `work/v90/tmp/anchor-probe/` (`anchor-{150,132,130,128,126}.png`, `compare.png`, `compare_zoom.png`, `meeting-{150,130}.png`)

## 5. 배포 · 라이브 확인

- 커밋 `1a808d0 fix(v9.0): 피클 sit 앵커 [128,130](v9-actors-008) 추가 하향 + 캐시 빌드 2a8dbbf2c5`
- 푸시: `origin/rebuild/v9.0`, `origin/main` 동일 커밋 · `archive/v8.4`(`420b263`) · `archive/v9.1`(`6a9a51b`) 무변경
- GitHub Pages(`https://yoonzzi-hi.github.io/my-ai-office/`): 라이브 `sw.js` BUILD **`2a8dbbf2c5`** == `cache-manifest.json` build (97 files) · `data/v9/actors.json` `actorsVersion` **`v9-actors-008`** · pickle `sit` anchor **[128,130]**
- 라이브 검증: `tools/run_hud_footer_test.py --live` **47 / 47** · `tools/run_pickle_sit_stroll_test.py --live` **40 / 40** · `tools/run_v93_pickle_test.py --live` **34 / 34**

### 실기기(안드로이드) 확인 대기

자동 라이브 검증(데스크톱 1280×1000 · 모바일 390×844 DPR2)은 통과했지만, 최종 판정은 사용자 실기기 캡처 기준이므로
**실기기에서 피클 앉기 위치가 확인되기 전까지는 '수정 배포 및 실기기 검증 대기'** 상태로 둔다.

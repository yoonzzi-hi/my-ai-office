# MY AI OFFICE v9.0 — 피클 sit 앵커 [128,150] + 이름·상태 표시창 하단 이동 (2026-12-20 2차)

> 후속 3차(2026-12-20): [pickle-sit-anchor-130-2026-12-20.md](pickle-sit-anchor-130-2026-12-20.md) — 피클 `sit` anchor 를 `[128,150]` 에서 `[128,130]`(`v9-actors-008`, 빌드 `2a8dbbf2c5`)으로 더 내렸습니다. 이 문서의 150 앵커 기준값은 3차로 대체되었습니다.

사용자 실기기 확인 뒤 수정 요청:

> "피클 sit 앵커를 좀 더 조정해야할 것 같아 여전히 의자에 앉는게 아니고 떠있는 것 같아 [128,150] 정도로 조정해보자
> 그리고 케릭터들 상단에 이름과상태 표시창을 상단이 아니고 하단으로 변경하면 좋겠어 책상에 모두 착석했을 때 상태창이 뒷쪽케릭터들을 가려"

직전 라운드([pickle-sit-stroll-2026-12-20.md](pickle-sit-stroll-2026-12-20.md), sit anchor `190→162`)에 이은 2차 보정이다.
(`archive/v8.4`, `archive/v9.1` 브랜치·태그는 건드리지 않음 · `rebuild/v9.0` 과 `main` 만 갱신)

---

## 1. 피클 `sit` 앵커 `162 → [128, 150]`

- `data/v9/actors.json` — `pickle.poses.sit.SW.anchor` **`[128, 162]` → `[128, 150]`**
  - `actorsVersion`: `v9-actors-006` → **`v9-actors-007`**
  - `anchorNote` 갱신: 스프라이트 하단(192)보다 42px 위 = 몸통이 좌석 안으로 **16.38px** 들어감
  - 나머지 7명(`boss`·`wife`·`gpt`·`gemini`·`claude`·`grok`·`muse`) sit anchor `[128,190]` 불변
  - 피클 `sit.headAnchor [128,28]`·`walk` 4방향·`idle`·에셋 PNG 변경 없음
- `drawRect.y = seat.contact.y − anchor.y × 0.39` → 162→150 으로 스프라이트가 **4.68px 더 아래**로 내려간다.
  - `ai_desk_1:seat_1`: `contact.y 308.53` · 좌석 바닥선(`screenGround.y`) **338.32** · chair-seat 레이어 330–347 · desk 296–380
  - 피클 스프라이트 하단 = `308.53 + (192−150)×0.39 = 324.91` → chair-seat(330–) 바로 위, desk 뒤로 몸통이 들어가 책상에 앉은 모습
  - `seatChecks(pickle)`: `floatingPx 0` · `sitSinkPx 16.38` · `footExposurePx 0` · `orderOK true` · `cycles 0` · `duplicateRender 0` — **pass**
  - 8인 `seatChecks` 전원 pass (나머지 7명 `sitSinkPx 0`)

## 2. 이름·상태 표시창 상단 → 하단 이동 (`engine/renderer.js` `drawHUD`)

### 배치 규칙

| 요소 | 이전 | 이후 |
|---|---|---|
| 이름+상태 배지(데스크톱·모바일 보드 접힘) | `headAnchor` 위 `py = hy − 16 − 8` | **발끝/좌석 바닥선(`u.groundScreenY`) 아래 `+4px`** (`HUD_FOOT_GAP`) |
| 모바일 컴팩트 상태 점(17×17) | 머리 위 `hy − 17 − 4` | **같은 하단 기준선 아래 `+4px`** |
| 말풍선(수다·업무·산책) | 이름표 위로 쌓임(이름표가 내려가면 같이 내려감) | **기존처럼 머리 위(`headAnchor` 위 `4px`)** — 이름표와 분리 (`HUD_HEAD_GAP`) |

- 하단 기준선 `fy = u.groundScreenY`: 앉기 = 좌석 바닥선(`seat.screenGround.y`, 의자·스툴·벤치 바닥), 서기/걷기 = 발끝 접지점(`toScreen(actor.x, actor.y).y`)
- 가로 중심 `fx = drawRect.x + pose.anchor[0] × scale`

### 겹침 회피 (뒤쪽·앞쪽 캐릭터 가림 방지)

등각 2줄 책상 배치에서는 뒤줄(피클·GPT)의 발밑이 앞줄(클로드·그록)의 머리와 겹친다.
그래서 하단 표시창은 ① 이미 그린 HUD 박스(이름표·말풍선) ② **모든 캐릭터의 현재 프레임 불투명 실루엣(`u.screen`)**
③ 캔버스 밖(여백 4px) 과 겹치지 않는 가장 가까운 자리를 고른다.

- `HUD_FOOT_OFFSETS`: `dx −96..+96 · dy 0..+64`(4px 간격) 후보를 비용 `|dx| + dy×2.0` 순으로 시도 → **가로 이동 우선, 다음 아래로**
- 가로로 밀어 낸 이름표(`footDx ≠ 0`)는 자기 캐릭터 쪽을 가리키는 **위쪽 쐐기 꼬리**(4.5px)를 단다
- 말풍선은 머리 위에서 시작해 다른 HUD 박스와 겹치면 9px씩 위로 밀어 올린다(기존 규칙 유지, 이제 이름표는 아래에 있어 서로 분리)

### 8인 착석 시 실제 배치 (논리 1200×800 · 라이브 실측)

| 캐릭터 | 이름표 박스 (x, y, w×h) | 기준선 `groundScreenY` | 이동 (dx, dy) | 비고 |
|---|---|---|---|---|
| 윤찌(boss) | 549, 272 · 36×16 | 267.9 | 0, 0 | 책상 오른쪽 아래 |
| 은진(wife) | 408, 332 · 36×16 | 327.6 | 0, 0 | 책상 아래 |
| 피클(pickle) | 682, 342 · 68×16 | 338.3 | **−44, 0** | 클로드 머리(752–811) 왼쪽으로 비켜 책상 왼쪽 모서리 위 · 꼬리 → |
| GPT | 768, 389 · 69×16 | 368.7 | **−56, +16** | 클로드 몸통 아래·그록(840–) 왼쪽으로 비켜 · 꼬리 → |
| 제미나이 | 901, 413 · 89×16 | 408.9 | +4, 0 | 그록 실루엣(–899)과 2px 여유 |
| 클로드 | 742, 420 · 79×16 | 416.4 | 0, 0 | 책상 아래 |
| 그록 | 836, 453 · 68×16 | 448.9 | 0, 0 | 책상 아래 |
| 뮤즈 | 988, 458 · 68×16 | 454.3 | 0, 0 | 책상 아래 |

- 8개 표시창 서로 겹침 **0** · 캔버스 밖 **0** · 캐릭터 실루엣 가림 **0**
- 모바일 컴팩트 상태 점(17×17): 피클 (735,342) dx −16 · GPT (822,373) dx −28 · 제미나이 (933,413) · 클로드 (773,420) · 그록 (862,453) · 뮤즈 (1013,458) · 윤찌 (559,272) · 은진 (417,332) — 겹침 0 · 가림 0
- 모바일 보드 접힘(캔버스 폭 936 CSS px → 이름+상태 배지): 위 표와 같은 하단 배치(겹침 0 · 가림 0)
- 말풍선 4개 동시: 모두 머리 위(`bubble.y + bubble.h ≤ headAnchor.y`) · 이름표 위치 불변 · 겹침 0
- 산책 중 걷기(정원 부근): 피클 이름표 (486,443) — 발끝 439 아래 · 서기(정지 지점): (582,610) — 발끝 606 아래
- 회의(단체석 6인): 피클 (506,416) −12/+12 · GPT (595,447) 0/+36 · 클로드 (666,446) +28/+12 · 제미나이 (505,450) −4/0 · 그록 (572,473) · 뮤즈 (643,478) +8/0 — 겹침 0 · 가림 0

## 3. 서비스워커 · 캐시 빌드

- `tools/build_cache_manifest.py` 재실행 → `data/v9/cache-manifest.json` **build `8146608114` · 97 files** (추가·삭제 파일 없음)
- `sw.js` `const BUILD = '8146608114'` (매니페스트 build 와 일치)

## 4. 검증 결과

검증 스크립트
- `tools/run_hud_footer_test.py` (신규 · `--live` 로 라이브 모드) → `qa/evidence/hud-footer-test-results.json` · `qa/evidence/hud-footer-live-check.json`
- `tools/run_pickle_sit_stroll_test.py` (기준값 162→150 · 006→007 · `sitSinkPx 16.38` 로 갱신) → `qa/evidence/pickle-stroll-test-results.json` · `pickle-stroll-live-check.json`
- `tools/run_v93_pickle_test.py` (actorsVersion 하드코딩 005→007) → `qa/evidence/v93-pickle-test-results.json`

| 항목 | 로컬 | 라이브 (GitHub Pages) |
|---|---|---|
| `run_hud_footer_test.py` | **44 / 44** (`ok: true`) | **47 / 47** (`ok: true`) |
| `run_pickle_sit_stroll_test.py` | **37 / 37** | **40 / 40** |
| `run_v93_pickle_test.py` | **28 / 28** (이전 26/28 → 버전 하드코딩 해소) | — |
| 정적 | actorsVersion `v9-actors-007` · pickle anchor `[128,150]` · 나머지 7명 `[128,190]` · BUILD==manifest `8146608114` · 97 files · renderer 하단 HUD 코드 | 라이브 `sw.js`/매니페스트 `8146608114` · `actors.json` `v9-actors-007` · anchor `[128,150]` · `engine/renderer.js` 하단 HUD 포함 |
| 좌석 검사 8인 | 8/8 pass · 피클 부양 0 · `sitSinkPx 16.38` · 발 노출 0 · orderOK | 동일 |
| 하단 표시창(8인 착석) | 아래 8/8 · 겹침 0 · 밖 0 · 캐릭터 가림 0 · 이동 최대 dx 56 / dy 16 | 동일 (데스크톱 68×16 배지 · 모바일 컴팩트 17×17 점) |
| 말풍선 | 머리 위 4/4 · 겹침 0 · 이름표 위치 불변 | 동일 |
| 걷기·서기 | 발끝 아래 · 겹침 0 · 가림 0 | 동일 |
| 회의(6인) | 겹침 0 · 가림 0 · 모두 아래 | 동일 |
| 모바일 보드 접힘 | 폭 936 CSS px → 컴팩트 해제(이름+상태 배지) · 아래 8/8 · 겹침 0 · 가림 0 | 동일 |
| 캐시 | — | 새 컨텍스트에서 `my-ai-office-pwa-v9-8146608114` 생성 · 피클 에셋 6개 HTTP 200 (sit 33,274 / idle 54,521 / walk_sw 180,611 / walk_se 189,550 / walk_nw 146,729 / walk_ne 147,827 bytes) |
| 오류 | 콘솔 0 · 페이지 오류 0 · 요청 실패 0 · HTTP 4xx/5xx 0 (데스크톱·모바일) | 동일 |

### 스크린샷 (`qa/evidence/`)

- `hud-footer-{local|live}-{desktop|mobile}-pickle-sit.png` — 피클 `sit` `[128,150]` 클로즈업 (3배 확대)
- `hud-footer-...-canvas-seated.png` · `-page-seated.png` — 8인 착석 전체(하단 이름·상태창)
- `hud-footer-...-ai-desks-2x.png` — AI 책상 6인 2배 확대(하단 이름표·꼬리 판독)
- `hud-footer-...-canvas-bubbles.png` — 말풍선 4개(머리 위 유지) + 하단 이름표
- `hud-footer-...-walk-garden.png` · `-stand-idle.png` · `-canvas-walk.png` · `-canvas-stand.png` — 걷기·서기 중 하단 표시창
- `hud-footer-...-canvas-meeting.png` — 회의(단체석 6인) 하단 표시창
- `hud-footer-local-mobile-page-board-min.png` · `-canvas-board-min.png` — 모바일 보드 접힘(이름+상태 배지) 하단
- `pickle-stroll-{local|live}-...` — 기존 산책·4방향 걷기 증거도 새 anchor·하단 HUD 로 갱신

## 5. 배포 · 라이브 확인

- 커밋 `de1983a fix(v9.0): 피클 sit 앵커 [128,150](v9-actors-007) + 이름·상태 표시창 캐릭터 하단 이동(말풍선은 머리 위 유지) + 캐시 빌드 8146608114`
- 푸시: `origin/rebuild/v9.0`, `origin/main` 동일 커밋 · `archive/v8.4` · `archive/v9.1` 무변경
- GitHub Pages(`https://yoonzzi-hi.github.io/my-ai-office/`): 라이브 `sw.js` BUILD **`8146608114`** == `cache-manifest.json` build (97 files) · `data/v9/actors.json` `actorsVersion` **`v9-actors-007`** · pickle `sit` anchor **[128,150]**
- 라이브 검증: `tools/run_hud_footer_test.py --live` **47 / 47** · `tools/run_pickle_sit_stroll_test.py --live` **40 / 40**

### 실기기(안드로이드) 확인 대기

자동 라이브 검증(데스크톱 1280×1000 · 모바일 390×844 DPR2)은 통과했지만, 최종 판정은 사용자 실기기 캡처 기준이므로
**실기기에서 피클 앉기 위치와 하단 이름·상태 표시창이 확인되기 전까지는 '수정 배포 및 실기기 검증 대기'** 상태로 둔다.

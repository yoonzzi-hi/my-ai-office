# [MY AI OFFICE v9.0 단계 검증보고 — D3 / Phase 1 자산·엔진·lab]

- 작성일(KST): 2026-12-17
- 검증자/담당: 피클 (D3: 에셋 제작·엔진·`lab/phase1.html` 구축 및 실행 검증)
- 브랜치/커밋: `rebuild/v9.0` / 구현 커밋 `ef9540c` (부모 `cc4f7cb` D2 문서 위), 본 보고서는 후속 문서 커밋
- 배포 경로: 없음 — 로컬 정적 서버(`python3 -m http.server`, `lab/phase1.html`) 전용. `main` 미변경.
- 기준 배경·카탈로그·mapVersion·projection-lock:
  - `assets/v9/room-base.png` (1200×800)
  - `v9-catalog-001` (`data/v9/furniture-catalog.json`), `v9-lab-001` (`data/v9/map.json`)
  - `docs/projection-lock.json` — tile **64×32**, origin **(600,154)**, grid **18×18**, `heightPxPerUnit` **96**, 고도 30°·방위 45° 직교(2:1 디메트릭)
- 검증 환경: headless Chromium 159 (Playwright, Linux, software GL) · desktop 1280×900 · mobile 390×844 (DPR 2, `is_mobile`)
- 실기기: **미검증 (검증 대기)** — Android 실기기 시험은 D6

---

## 1. 기능별 상태

| 항목 | 상태 | 증거 |
|---|---|---|
| 2:1 격자 기준 가이드 (1200×800, 64×32, 18×18, 원점 600,154) | **완료** | `assets/v9/guide/2to1-grid-guide.png`, `docs/projection-lock.json`, `qa/evidence/geometry-verification.json` (경사 +0.4985 / −0.4996, 코너 최대 오차 1.08px ≤ 3px) |
| 빈 방 기준판 1장 `assets/v9/room-base.png` (1200×800) | **완료** | ChatGPT 생성(우선 시도) → 4변 실측·호모그래피 락인, `docs/room-geometry.json` (경사 +0.4999…+0.4990 / −0.5004…−0.5002, 코너 최대 오차 **0.65px**) |
| 책상 1세트 파츠 분리 투명 PNG (`chair-back`, `desk-top`, `monitor`) | **완료** | `assets/v9/furniture/desk-a/*.png` (320×256 RGBA), 앵커·바운딩·z순서 `data/v9/furniture-catalog.json`, `docs/asset-manifest.json` |
| 최소 캐릭터 GPT (`idle` 256×256, `walk` 1024×256 4프레임, `sit` 256×256) | **완료** | `assets/v9/actors/gpt/*.png`, `data/v9/actors.json`, `docs/asset-measurements.json` — idle 발 앵커 (128,243)·상단 39·높이 204·중심 127.5 / walk 상단 흔들림 **1px** (39,40,39,40)·하단 242 유지 / sit 실측 앵커 **(128,190)** (마지막 불투명 행 189, 측정 플래그 `measured:true`) |
| 엔진 모듈 `projection.js`·`depth-dag.js`·`seat.js`·`loader.js` (+ `renderer.js`) | **완료** | `engine/` — 순수 ES 모듈, 의존성 0 |
| `lab/phase1.html` — 파츠 순서(의자→캐릭터→책상 상판→모니터), DAG 위상 정렬, 5종 조명(`am/pm/night/rain/snow`), 앵커/바운드/격자/좌석 오버레이 + 드래그 프로브 | **완료** | `lab/phase1.html`, `qa/evidence/07-debug-overlay.png`, `09-desktop-page.png`, `08-mobile-390x844.png` |
| 자동 착석·이탈 20회 테스트 러너 | **완료** | `qa/evidence/phase1-test-results.json` — desktop **20/20 PASS**, mobile 390×844 **20/20 PASS** |
| 콘솔 오류 0 · 실패 요청 0 · GAS/레거시 요청 0 | **완료** | `phase1-test-results.json`: console errors 0 / page errors 0 / failed 0 / 고유 요청 17건 전부 `127.0.0.1`의 v9 파일만 (`/chars/`, `bg-*.jpg`, `v4/`, `gas-adapter`, `googleapis` 0건) |
| 시각 검수 (idle·walk·sit·night·rain·snow·pm·sit 확대·디버그·모바일) | **완료** | `qa/evidence/01-idle.png`, `02-walk.png`, `03-sit.png`, `04-night.png`, `05-rain.png`, `05b-snow.png`, `05c-pm.png`, `06-sit-zoom.png`, `07-debug-overlay.png`, `08-mobile-390x844.png`, `09-desktop-page.png` — `read_file`로 직접 확인 |
| Android 실기기(터치·PWA·성능) 검증 | **검증 대기** | D6 예정 |
| 8인 캐릭터·추가 가구·D4 UI 통합·레거시 제거 | **미구현 (D3 범위 밖)** | D4 이후 |

---

## 2. 투영·기하 검증 (실픽셀 측정)

원본: `qa/evidence/geometry-verification.json` (스크립트 `tools/verify_geometry.py`)

| 대상 | 측정 | 결과 |
|---|---|---|
| 가이드 이미지 (Hough Borders) | +x 경사 **0.4985**, −y 경사 **−0.4996** / 코너 L 0.52px·T 1.08px·R 0.51px·B 0.71px | PASS (≤0.03, ≤3px) |
| 빈 방 기준판 (floor mask 4변) | BL +0.4999 / BR −0.5004 / TL −0.5002 / TR +0.4990, 변 잔차 최대 0.34px, 코너 최대 **0.65px** | PASS |
| `desk-top.png` 상판(법선 스캔 4변) | 경사 TR 0.4979 / BR −0.4990 / BL 0.5003 / TL −0.4979, 변 편차 최대 2.38px, 코너 오차 최대 **2.07px** | PASS |
| `idle.png` | 상단 39 · 하단 242 · 높이 204 · 중심 x 127.5 · 발 앵커 (128,243) | PASS |
| `walk.png` | 상단 행 39/40/39/40 → 흔들림 **1px** (≤2), 하단 242 ×4프레임 | PASS |
| `sit.png` | 마지막 불투명 행 189 → 실측 접촉 앵커 **(128,190)**, `measured:true` | PASS |
| 격자 왕복 변환 | 324/324 셀 오차 < 1e-6 | PASS |

부속: `docs/asset-manifest.json`(7개 파일 sha256·해상도·앵커·qaStatus pass), `docs/asset-measurements.json`.

---

## 3. 착석·이탈 20회 자동 테스트

원본: `qa/evidence/phase1-test-results.json` → `desktop.test`, `mobile.test`

| 항목 | desktop 1280×900 | mobile 390×844 |
|---|---|---|
| 시도 / PASS | 20 / **20** | 20 / **20** |
| 부양(`floatingPx` > 2) | 0 (실측 0.000px) | 0 |
| 발 노출(`footExposurePx` > 0) | 0 | 0 |
| 중복 렌더(`duplicateRender` ≠ 0) | 0 | 0 |
| 순서 검증(의자 < 캐릭터 < 상판 < 모니터) | 20/20 | 20/20 |
| DAG 순환 | 0 (edge 3, ambiguous 0) | 0 |
| 좌석 미끄러짐(`seatSlipPx`) | 0 | 0 |
| 예약 충돌 차단(더미 동시 요청 → `seat_reserved`, 같은 배우 재요청 → `actor_busy`) | PASS | (동일 엔진) |
| 소요 | 1.2s (내부 고정 dt) | 0.5s |

- 계산 앵커: sit 앵커 화면 좌표 = 좌석 접촉점 = **(609.60, 370.00)** — 두 값 일치(부양 0).
  - `contact = toScreen(7.8, 7.5) − seatHeightPx(28.8) = (609.6, 398.8 − 28.8 = 370.0)`
- 발 노출 판정: 앵커 레이어(캐릭터 픽셀 α>40) 중 좌석 접촉선(y>370.5) 아래 픽셀을 가림 레이어(`desktop-top`·`monitor`)와 비교 → 노출 0px.
- 5종 프리셋 좌표 불변: `desktop.presetCoordInvariance.allIdentical = true` (am/pm/night/rain/snow에서 모든 유닛 `drawRect` 동일).
- 렌더 순서(실측): `desk_ai_01:chair-back` → `actor:gpt` → `desk_ai_01:desk-top` → `desk_ai_01:monitor`.

---

## 4. 에셋 제작 경로 (투명 보고)

1. **ChatGPT 우선 시도 — 성공(빈 방 기준판)**
   - 로그인된 ChatGPT 세션(브라우저)에서 락인 가이드 이미지(`2to1-grid-guide.png`)를 첨부하고 2:1 직교·빈 방·클레이 톤을 요청 → 이미지 1장 생성·다운로드 성공.
   - 원본: `downloads/파스텔 아치 창문이 있는 아늑한 방 디오라마.png` (1536×1024). 생성물의 바닥 4변은 기울기 0.489~0.510으로 2:1에 가깝지만 위치가 락인 격자와 수십 px 어긋나 있었음(코너 기준).
   - 조치: `tools/prepare_room.py` — 바닥 4변을 실측해 코너를 구하고, **락인 코너 (24,442)·(600,154)·(1176,442)·(600,730)로 호모그래피 정렬** → 최종 최대 오차 0.65px. 이 변환으로 벽·창문이 가이드 격자와 정합(창문 글래스 폴리곤 `weatherAreas`도 새 좌표에서 재측정).
2. **가구 파츠 3종·캐릭터 3시트 — 정밀 합성**
   - ChatGPT/`images` CLI의 생성 이미지는 파츠 간 동일 좌표 정렬·투명 알파·정확한 앵커(발 243/엉덩이 190)를 보장하지 않아, **락인 2:1 투영 위 정밀 합성**(Python Pillow·numpy, `tools/make_assets.py`)으로 제작. `images` CLI는 사용하지 않았음.
   - 캐릭터는 레거시 `chars/gpt*.webp`를 복사·참조하지 않고(디자인 참고만) 클레이 셰이딩으로 새로 그림. 감정·추가 모션 없음.
3. 가이드·투영 락 문서: `tools/make_guide.py` → `assets/v9/guide/2to1-grid-guide.png`, `docs/projection-lock.json`.

재현:
```bash
cd work/v90/repo
python3 tools/make_guide.py
python3 tools/prepare_room.py        # downloads/... ChatGPT 원본 필요
python3 tools/make_assets.py
python3 tools/verify_geometry.py
python3 tools/run_phase1_test.py     # 내부에서 python3 -m http.server + Playwright Chromium
```

---

## 5. 데이터·코드 산출물

| 경로 | 내용 |
|---|---|
| `assets/v9/guide/2to1-grid-guide.png` | 2:1 격자 가이드(1200×800) |
| `assets/v9/room-base.png` | 빈 방 기준판(1200×800, 가구·사람·글자 없음) |
| `assets/v9/furniture/desk-a/chair-back.png` `desk-top.png` `monitor.png` | 책상 1세트 분리 파츠(320×256 RGBA, 공통 artboard 규칙, `anchorPx` 160,214) |
| `assets/v9/actors/gpt/idle.png` `walk.png` `sit.png` | GPT 최소 시트 3종(더 이상의 모션·감정 없음) |
| `data/v9/furniture-catalog.json` | `desk-a` SW variant: parts(앵커·local·bounds·localOrder), slots(`seat_1`: groundLocal 0.8/−0.5, seatHeightPx 28.8, entryLocal 0.8/−1.5), order `[chair-back, actor:seat_1, desk-top, monitor]` |
| `data/v9/map.json` | projection, room, walkable, furniture(`desk_ai_01` @7,8), assignments(gpt→seat_1), spawns(7.8,5.5), weatherAreas(window_right) |
| `data/v9/actors.json` | gpt: scale 0.55, idle/walk/sit SW pose(anchor·headAnchor·frames·fps) |
| `data/v9/environments.json` | am #FFF5D9 0.12 / pm #F6AA5B 0.22 / night #44588C 0.40(+모니터 발광) / rain #879BAE 0.20 / snow #D7E8F7 0.18 |
| `data/v9/schemas/furniture-instance.schema.json` | 인스턴스 스키마 초안 |
| `engine/projection.js` | `toScreen`, `toGrid`, `edgeMetric`, `pointerToLogical`, `checkRoundTrip` |
| `engine/depth-dag.js` | 명시 좌석그룹 간선 + 월드 AABB 분리 + Kahn 위상정렬 + 안정 우선순위, 순환 검출 |
| `engine/seat.js` | `resolveSeat`, `SeatController`(예약·이동·착석·이탈 상태머신) |
| `engine/loader.js` | JSON·이미지 로드, 카탈로그/맵/액터 검증, 알파 bbox |
| `engine/renderer.js` | L0~L6 레이어 렌더, 그림자, 5종 색보정, 발광(모니터 실루엣 클립), 날씨(창 클립), HUD, 디버그 |
| `lab/phase1.html` | Phase 1 테스트 페이지(위 컨트롤·오버레이·프로브·20회 러너) |

---

## 6. 남은 사항·검증 대기·실패

- 실패 항목: 없음 (D3 자체 검증 기준 내).
- 검증 대기: Android 실기기(터치·PWA·실측 FPS/메모리) — D6. headless 소프트웨어 렌더 FPS는 참고값(약 30~40)이며 실기기 수치 아님.
- D4 이후로 넘김: `index.html` 통합·레거시 스텁/삭제·8인 확장·수동 5회 전이 캡처(스크립트상 착석/이탈 버튼 제공).
- 알려진 한계(디자인):
  - sit 포즈는 하체를 스프라이트에 그리지 않는 소형 시트(책상 가림 전제) — 실측 접촉 앵커 (128,190).
  - chair·desk·monitor 파츠는 손 합성 아트(클레이 톤 다각형/그라데이션)이며 ChatGPT 생성 배경과 스타일이 완전히 동일하지는 않음.
  - 파츠 bounds 일부는 파츠 실루엣 기준 근사치(anchor는 정확).

---

## 7. 보존 확인

| ref | 커밋 |
|---|---|
| `main` | `420b2633afb785da10d43bad96afe77d49999a89` (변경 0) |
| `origin/main` | `420b263…` |
| `archive/v8.4` / `origin/archive/v8.4` | `420b263…` |
| 태그 `v8.4` → | `420b263…` |
| 작업 브랜치 `rebuild/v9.0` | D2 `cc4f7cb` → D3 구현 `ef9540c` → 본 보고서 문서 커밋 |

- 기존 파일 수정 0건(추가 파일만 존재): `assets/v9/`, `data/v9/`, `engine/`, `lab/`, `tools/`, `docs/*.json`, `qa/`.

**판정: D3 범위 내 GO** (D4 인계 가능). 실기기 검증은 대기.

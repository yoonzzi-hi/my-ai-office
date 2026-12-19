# MY AI OFFICE v9.0 — Phase 2-C(3): 20×20 격자 확장 · 건물 확대 (2026-12-19)

사용자 지시 `"20x20 격자로 넓혀줘!"` 에 따라, v9.2(18×18)에서 격자 한계에 맞추느라 줄여 둔
1차 생성본 `downloads/정밀한 디메트릭 오피스 정원 디오라마.png`(1536×1024)를 **20×20 격자**에 맞춰
다시 키우고, 창유리 마스크 · 가구 파츠 · 맵/카탈로그 · 캐시 빌드를 모두 재생성했다.
(`archive/v9.1`, `v9.1`, `archive/v8.4`, `v8.4` 는 건드리지 않음)

- 생성 스크립트: `tools/make_room_v92.py` (20×20 확장판 — v9.2 스크립트를 같은 파일에서 갱신)
- 비율 실측: `tools/measure_ratio_v92.py` → `qa/evidence/ratio-measurement-v92.json`
- 자동검증: `tools/run_p2c_test.py` → `qa/evidence/p2c-test-results.json` (allPass)
  · `tools/run_board_min_test.py` → `qa/evidence/board-min-test-results.json` (allPass)
  · `tools/run_gesture_test.py` → `qa/gesture-test-results.json`
- 캐시 빌드: `data/v9/cache-manifest.json` / `sw.js` `BUILD = 12e500b087` (94 files)

## 1. 20×20 격자 확장 · 건물 확대

| 항목 | v9.2 (18×18) | v9.3 (20×20) |
|---|---|---|
| 원본 → v1 | `H_OPT` (기울기 정합 아핀, 변경 없음) | 동일 `H_OPT` |
| v1 → final | 중앙(600,400) 기준 **1/1.06 축소** | 중앙(600,400) 기준 **S=1.08328 확대** + 이동 **(+5.42, +39.54)px** |
| 건물 실루엣 (1200×800) | 916×511 (x 138..1053, y 110..620) | **1053×587** (x 74..1126, y 107..693) — 캔버스 중앙, 좌우 74px·상하 107px 여백, **잘림 0** |
| 축 기울기 실측(room-base) | −0.5057 / +0.5005 | **−0.5075 / +0.5017** (목표 ±0.500 ±0.03) |
| 격자 | 64×32 · 18×18 · 원점 (600,154) | **64×32 · 20×20 · 원점 (600,174)** |
| walkable 폴리곤 범위 | u 0.40..17.80 · v 0.95..17.60 | **u 0.01..19.99 · v 0.48..19.60** (20×20 안에 꽉 차게) |

- 확대 배율은 v1 기준 S=1.08328 (= v9.2 최종 대비 **1.1483배**). 실루엣 가로 916 → **1053px** (+15%).
- 격자 원점은 건물이 커진 만큼 `(600,154) → (600,174)` 로 내려(20×20 fit), 격자 좌표 0..20 안에
  모든 walkable 폴리곤·가구·스폰이 들어온다. (`map.projection.originX/originY`, `gridCols/gridRows=20`)
- 20×20 격자 다이아몬드(64×32 기준 1280×640)는 1200px 캔버스보다 가로로 80px 넓어 좌우 모서리
  (0,20)/(20,0)는 캔버스 밖 좌표다 — 방은 u 0.01..19.99 를 쓰므로 방 자체는 잘리지 않는다.
- `docs/room-geometry.json`: `scaleAbout600_400 = 1.083279…`, `translateFinalPx = [5.4164, 39.5397]`,
  `grid = {cols:20, rows:20, origin:[600,174], tile:[64,32]}`.

## 2. 창유리 마스크 (아치 창 3개)

`assets/v9/window-glass-mask.png` = 1200×800 전면 캔버스 RGBA — 유리판만 알파. 유리(알파>16) **10,401 px**.

| 창 | 위치 | 유리 px (알파>16) |
|---|---|---|
| ceo | 대표실 뒷벽 | 4,111 |
| ai1 | AI 사무실 우상단 벽 1 | 3,271 |
| ai2 | AI 사무실 우상단 벽 2 | 3,019 |

- 경계 페더 잔여(알파 24 미만)는 0으로 정리 — 비/눈 파티클·밤 틴트가 **마스크 밖 0px** 을 확실히 만족.
- `docs/window-mask-measurements.json` 자동 갱신(bbox 351,192 ~ 1049,389).

## 3. 가구 파츠 · 맵 데이터 (재생성)

- `assets/v9/furniture/**` — **32 defs / 50 파츠 / 32 인스턴스** (대표실 책상 2 · AI 책상 6 · 6인 단체 테이블 ·
  탕비실 바·스툴 2 · 정원 벤치 2 · 벽 가림부 16 · 문 2). 모든 crop·anchorPx·local·bounds·emissive 를
  새 S·이동·원점으로 재계산(v1 px 실측은 그대로, 변환식만 바뀜).
- `data/v9/map.json` (`mapVersion` **v9-p2c-003**, `catalogVersion` **v9-catalog-005**):
  - `projection`: tileW/tileH 64×32, originX/originY **600,174**, heightPxPerUnit 96, **cols/rows 20**,
    `gridCols/gridRows: 20` 추가.
  - `walkable.polygons` **8개** (boss·arch_boss·pantry·corridor·ai·garden·door_ai·door_entrance) — v9.2 실측 폴리곤을
    새 격자로 아핀 변환(등배 1.1483 + 이동). 자유 셀 **716** / 최대 연결 요소 **713** (0.5타일 40×40 셀).
  - 좌석 **18** (대표실 2 + AI 6 + 단체석 6 + 탕비실 2 + 정원 2), 회의 모드 6석, 배정 8인 구조 동일.
  - 스폰 **8** (겹침 없음): boss (0.25,3.75) · wife (0.25,8.75) · pickle (8.25,0.75) · gpt (10.75,0.75) ·
    gemini (13.75,0.75) · claude (11.25,6.75) · grok (13.25,6.75) · muse (14.25,0.75).
  - 좌석 `seatHeightPx`: 가구별 v1 실측(27.5/28/20/22px) × S — 예) AI 책상 29.79px, CEO 30.33px.
- `data/v9/actors.json` (`actorsVersion` v9-actors-004): 캐릭터 배율 **0.34 → 0.39**
  (= 0.34 × S·1.06, 커진 책상·의자 비율에 맞춤). 부양 0px · 발 노출 0px 검증 통과(§4).
- `data/v9/map.json` 의 `room.floorCorners` = 20×20 격자 모서리 `[[-40,494],[600,174],[1240,494],[600,814]]`.

## 4. 엔진 · 코드의 격자 크기(18 → 20) 정리

| 위치 | 변경 |
|---|---|
| `engine/projection.js` | `DEFAULT_PROJECTION` cols/rows **20**, originX/originY **600,174** (map.json 이 우선, fallback 기본값) |
| `engine/loader.js` | 검증을 `GRID_COLS=20, GRID_ROWS=20`, origin `(600,174)` 로 갱신. `map.gridCols/gridRows` 가 있으면 `projection.cols/rows` 와 일치하는지 검증 |
| `engine/navigation.js` | 주석의 18×18 → 20×20 (격자 크기는 이미 `map.projection.cols/rows` 기반, 0.5타일 셀 = 40×40) |
| `engine/renderer.js` | 변경 없음 — 디버그 격자도 `proj.cols/rows` 사용 |
| `app/office.js` | 변경 없음 — 격자 크기 하드코딩 없음(캔버스 1200×800, 3:2 레이아웃은 그대로) |
| `tools/make_room_v92.py` | 20×20 판: `S/TX/TY`, 원점 600,174, `GRID_COLS/GRID_ROWS=20`, 자유 셀 40×40(0.5타일), `widen_bounds` 0..20, walkable 폴리곤·스폰·라벨을 v9.2 좌표에서 변환, 마스크 페더 정리 |
| `tools/measure_ratio_v92.py` | `K` → `S/TX/TY` 반영, 실루엣·기울기 ROI 를 키운 배치에 맞춰 갱신 |

- `tools/build_asset_manifest.py`(설명 문자열의 18x18), `tools/make_guide.py`·`tools/verify_geometry.py`·
  `tools/make_room_v91.py`·`lab/phase1.html` 은 D3/v9.1 시절 아카이브 산출물(당시 기준판·lab용)이라
  그대로 두었다(현재 앱/테스트/캐시 매니페스트 경로에서 쓰이지 않음). `docs/projection-lock.json` 도
  D3 Phase 1 의 잠금 기록이다.

## 5. 검증 요약 (`qa/evidence/p2c-test-results.json`, 빌드 12e500b087)

- 도달성: 스폰 8 × 좌석 18 = **144/144**, 단절 0 (데스크톱 1280×1000 · 모바일 390×844 DPR2)
- 착석/이탈 3라운드 × 8인: 24/24 → 부양 최대 **0px** · 발 노출 **0px** · 순서 실패 0 · DAG 순환 0 · 중복 0
- 회의 6인 단체석 6/6 착석 → 복귀 6/6, 탕비실·정원·단체석 교차 8/8, 복귀 8/8
- 5종 조명(오전/오후/밤/비/눈): 유닛 좌표 불변, 밤 틴트 마스크 밖 0px (휘도비 0.653),
  비/눈 파티클 마스크 밖 **0px** (변화 2,244 / 1,376 px)
- HUD 8박스 겹침 0 · 화면 밖 0 · 콘솔/페이지/요청 오류 **0** (양쪽)
- 모바일 핀치 줌 1.8·팬·리셋 정상, `gridRoundTrip` 400/400 (`checkRoundTrip`, maxError 0)
- 스크린샷 14장 `qa/evidence/p2c-new-office-{desktop,mobile}-{am,pm,night,rain,snow,meeting,pantry-garden}.png` 갱신
- `qa/evidence/board-min-test-results.json`: 업무 보드 접기/펼치기·요약 바·팬·스와이프·기존 기능 전부 통과
- `qa/gesture-test-results.json`: 터치 핀치·4방향 드래그 팬(세로 팬 포함)·더블탭 리셋·좌석 회귀 16/16 통과

## 6. 라이브 (GitHub Pages)

- https://yoonzzi-hi.github.io/my-ai-office/ · 커밋 `8372b1b` · Pages 빌드 `built`
- 라이브 매니페스트/`sw.js` 빌드 **12e500b087** (94 files) · `mapVersion` v9-p2c-003 · `catalogVersion` v9-catalog-005 ·
  `validation` ok · 좌석 18 · 8인 착석 · `glassPixels` 10,401 — `qa/evidence/p2c-live-check.json` (`ok: true`)
- 데스크톱 1280×1000 · 모바일 390×844 DPR2: 콘솔 0 / 페이지 오류 0 / 요청 실패 0
- 업무 보드 기본→접힘→팬→펼침: `qa/evidence/board-live-check.json` **allPass** · 라이브 제스처: `qa/gesture-live-results.json` (빌드 일치·오류 0)
- 라이브 스크린샷: `qa/evidence/board-live-{desktop,mobile}-{default,collapsed,collapsed-pan}.png`,
  `qa/evidence/p2c-new-office-live-{desktop,mobile}.png`(및 `-canvas`), `qa/evidence/gesture-live-*.png`

# MY AI OFFICE v9.0 — Phase 2-C(2): 1차 생성본 기반 2:1 재정합 (2026-12-19)

> **2026-12-19 2차 갱신:** 사용자 지시 `"20x20 격자로 넓혀줘!"` 로 18×18 → **20×20 격자 확장 + 건물 확대**를
> 수행했다 — 새 수치·산출물은 `docs/p2c3-20x20-office.md` 참고(이 문서의 18×18 수치는 v9.2 기록).

사용자가 확정한 1차 생성본 `downloads/정밀한 디메트릭 오피스 정원 디오라마.png`(1536×1024)를
새 기준 원본으로 삼아 2:1 정합 · 창유리 마스크 3개 · 가구 레이어 · 18석 좌표 · 8개 walkable 폴리곤을
다시 측정·생성한 결과. (v9.1 은 `archive/v9.1` 브랜치 · `v9.1` 태그로 보존)

- 생성 스크립트: `tools/make_room_v92.py` (배경·마스크·파츠·맵/카탈로그 일괄 생성)
- 비율 실측: `tools/measure_ratio_v92.py` → `qa/evidence/ratio-measurement-v92.json`
- 자동검증: `tools/run_p2c_test.py` → `qa/evidence/p2c-test-results.json` (allPass)
  · `tools/run_board_min_test.py` → `qa/evidence/board-min-test-results.json` (allPass)
  · `tools/run_gesture_test.py` → `qa/gesture-test-results.json`
- 캐시 빌드: `data/v9/cache-manifest.json` / `sw.js` `BUILD = 332216f703` (94 files)

## 1. 배경 2:1 정합

| 단계 | 내용 |
|---|---|
| 원본 iso 축 실측 | AI 사무실 좌·우 뒷벽 바닥선 **−0.5857 / +0.5830** (Hough, 길이 가중) |
| 기울기 정합 | 아핀 `H_OPT` — 수평 0.66149, 수직 0.56601 (0.5/0.587 비율) → v1 1200×800 |
| 18×18 격자 fit | 등배 0.9 → 0.915 + 타일 이동 (−0.6, −0.8) 로 모든 walkable 폴리곤을 0..18 안에 넣음 |
| 최종 축소 | 캔버스 중앙(600,400) 기준 1/1.06 → `assets/v9/room-base.png` (1200×800) |
| 최종 실측 | room-base 좌·우 뒷벽 **−0.5057 / +0.5005** (목표 ±0.500 ±0.03) |
| 격자 | 64×32 · 원점 **(600,154)** · 18×18 (변경 없음) |

- 건물 실루엣(비분홍): 원본 1469×958 → room-base 916×511 (x 138..1053, y 110..620).
- `docs/room-geometry.json`: `homographySourceToV1` = H_OPT, `scaleAbout600_400` = 1/1.06.

## 2. 창유리 마스크 (아치 창 3개)

`assets/v9/window-glass-mask.png` = 1200×800 전면 캔버스 RGBA — 유리판만 알파(>16) **7,988 px**.

| 창 | 위치 | 유리 px (알파>16) |
|---|---|---|
| ceo | 대표실 뒷벽 | 3,149 |
| ai1 | AI 사무실 우상단 벽 1 | 2,526 |
| ai2 | AI 사무실 우상단 벽 2 | 2,313 |

- 이번 라운드에서 마스크 생성식을 보강: 잎(초록) 뿐 아니라 하늘·반사로 밝은 유리면(`R>235 & G>205 & B>165 & G>B`)도
  유리로 잡고, 창살·창틀·벽(크림)은 제외. `docs/window-mask-measurements.json` 자동 갱신.

## 3. 가구 파츠(앞/뒤 레이어) — 32 defs / 50 파츠 / 32 인스턴스

| 그룹 | 파츠 |
|---|---|
| 대표실 책상 2세트 | `chair-back` · `chair-seat` · `desk` |
| AI 사무실 개별 책상 6세트 | 위와 동일 ×6 |
| 6인 타원형 단체 테이블 | `chairs-far`(3의자) · `table` · `chairs-near`(3의자) |
| 탕비실 | `pantry-bar/bar`, `pantry-stool-1/2` |
| 정원 벤치 2 | `garden-bench-1/2` |
| 벽 가림부·문 | `wall-front-1..3,5..11`(10), `wall-inner-1..6`(6), `door-entrance`, `door-ai` |

- 이전 배치에서 쓰던 `wall-front-12/13` 파츠(2개)는 새 배경에 해당 구간이 없어 제거.
- AI 책상 6개는 새 v1 좌표로 crop·anchor·collider(폭 비례 스케일)·emissive 재측정.
- CEO 책상 2개는 상판 4점·의자 폴리곤을 새 좌표로 재측정.

## 4. 4구역 동선(A*) · 18석

- `map.walkable.polygons` 8개: boss · arch_boss · pantry · corridor · ai · garden · door_ai · door_entrance.
- 자유 셀 502 / 최대 연결 요소 488 (스폰 8 · 좌석 진입점 18 전부 최대 연결 요소).
- 좌석 18: 대표실 2 + AI 개별 6 + 단체석 6 + 탕비실 2 + 정원 2 — 인스턴스·배정·회의 모드(`map.meeting`) 구조는 v9.1 과 동일.
- 스폰 8 (겹침 없음): boss (0.75,3.75) · wife (0.75,8.25) · pickle (7.75,1.25) · gpt (9.75,1.25) ·
  gemini (12.25,1.25) · claude (10.25,6.75) · grok (11.75,6.25) · muse (12.75,1.25).
- `mapVersion` v9-p2c-002 · `catalogVersion` v9-catalog-004.

## 5. 검증 요약 (`qa/evidence/p2c-test-results.json`, 빌드 332216f703)

- 도달성: 스폰 8 × 좌석 18 = **144/144**, 단절 0 (데스크톱 1280×1000 · 모바일 390×844 DPR2)
- 착석/이탈 3라운드 × 8인: 24/24 → 부양 0px · 발 노출 0px · 순서 실패 0 · DAG 순환 0 · 중복 0
- 회의: 6인 단체석 6/6 착석 → 복귀 6/6 · 탕비실·정원·단체석 교차 착석 8/8
- 5종 조명(오전/오후/밤/비/눈): 유닛 좌표 불변, 밤 창밖 틴트는 마스크 밖 변화 0px (휘도비 0.652),
  비/눈 파티클 마스크 밖 0px (변화 1,965 / 1,473 px)
- HUD 8박스 겹침 0 · 화면 밖 0 · 콘솔/페이지/요청 오류 0 (양쪽)
- 모바일 핀치 줌 1.8·팬·더블탭 리셋 정상

`qa/evidence/board-min-test-results.json`: 업무 보드 접기/펼치기·요약 바·팬·스와이프·기존 기능 회귀 전부 통과(데스크톱·모바일).

`qa/gesture-test-results.json`: 터치 줌·팬·더블탭·핀치·착석 회귀 통과. 테스트 하네스의 `visible_actor()` 가
HUD(캔버스 위에 그려짐)에 가린 점을 후보로 잡던 문제를 `_visibleRect()` 밴드 기준으로 보강(제품 코드 무변경).

## 6. 참고 — 미변경/기존 항목

- `app/office.js` · `engine/*` · `index.html` · `sw.js` 캐시 정책은 **변경 없음** (BUILD 문자열만 갱신).
- `tools/run_v9_review_regression.py` 의 A5(settling station 순서)는 Phase 2-C 이전 파츠 이름(`desk-top`/`monitor`)을
  기대하는 오래된 검사로, P2-C(단일 `desk` 파츠) 이후 계속 실패 상태다(이번 변경과 무관). 나머지 11/12 통과.

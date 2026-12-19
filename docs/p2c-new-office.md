# MY AI OFFICE v9.0 — Phase 2-C: 확정 4구역 사무실 (2026-12-18)

> **2026-12-19 갱신:** 사용자 확정 1차 생성본(`정밀한 디메트릭 오피스 정원 디오라마.png`)으로 2:1 재정합을 다시 수행했다 —
> 새 수치·산출물은 `docs/p2c2-new-office.md` 참고(이 문서의 수치는 v9.1 = `archive/v9.1` 기준 기록).

확정 시안 `downloads/햇살이 비추는 아치형 창의 AI 사무실.png`(1536×1024)를 v9.0 엔진에
**2:1 정합 + 창유리 마스크 3개 + 가구 레이어 분리 + 4구역 동선/18석 + 8인 통합**으로 반영한 결과.

- 생성 스크립트: `tools/make_room_v91.py` (배경·마스크·파츠·맵/카탈로그 데이터 일괄 생성)
- 검증 스크립트: `tools/run_p2c_test.py` → `qa/evidence/p2c-test-results.json`
- 캐시 빌드: `data/v9/cache-manifest.json` / `sw.js` 의 `BUILD` (함께 올림)

## 1. 배경 2:1 정합

1. 확정 원본의 바닥·벽 접합선을 실측: AI 사무실 좌·우 뒷벽 바닥선 기울기 −0.605 / +0.55.
2. 4점 대응 호모그래피 `H_opt`(docs/room-geometry.json)로 v1(1200×800) 생성 →
   AI 사무실 좌·우 바닥선 기울기 **−0.507 / +0.507** (2:1 목표 ±0.500).
3. v1 을 캔버스 중앙(600,400) 기준 1/1.06 로 축소해 모든 구역(대표실·탕비실·복도·AI 사무실·정원)이
   18×18 격자 안에 들어오게 정렬 → `assets/v9/room-base.png` (1200×800).
4. 배경 그림은 가구를 지우지 않고 **원본 그대로** 둔다(파츠는 같은 픽셀을 알파 마스크로 잘라
   DAG 순서에 따라 얹는다 — 순서가 앞일 때만 캐릭터를 덮으므로 이음매가 없다).

## 2. 창유리 마스크 (아치 창 3개)

| 창 | 위치 | 유리(알파>16) px |
|---|---|---|
| ceo | 대표실 뒷벽 | 1,591 |
| ai1 | AI 사무실 위-오른쪽 외벽 1 | 1,914 |
| ai2 | AI 사무실 위-오른쪽 외벽 2 | 1,839 |
| 합계 | — | **5,344** (알파>16, 최종 1200×800) |

`assets/v9/window-glass-mask.png` = **1200×800 전면 캔버스** RGBA(유리판만 알파).
밤 창밖 틴트(`drawGlassTint`)와 비/눈 파티클(`drawWeather`)이 이 마스크로만 잘린다.
비/눈 파티클은 `map.weatherAreas[0].windows` 의 창별 bbox 안에서 뿌려진다(3창 분산).

## 3. 가구 파츠(앞/뒤 레이어) — 34 defs / 52 파츠

| 그룹 | 파츠 | 비고 |
|---|---|---|
| 대표실 책상 2세트 | `chair-back` · `chair-seat` · `desk`(모니터 포함) | 순서 chair-back → 캐릭터 → chair-seat → desk |
| AI 사무실 개별 책상 6세트 | 위와 동일 ×6 | 책상별 개별 def(그림이 서로 다름) |
| 6인 타원형 단체 테이블 | `chairs-far`(3의자) · `table` · `chairs-near`(3의자) | 순서 far의자 → 원거리 좌석 3인 → table → 근거리 좌석 3인 → near의자 |
| 탕비실 | `pantry-bar/bar`, `pantry-stool-1/2` | 스툴 2석 |
| 정원 벤치 2 | `garden-bench-1/2` | 벤치 2석 |
| 벽 가림부 · 문 | `wall-front-1..13`, `wall-inner-1..6`, `door-entrance`, `door-ai` | `wallOccluder`·`noCollider`, 월드 전역 bounds(모호) → groundScreenY 순으로 캐릭터 뒤/앞 판정 |

- 모든 파츠는 `noShadow`(그림에 이미 그려진 접지 그림자 사용) + 모니터 emissive는 `emissive.cx/cy` 로 위치 지정.
- 벽 가림부는 조각별로 groundScreenY 를 벽 바닥선에 두어, 벽 뒤 캐릭터는 벽에 가려지고
  벽 앞(정원) 캐릭터는 벽 앞에 그려진다.

## 4. 4구역 동선(A*) · 18석

- `map.walkable.polygons` (8개 폴리곤): boss · arch_boss · pantry · corridor · ai · garden · door_ai · door_entrance.
- `NavigationGrid` 가 다중 폴리곤을 지원하도록 확장(`polygons`), `lineFree`(문자열 풀기)도 폴리곤 안쪽만 허용.
- 좌석 18: 대표실 2 + AI 개별 6 + 단체석 6 + 탕비실 2 + 정원 2.
- 진입점(entry)은 연결 요소 중 가장 큰 요소(522/544 자유 셀) 안에서 좌석별로 겹치지 않게 자동 선택.
- 회의/협업: `map.meeting` (table=`collab_table`, 좌석 6·배정 6).
  `OfficeView.setMeeting(on)` · `signal('meeting',{on})` · 업무 상태 검토/승인대기 3인 이상 시 자동 on.
- 캐릭터 시트는 기존 8인 그대로(`assets/v9/actors/`), 새 가구 크기에 맞춰 `scale` 0.55 → **0.34** 로 조정.

## 5. 검증 요약 (qa/evidence/p2c-test-results.json)

- 도달성: 스폰 8 × 좌석 18 = **144/144 경로**, 단절 **0** (데스크톱·모바일 동일)
- 착석/이탈 3라운드 × 8인: 48/48, 부양 최대 **0px**, 발 노출 **0px**, 순서 실패 0, DAG 순환 0, 중복 0
- 회의: 6인 단체석 6석 착석 6/6 → 복귀 6/6 (양쪽 모두 통과)
- 탕비실 2석 · 정원 벤치 2석 · 단체석 교차 착석 8/8 통과
- 5종 조명: 좌표 불변 true, 밤 창밖 틴트 마스크 밖 변화 0px(휘도 비 0.70), 비/눈 마스크 밖 변화 0px
- HUD: 8박스 겹침 0, 화면 밖 0
- 콘솔 오류 0 / 페이지 오류 0 / 요청 실패 0 (데스크톱·모바일)
- 모바일 390×844 DPR2: 핀치 줌 1.8배·팬·리셋 정상


## 6. 라이브 (GitHub Pages)
- `https://yoonzzi-hi.github.io/my-ai-office/` · 빌드 `1f2ff6408f` · 프리캐시 96파일
- 2026-12-19 사용자 피드백: 구역 흰색 위치 라벨(대표실·탕비실·중앙 복도·AI 사무실·정원) 제거 — `engine/renderer.js`의 `drawZoneLabels` 호출과 함수를 삭제. 구도·가구·캐릭터·HUD·기능 변경 없음(전후 캔버스 차이는 5개 라벨 글자 픽셀 2,479개뿐).
- 데스크톱 1280×1000 · 모바일 390×844 DPR2: `__V9__.ready=true`, validation ok, 18석, 8인 자동 착석 8/8,
  콘솔 0 / 페이지 오류 0 / 요청 실패 0, 구역 라벨 fillText 0회(전 10회) — `qa/evidence/p2c-label-after-check.json`, `p2c-label-before-*`, `p2c-label-after-*`, `p2c-label-diff-desktop.png`

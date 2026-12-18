# [MY AI OFFICE v9.0 단계 검증보고 — 클로드 코드 검수·보완 반영]

- 작성일(KST): 2026-12-18
- 작업: `rebuild/v9.0` → `main` 동기화 · 커밋 **`dff7a12`** · 캐시 빌드 **`984e06cda1`**(52파일)
- 라이브: https://yoonzzi-hi.github.io/my-ai-office/
- 클로드 검수 대화: https://claude.ai/chat/099e3091-ad3e-3a6b-8694-6eadbbdbc10e (2026-12-18 09:31 KST 응답, Sonnet 5.5)
- 보존: `archive/v8.4` = 태그 `v8.4` = `420b263` **무변경**(푸시·태그 이동 없음)

---

## 0. 판정 요약

**클로드가 지적한 20여 항목 중 12건을 반영했고, 4건은 실측 근거로 보류, 나머지는 범위 밖으로 남겼다. 반영한 항목마다 실행 검증을 붙였고 전부 통과했다.**

| 구분 | 결과 |
|---|---|
| 반영 | A1·A2·A3·A4·A5·A8·A9·A10·A11·A12·A13·A14 + B1·B4·B5 + C(테스트 하네스) |
| 보류(근거 있음) | A6 방향 떨림 · A7 경로 경계 검사 · B2 정적 그림자 캐시 · B3 프레임 예열 |
| 범위 밖 | D 조회 타임아웃 · 복수 담당자 · Phase 2-C · GAS 실연동 |
| 새 회귀 하네스 | `tools/run_v9_review_regression.py` — **수정 전 4/12 → 수정 후 12/12** |
| 기존 스위트 | `run_p2_test` 18/18 · `run_p2_stress` 160/160 · `run_gesture_test` · `run_ui_b_test` 16/16 · `run_polish_test` · **`run_d4_test` 160/160(수정 후 처음으로 실행됨)** · `run_d5_test` 전 항목 |
| 라이브 | 빌드 `984e06cda1` 확인 · 부팅/검증/프리셋 5종/오류 0 · 라이브 재확인 11/11 |

---

## 1. 클로드에게 무엇을 넘겼나

`work/v90/review/`에 **배포본 코드 전문**을 잘라 5개 파일로 만들어 첨부했다(약 260KB).

| 첨부 | 내용 |
|---|---|
| `00_context_and_questions.md` | 진행사항(D1~D7·P2)·검증 수치·제약·질문 4종 |
| `01_index_inline.js` | `index.html` 인라인 스크립트 3개 전문(원본 줄번호 주석) |
| `02_app_office.js` | `app/office.js` 전문 |
| `03_engine_all.js` | `engine/*.js` 6개 전문 |
| `04_sw.js` | `sw.js` 전문 |

- `gas-adapter.js`는 업무 계약(수정 금지)이라 첨부에서 빼고 "불변" 조건으로만 알렸다.
- 클로드는 **명령 26개를 실행**해 DAG 순환·방향 떨림을 Node로 재현하고, 코드를 읽어 판단했다. 스스로 "실행 검증이 필요한 항목"과 "확인 필요"를 구분해 표시했다.
- 클로드가 함께 지적한 문서 오류(00 문서 §4 스키마가 실제 `map.furniture`/`catalog.defs`/`actor.id`와 다름)는 이 보고서 §7에 반영했다.

---

## 2. 반영한 항목 (12건 + 정리 3건)

각 항목은 `tools/run_v9_review_regression.py`의 같은 이름 검사로 확인된다(`qa/evidence/review-regression.json`).

| # | 클로드 지적 | 실제 수정 | 수정 전 → 후 (측정) |
|---|---|---|---|
| **A1** | `start()`가 엔진 준비 전 `setTasks`/`setChatMode`를 불러 저장본 업무 배지가 `대기`로 남음 | `OfficeView.boot()`가 `v9:ready` 이벤트를 보내고, 업무 UI가 그때 업무목록·수다모드를 다시 밀어 넣는다(`index.html` 2987행) | 저장본에 '진행중' 업무가 있는데도 배지 **`대기` → `작업중`** |
| **A2** | SW `addAll`이 HTTP 캐시의 옛 사본을 새 캐시에 담을 수 있음 | `cache.addAll(files.map(f => new Request(f, {cache:'reload'})))` + 매니페스트 `build`와 `sw.js` `BUILD` 일치 검사(불일치면 설치 실패 → 이전 빌드 유지) | 캐시 키가 항상 `…-<manifest build>`와 일치 · 캐시 사본 == 배포본 |
| **A3** | 오프라인 폴백이 이미지·JSON에도 `index.html`을 반환 | `req.mode === 'navigate'`일 때만 폴백 | 오프라인에서 없는 PNG 요청 **HTTP 200 `text/html` → TypeError(Failed to fetch)** |
| **A4** | DAG 순환 폴백이 station(의자→사람→상판) 순서를 깨뜨림 | 순환 시 "그룹 선행 부품이 이미 놓인 노드"를 먼저 고른다 | 인위적 순환 3-node: **`r,q,p`(상판이 사람보다 먼저) → `r,p,q`** |
| **A5** | `settling`(0.18초) 동안 actor가 station 그룹 순서에 없음 | 그룹 순서 해석에서 `settling && targetSeat === seatId`도 포함 | 이 시나리오에서는 전후 모두 순서 정상(13<14<21<22) — **예방적 수정** |
| **A8** | 선택 후광을 가구 **화면 bbox**로 `strokeRect`(destination-out)해 사각 절단선이 생김 | 그 루프 삭제(실루엣 제거는 바로 위 `drawImage`가 이미 함) | `run_polish_test` 가구 불투명 침범 **0px 유지**, 앞 레이어 4/23/11px 동일 |
| **A9** | 로스터를 2초마다 `innerHTML`로 재생성해 누르는 도중 버튼이 교체됨 | 선택·상태 시그니처가 같으면 다시 그리지 않음 | 2.6초 뒤 같은 버튼 노드인가: **false → true** |
| **A10** | `pointerup`을 놓친 유령 포인터, 핀치 중 한 손가락만 취소되면 팬 정지 | `isPrimary`에서 포인터 맵 초기화 · `pointercancel`을 `endPointer`로 처리(탭 아님 표시) | 취소 후 `_gesture=null`·`_ptrs=0`·이어지는 탭이 정상 선택 |
| **A11** | 확대 전(zoom 1) 두 번 탭이 선택을 곧바로 해제 | 두 번 탭이면 (확대 여부와 무관하게) 선택 처리를 하지 않고 반환 | 같은 캐릭터 두 번 탭: **selected `null` → `pickle`** |
| **A12** | '자동' 배경이 `office_tod`에 저장되지 않아 새로고침하면 이전 수동값으로 돌아감 | `setAutoTod()` 추가 + 두 호출부 교체 | `office_tod`: **`null` → `auto`**, 새로고침 뒤 `autoTod` true 유지 |
| **A13** | ① 미인식 상태가 `완료`보다 낮은 rank ② `hitTest`가 그리기 순서 무시 ③ 공백 없는 긴 문장이 말풍선을 넘침 | rank에 `unknown:3` · `hitTest`는 `orderIndex` 비교 · `wrapText`가 글자 단위로 쪼개고 `…` 처리 | 80자 무공백 말풍선 폭 **850px(캔버스 밖) → 184px(안쪽)** |
| **A14** | `exitChecks`가 `Map`을 `Object.values()`로 봐 `reservationCleared`가 **늘 true** — D4의 예약 해제 검사가 무효 | `[...reservations.values()]` + `entryReservations`까지 검사 | 착석 중 검사값: **true(거짓 통과) → false**, 이탈 후 true |
| **B1** | 쓰이지 않는 `renderer.temp`(1200×800) | 삭제 | 백킹 스토어 **3.84MB** 절감(계산값) |
| **B4** | `pointermove`마다 `getBoundingClientRect`를 강제 레이아웃 | 제스처 중에는 `scheduleStage()`로 프레임당 1회만 반영, 제스처 종료 시 확정 | 제스처 판정 12/12 그대로 통과(팬·핀치·더블탭·세로 드래그) |
| **B5** | 화면 캔버스에 `getImageData` → 소프트웨어 경로 위험 | 여백 색 표본을 8×4 임시 캔버스로 축소해 읽기 | 부팅 후 콘솔 경고 0 |
| **C** | D4/D5 하네스 선택자 불일치 | `.seg[data-seg]`→`.segbar[data-seg]`, `#kpi-*`→`#res-run-n`/`#res-done-n`/`#list-count`, `renderer.temp` 참조 → 실제 오프스크린 캔버스 | **`run_d4_test` 160/160·오프라인 8인 · `run_d5_test` 전 항목 통과(둘 다 수정 전엔 중단)** |

---

## 3. 보류한 항목과 근거

클로드 지적을 그대로 넣지 않은 이유는 모두 **측정값**이다.

### A6. 45° 이동 중 방향(facing) 떨림 — 보류
- 클로드는 `facingOf`의 `|dx| >= |dy|` 비교가 부동소수점 오차로 흔들린다고 지적(재현 125프레임 중 16회).
- **그러나 `data/v9/actors.json`의 8인 모두 `poses`에 `SW` 한 방향만 있다.** `actorPose()`는 없는 방향이면 `SW`로 폴백하므로 **facing이 바뀌어도 화면 픽셀은 변하지 않는다.** 4방향 시트를 넣는 Phase 2-C에서 함께 다루는 것이 맞다.

### A7. `lineFree`가 walkable 폴리곤을 보지 않음 — 보류
- 실측(`tools/probe_paths.py`, `qa/evidence/path-probe.json`): 스폰 44 × 좌석 8 왕복 **272구간·21,160샘플**에서 **가구 충돌체 여유 위반 0건**, 최소 여유 **0.465타일**(요구 0.44).
- 지적대로 `lineFree`에 `isFree()`를 넣으면 **셀 중심이 막힌 칸**을 지나는 정상 경로(좌석 진입로)가 거부돼 `no_path`가 늘어난다. 현재 지도에서는 이득 없이 위험만 크다.

### B2. 정적 그림자 캐시 — 보류
- `Renderer.draw` 실측(`tools/measure_draw.py`): **p50 0.6ms · p95 0.8ms**(데스크톱), **0.6/0.9ms**(모바일 390×844 DPR2). 16.7ms 예산의 4% 수준.
- 지적대로 캐시를 넣으면 픽셀 비교·회귀 비용이 더 크다. **P2 보고의 "그리기 p95 16.8ms"는 rAF 간격을 잰 값**이었고, 이번에 `draw()` 앞뒤를 직접 재 0.8ms임을 확인했다(기존 문서의 수치 해석을 정정).

### B3. 프레임 bounds 예열 — 보류
- 첫 걷기 프레임 간격 실측(`tools/probe_first_walk.py`): **최대 18.1ms, 33ms 초과 0회**(두 번째 걷기 18.6ms).
- 부팅 직후 8인이 입장하느라 걷기 프레임이 이미 한 번 그려져 `getFrameBounds`가 예열돼 있다.

### D. 범위 밖 / 자료 필요
- `fetchFresh` 조회 타임아웃(어댑터 정책 확인 필요) · 한 업무 복수 담당자 표기(사용자 결정) · Phase 2-C 공간 확장(미확정) · GAS 실연동(별도 작업).

---

## 4. 성능·안정성 변화

| 측정 | 수정 전 | 수정 후 | 비고 |
|---|---|---|---|
| `Renderer.draw` p50 / p95 (데스크톱) | 0.6 / 0.9ms | 0.6 / 0.8ms | 차이 없음(원래 여유) |
| `Renderer.draw` p50 / p95 (모바일 DPR2) | 0.5 / 0.7ms | 0.6 / 0.9ms | 동일 수준 |
| 프레임 간격 p95 | 17.0ms | 16.9ms | 60fps 유지 |
| JS 힙 / DOM / interval (20라운드 스트레스) | 9.54MB / 515 / 4 | 9.54MB / 515 / 4 | 누수 없음 |
| 오프스크린 캔버스 | 1200×800 1장(미사용) | 없음(창유리 176×166·선택 512²·틴트 320²·여백 8×4) | 3.84MB 절감 |
| 회귀 하네스 통과 | 4/12 | **12/12** | 아래 §5 |

---

## 5. 검증 결과 (실행한 도구와 결과)

| 도구 | 결과 | 증거 |
|---|---|---|
| `tools/run_v9_review_regression.py` | **12/12 PASS** (수정 전 워크트리 실행 시 4/12) | `qa/evidence/review-regression.json` |
| `tools/run_p2_test.py` | 18/18 PASS | `qa/evidence/p2-test-results.json` |
| `tools/run_p2_stress.py` | 8인×20라운드 160/160 · 오류 0/0/0 | `qa/evidence/p2-stress-results.json` |
| `tools/run_gesture_test.py` | 데스크톱·모바일 핀치/팬/더블탭/세로 드래그 전부 PASS · 착석 회귀 16/16 · 오류 0/0/0 | `qa/evidence/gesture-test-results.json` |
| `tools/run_ui_b_test.py` | 16/16 · 타이포 4단계 · 글자 넘침 0 | `qa/evidence/ui-b-test-results.json` |
| `tools/run_polish_test.py` | 배지 13케이스 · 선택 마크 가구 침범 0px | `qa/evidence/polish-test-results.json` |
| `tools/run_d4_test.py` **(선택자 수정)** | 착석 160/160 · 예약 이중 0 · 오프라인 재기동 8인 · 레거시 요청 0 · 콘솔/페이지 오류 0 | `qa/evidence/d4-test-results.json` |
| `tools/run_d5_test.py` **(선택자 수정)** | 도달성 352+64+64 단절 0 · 20라운드 160/160 · DAG 순환 0 · HUD 겹침 0 · 오프라인→복귀 · 오류 0 | `qa/evidence/d5-test-results.json` |
| `tools/run_p2_pwa_check.py` | 프리캐시 52 · 오프라인 8인 · 복귀 | — |
| `tools/measure_draw.py` / `probe_paths.py` / `probe_first_walk.py` | 위 §3·§4 수치 | `qa/evidence/draw-probe.json` 등 |
| `tools/live_review_check.py` | 라이브 11/11 PASS | `qa/evidence/live-review-results.json` |

- 클로드가 제안한 새 시나리오 중 **백그라운드 복귀**(`visibilitychange` 시 `state.clock` 정지)와 **오프라인 재기동**은 `run_d5_test`·`run_p2_stress`가 이미 같은 축을 검증한다. 부팅 지연·핀치 취소·더블탭은 새 회귀 하네스에 넣었다.
- 실기기(안드로이드) 확인은 이번 변경분에 대해 **미수행** — 아래 §7.

---

## 6. 배포·라이브 확인

| 항목 | 값 |
|---|---|
| 커밋 | **`dff7a12`** (`rebuild/v9.0` = `main`, origin 동기화) |
| 캐시 빌드 | **`984e06cda1`** · 프리캐시 **52파일** |
| 라이브 매니페스트 | `https://yoonzzi-hi.github.io/my-ai-office/data/v9/cache-manifest.json` → `984e06cda1` |
| 라이브 sw.js | `const BUILD = '984e06cda1'` |
| 라이브 부팅 | `__V9__.ready=true` · `validation.ok=true` · SW active · 캐시 `my-ai-office-pwa-v9-984e06cda1` |
| 라이브 프리셋 | am/pm/night/rain/snow 모두 8인·32파츠·순환 0 |
| 라이브 오류 | 콘솔 0 / 페이지 0 / 요청 0 |
| 라이브 반영 확인 | 로스터 DOM 유지 · 두 번 탭 선택 유지 · 오프라인 이미지 요청이 HTML을 받지 않음 |
| 보존 | `archive/v8.4` = 태그 `v8.4` = `420b263` 무변경 |

> 앱(PWA)에서 새 빌드를 받으려면 **앱을 완전히 닫았다가 다시 열어** 주세요. 이전 캐시(`…-0787421ee0`)는 새 워커가 활성화될 때 같은 접두사 범위에서만 정리된다.

---

## 7. 남은 일 / 참고

1. **실기기 확인(윤찌 님)** — 이번 변경분 중 눈에 보이는 것: ① 확대 전 캐릭터 **두 번 탭** 시 선택이 유지되는지 ② 로스터를 누를 때 반응이 끊기지 않는지 ③ 선택 후광에 사각 선이 없는지(가구 위) ④ 아주 긴 말풍선(공백 없는 문장)이 화면을 넘지 않는지.
2. **문서 정정** — `work/v90/review/00_context_and_questions.md` §4의 데이터 스키마 요약이 실제 키(`map.furniture`, `catalog.defs`, `actor.id`)와 달랐다(클로드 지적). 이 보고서 §2의 파일·줄 표기를 기준으로 삼는다.
3. **D4/D5 하네스** — 선택자는 고쳤지만 `D5`의 KPI `wait` 값은 대응 칩이 없어 업무 수로 계산한다(주석 표기).
4. **미해결로 남긴 것** — GAS 실연동(`🔴 연결 지연`), Phase 2-C 공간 확장, 4방향 스프라이트(그때 facing 로직 정리), 정적 그림자 캐시(실기기에서 draw가 4ms를 넘을 때 재검토).

# [MY AI OFFICE v9.0 단계 검증보고 — D4 / 레거시 제거 + 새 엔진 8인·8석 통합]

- 작성일(KST): 2026-12-17
- 검증자/담당: 피클 (D4: 레거시 제거 · 8인 최소 시트 · 8석 배치 · 앱 통합 · 자동 검증)
- 브랜치/커밋: `rebuild/v9.0` (D3 `7139530` 위)
- 배포 경로: 없음 — 로컬 정적 서버(`python3 -m http.server`)의 `index.html`. `main` 미변경.
- 캐시명: `my-ai-office-pwa-v9-<build>` (실측 `my-ai-office-pwa-v9-d65a698289`)
- 기준: `mapVersion v9-alpha-002` · `catalogVersion v9-catalog-002` · `v9-actors-002` · projection-lock (64×32, 원점 600,154, 18×18, height 96px/unit)
- 검증 환경: headless Chromium 159 (Playwright, Linux, software GL) · desktop 1280×1000 · mobile 390×844 (DPR 2, `is_mobile`, 터치)
- 실기기: **검증 대기** (Android 실기기·PWA 설치는 D6)

---

## 1. 기능별 상태

| 항목 | 상태 | 증거 |
|---|---|---|
| 레거시 감정·모션·마스크·좌석 보정 제거 | **완료** | `docs/d4-legacy-removal.md` 53행 대조표. 정적 참조 0건 |
| 레거시 에셋 파일 삭제 (chars 58 · v4 8 · bg 5 · masks.png) | **완료** | `git rm` 반영. 런타임 레거시 요청 **0건** |
| `sw.js` v9 네임스페이스 한정 캐시 + 빌드 프리캐시 | **완료** | 캐시 키 `my-ai-office-pwa-v9-d65a698289` 1개만 존재. 오프라인 재기동 8인 렌더 성공 |
| 8인 최소 시트(idle 1 / walk 4 / sit 1) · v9 규격 앵커 | **완료** | `assets/v9/actors/<id>/` 24파일. 발 앵커 (128,243)·착석 (128,190) 전원 일치 (`docs/actor-measurements.json`) |
| 8석 배치 데이터 (대표실 2 + AI사무실 6) | **완료** | `data/v9/map.json` furniture 8 · assignments 8 · spawns 8 · zones 2 |
| 그리드 이동 A* + 예약 충돌 방지 + DAG 깊이 정렬 | **완료** | `engine/navigation.js`(0.5타일 A*, 348/1296 차단, 문자열 당기기) · `engine/seat.js`(좌석·진입점 예약) · `engine/depth-dag.js`(edges 34, cycles 0, ambiguous 0) |
| 기존 UI 5종이 새 engine 위에서 동작 (업무대장·지시·수다·상태복사·날씨) | **완료** | `d4-test-results.json` → `desktop.ui` (아래 §4) |
| 레거시 에셋 요청 0 · 콘솔/페이지 오류 0 | **완료** | 46요청 전부 v9 파일, `consoleErrors []`, `pageErrors []`, `failedRequests []` |
| 8인 × 20회 = 160회 착석·이탈 (데스크톱·모바일 각각) | **완료** | 양쪽 160/160 PASS, 부양·발 노출·중복 렌더·DAG 순환·미끄러짐 **각 0** |
| 5종 조명 전환 좌표 불변 | **완료** | am/pm/night/rain/snow 전부 동일(유닛 32개 drawRect 비교) |
| 스크린샷 육안 검수 (데스크톱·모바일·밤·낮·비·눈·말풍선·걷기·지시 탭·상세) | **완료** | `qa/evidence/d4-01~13` (아래 §5). `read_file`로 직접 확인 |
| Android 실기기(터치·PWA·FPS·메모리) | **검증 대기** | D6 예정. headless FPS 60은 참고값 |
| 활동 기록·알림 보관함(V76) | **미구현** | 연출 이벤트에 묶여 제외(다음 단계 후보) |
| walk 4방향 시트 | **부분 완료** | SW 1방향만 제작(Phase 1 규격). 나머지 방향은 SW 시트로 표시 |

---

## 2. 착석·이탈 160회 자동 검증

원본: `qa/evidence/d4-test-results.json` → `desktop.seatTest`, `mobile.seatTest`

| 항목 | desktop 1280×1000 | mobile 390×844 |
|---|---|---|
| 시도 / PASS | 160 / **160** | 160 / **160** |
| 부양(`floatingPx` > 2) | 0 (전 회 0.000px) | 0 |
| 발 노출(`footExposurePx` > 0) | 0 | 0 |
| 중복 렌더 | 0 | 0 |
| 순서 검증 `chair-back < actor < chair-seat < desk-top < monitor` | 160/160 | 160/160 |
| DAG 순환 | 0 | 0 |
| 좌석 미끄러짐(`seatSlipPx`) | 0 | 0 |
| 예약 충돌 차단 | 타인 요청 `seat_reserved`, 본인 재요청 `actor_busy` | 동일 |
| 소요 | 2,535ms | 2,538ms |
| 격자 왕복(324칸) | 324/324, 오차 0 | 동일 |

- 착석 접촉점 계산: `contact = toScreen(seat.ground) − seatHeightPx(28.8)`; sit 앵커 (128,190)을 같은 좌표에 그리므로 부양 0.
- 발 노출 판정: 착석 접촉선 아래(z 기준) 캐릭터 불투명 픽셀 중, 앞 레이어(의자 좌판·상판·모니터)에 가려지지 않은 픽셀 수.
- 8인 좌석: `boss_desk`·`wife_desk`(대표실) + `ai_desk_1~6`(AI 사무실).

## 3. 투영·8인 앵커 실측

`docs/actor-measurements.json` (생성: `tools/make_actors_v9.py`, 알파 bbox 실측)

| actor | idle 상단 | sit 접촉 마지막 행 | sit 앵커 | walk 상단 흔들림 | walk 하단 |
|---|---|---|---|---|---|
| boss(윤찌) | 43 | 189 | (128,190) | 0px | 243 ×4 |
| wife(은진) | 41 | 189 | (128,190) | 0px | 243 ×4 |
| pickle(피클) | 21(새싹 포함) | 189 | (128,190) | 0px | 243 ×4 |
| gpt | 42 | 189 | (128,190) | 0px | 243 ×4 |
| gemini | 29 | 189 | (128,190) | 0px | 243 ×4 |
| claude | 41 | 189 | (128,190) | 0px | 243 ×4 |
| grok | 41 | 189 | (128,190) | 0px | 243 ×4 |
| muse | 33 | 189 | (128,190) | 0px | 243 ×4 |

- 8인 공통 발 앵커 **(128,243)**, 착석 엉덩이 앵커 **(128,190)**, 256×256 셀, 배율 0.55.
- idle 신체 높이(발 243 → 머리 본체 상단) 200~214px, 머리 장식(새싹·후드) 포함 최대 222px — 계획 §3.3의 190~220 예비 범위와 장식 제외 원칙에 부합.

## 4. 앱 UI 동작 (5종)

`desktop.ui` (업무 6건을 실제 응답과 같은 모양으로 주입해 확인)

| 확인 | 결과 |
|---|---|
| 탭 전환(현황판↔업무 지시) | PASS |
| 업무 목록 렌더 | **6건** (`#task-list .task`) |
| KPI | 전체 **6건** · 완료 **1건** |
| 상태 필터 · 분야 필터 · AI 칩 | 7 / 4 / 4개 렌더 |
| 업무 지시 초안 자동 저장 | PASS (`new_task_draft.title = "D4 검증용 초안"`) |
| 수다모드 토글 | ON/OFF 전환 + 말풍선 1개 발생, `office_chat_mode` 저장 |
| 날씨·시간대 5종 토글 | am/pm/night/rain/snow 전부 프리셋 전환 + `office_tod` 저장 |
| 현재 상태 복사 | 600자 생성, ①~④ 섹션 포함, 주입한 업무 제목 포함 |
| 캐릭터 선택(로스터·캔버스 탭) | `gpt`/`gemini` 선택, 상세 패널에 이름·역할·배지·착석 구역·업무 2건 표시 |
| 업무→배지 매핑 | pickle 대기 · gpt 작업중 · gemini 작업중 · claude 검토 · grok 검토 · muse 업무 없음 |

GAS 계약: `gas-adapter.js` **변경 0**. 미설정 상태에서 `api/refresh`는 13–34행 가드로 네트워크 없이 실패 → 화면은 "연결 지연 · 저장본"으로 표시(허위 실시간 표시 없음).

## 5. 스크린샷 (모두 `read_file`로 육안 확인)

| 파일 | 내용 |
|---|---|
| `qa/evidence/d4-01-desktop-seated.png` | 8인 전원 착석, 대표실/사무실 구역 라벨, 이름+배지 pill |
| `qa/evidence/d4-02-desktop-night.png` | 밤 조명(어둡게)+모니터 발광 |
| `qa/evidence/d4-03-desktop-rain.png` / `d4-04-desktop-snow.png` / `d4-05-desktop-pm.png` | 비·눈·오후 |
| `qa/evidence/d4-06-desktop-zoom.png` | 착석 확대(의자 뒤→캐릭터→좌판→상판→모니터) |
| `qa/evidence/d4-07-desktop-bubbles.png` | 말풍선 3개 + 배지 |
| `qa/evidence/d4-08-desktop-walk.png` | 이탈·보행 중 자세 |
| `qa/evidence/d4-09-desktop-order-tab.png` | 업무 지시 탭(초안 유지·자동 저장 시각) |
| `qa/evidence/d4-10-desktop-full.png` | 전체 화면 + GPT 상세 패널 + 로스터 |
| `qa/evidence/d4-11-mobile-full.png` | 390×844 전체 |
| `qa/evidence/d4-12-mobile-night.png` | 390×844 밤 |
| `qa/evidence/d4-13-mobile-detail.png` | 390×844 캐릭터 탭 → 상세 패널 |

## 6. PWA·오프라인

| 확인 | 결과 |
|---|---|
| 등록된 SW scope | `http://127.0.0.1:8142/` |
| CacheStorage 키 | **`my-ai-office-pwa-v9-d65a698289` 1개** (v6·타 저장소 캐시 건드리지 않음) |
| 프리캐시 | `data/v9/cache-manifest.json` 50파일, all-or-nothing(`addAll`) |
| 오프라인 재기동 | `set_offline(true)` 후 reload → 부팅 성공, **8인 전부 렌더** |
| GAS 요청 | 가로채기·캐시 없음(`script.google.com`·`/api/(refresh|pipe)` 통과) |

## 7. 실패 항목·남은 일

- 실패: 없음 (D4 자체 기준 내). 
- 검증 대기: Android 실기기 터치·PWA 설치·실측 FPS/메모리 — D6.
- 부분 완료: walk 4방향 중 SW 1방향(계획 §3.1 Phase 1 허용 범위). 나머지 방향 시트는 Phase 2.
- 미구현: 활동 기록·알림 보관함(연출 이벤트 의존), 기념일 축하 연출(목록 등록·삭제만 유지), 회의·휴식 가구.
- 알려진 한계(디자인, P2): 8인 시트는 기존 클레이 디자인을 참조해 새로 그린 정밀 합성이며 생성 이미지 대비 표정·소품 단순화. 대표실/사무실 구분은 바닥 라벨과 책상 색(월넛/오크)만 사용.

## 8. 보존 확인

| ref | 커밋 |
|---|---|
| `main` / `origin/main` | `420b2633afb785da10d43bad96afe77d49999a89` (변경 0, 푸시 0) |
| `archive/v8.4` / `origin/archive/v8.4` | `420b263…` |
| 태그 `v8.4` | `420b263…` |
| 작업 브랜치 | `rebuild/v9.0` — D3 `7139530` 위 D4 커밋 |

**판정: D4 범위 내 GO** (D5 인계 가능). 실기기 검증은 D6 대기.

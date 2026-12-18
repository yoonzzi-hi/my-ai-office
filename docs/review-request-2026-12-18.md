# [v9.0 코드 검수 요청] MY AI OFFICE — 현재 코드 전문 (2026-12-18)

이 문서와 함께 첨부한 파일이 **지금 GitHub Pages에 배포되어 실제로 도는 코드 전문**입니다. 줄 번호를 인용해 구체적으로 검수해 주세요. 답변은 한국어로 부탁합니다.

## 0. 첨부 파일

| 파일 | 내용 |
|---|---|
| `01_index_inline.js` | `index.html`의 인라인 `<script>` 3개 전문(원본 줄번호 주석 포함). 메인 UI 스크립트가 원본 `index.html` 1280~3286줄 |
| `02_app_office.js` | `app/office.js` — v9 부트스트랩·월드 로드·틱 루프·카메라(핀치/팬) |
| `03_engine_all.js` | `engine/renderer.js` · `loader.js` · `seat.js` · `navigation.js` · `depth-dag.js` · `projection.js` 전문(파일별 헤더 주석) |
| `04_sw.js` | `sw.js` — 서비스워커(프리캐시 all-or-nothing, 빌드 해시 캐시) |
| `05_gas-adapter.js` | `gas-adapter.js` — 업무(GAS) 계약 레이어. **v8.4에서 그대로 유지 중, 수정 금지 영역** |
| (본 문서) | 진행사항·검증 수치·제약·질문 |

데이터 파일은 스키마만 요약합니다(§4). 이미지 에셋은 첨부하지 않았습니다.

## 1. 무엇을 만들고 있나

- 윤찌 님이 쓰는 개인용 **2.5D 아이소메트릭 AI 오피스 PWA**(GitHub Pages 정적 배포, Canvas 2D, 1200×800 논리 좌표).
- 사무실에 AI 직원 6명 + 사장 2명 = 8인이 착석·이동하고, 업무 보드(HUD)에서 업무 카드를 처리.
- 2026-12-17 v8.4(픽셀 마스크 방식)를 **v9.0으로 재구축** 중: 빈 방 1장 + 파츠 분리 가구 + Y정렬(깊이 DAG) + 그리드 A*.
- 이 대화 스레드에서 확정한 설계(2:1 디메트릭 64×32, 원점 600,154, 18×18, 96px/unit, 앵커 (128,243)/(128,190), scale 0.55)를 그대로 구현했습니다.

## 2. 진행사항 (D1~D7 완료, Phase 2-B P2 4건 완료)

| 단계 | 내용 | 결과 |
|---|---|---|
| D1 | v8.4 영구 보존(`archive/v8.4` = 태그 `v8.4` = `420b263`), 레거시 인벤토리 57행, api-contract | 완료 |
| D2 | 투영 실측·잠금(고도 30°·방위 45°, 64×32, 원점 600,154, 18×18) | 완료 |
| D3 | 빈 방 기준판(코너 최대 0.65px), 책상 파츠, 캐릭터 시트(idle·walk·sit), engine 모듈, `lab/phase1.html`, 착석 20/20 | 완료 |
| D4 | 레거시 제거(런타임 레거시 요청 0), 8인·8석, A*(1,296칸 중 348 차단), DAG(edge 34·cycle 0), 착석 160/160 | 완료 |
| D5 | 도달성 480경로 단절 0, 5종 조명 좌표 불변, 오프라인→재기동→복귀, 업무 UI 회귀 | 완료 |
| 다듬기 | 선택 표시 교체, 배지 폴백 통일 | 완료 |
| UI B안 | 타이쿤 HUD(유리 HUD·리소스 칩·업무 보드 드로어·4아이콘 독·더보기 시트), Pretendard 4단계 타이포(18/700·13/600·14/500·11/500, 9px 이하 0) | **임시완료** |
| 제스처 | 무대 핀치 줌 1.0~2.4배, 상하/좌우 드래그 팬(가시 영역 클램핑), 두 번 탭 리셋, 탭 인정 1200ms | 완료(안드로이드 실기기 확인) |
| D6 | 윤찌 님 Android 실기기 확인(드래그·핀치·더블탭) | 완료(실측 FPS·발열 미수집) |
| D7 | Phase 1 최종 보고 | GO |
| Phase 2-B P2 | 책상 상판 X자(알파 구멍) 0px, 창유리 마스크로 비/눈 창살 깊이, 밤 창밖 틴트(유리 휘도 129.2→68.3), 접지 AO 44개 | 4건 PASS |

### 현재 상태값
- 브랜치 `rebuild/v9.0` = `main` = 커밋 `301f818`, 라이브 빌드 `sw.js BUILD = 0787421ee0`, 프리캐시 52파일.
- 라이브: https://yoonzzi-hi.github.io/my-ai-office/ — `__V9__.ready=true`, `validation.ok=true`, 콘솔/페이지/요청 오류 0/0/0, 5종 프리셋 8인·32파츠 렌더.
- 성능(헤드리스, 8인×20라운드 스트레스): FPS 60.0, draw p95 16.8ms, 33ms 초과 0, JS 힙 9.54MB, DOM 515, interval 4.
- 자동검증 도구: `tools/run_p2_test.py`(18/18), `run_p2_stress.py`(160회), `run_gesture_test.py`, `run_ui_b_test.py`, `run_polish_test.py` 전부 통과.

### 알려진 문제(이번에 고치려는 것)
1. `tools/run_d4_test.py`, `tools/run_d5_test.py`가 **UI B안(f6503aa) 이전 DOM 선택자**(`#tabbtn-order`, `.seg[data-seg=…]`, `#panel-*`)를 조작해 `TypeError … null`로 중단됨. 변경 전 커밋에서도 동일 실패 → 회귀는 아니고, 선택자 갱신이 남은 일.
2. GAS 실연동 미완(상단 `🔴 연결 지연`) — **이번 작업 범위 아님**.
3. Phase 2-C 공간 확장·가구 자유배치 — **사용자 미확정, 손대지 말 것**.
4. P2-8 성능 최적화 3종(실기기 병목 확인 후) — 후보로만 대기.

## 3. 제약 (반드시 지켜야 함)

- 유료 엔진·서버·결제·외부 CDN 금지. Canvas 2D, 빌드 도구 없음(ES 모듈 + 정적 파일).
- `gas-adapter.js`·GAS 업무 계약·저장값(업무 상태 한국어 `대기/진행중/검토필요/완료/승인`) **불변**.
- `archive/v8.4`(태그 `v8.4`=`420b263`) **불변**.
- 데이터 스키마 `map.json`/`actors.json`/`furniture-catalog.json`/`environments.json`의 기존 필드는 하위호환 유지(필드 추가는 가능).
- 모바일(Android Chrome, 390×844 DPR2)이 1순위. 60fps 유지, 터치 제스처 유지.
- v9.0 구조(빈 방+파츠+Y정렬+A*)를 뒤엎는 재설계 제안은 이번 범위 아님.

## 4. 데이터 스키마 요약

```jsonc
// data/v9/map.json  (실제 키 — 초기 문서의 stations/blocked 표기는 틀렸다)
{ "schemaVersion":1, "mapVersion":"v9-alpha-002", "room":{"src":"assets/v9/room-base.png"} /*1200x800*/,
  "projection":{ "tileW":64, "tileH":32, "originX":600, "originY":154, "cols":18, "rows":18, "heightPxPerUnit":96 },
  "zones":[ {"id":..,"label":..,"labelAt":{"x":..,"y":..}} ],
  "walkable":{ "polygon":[[0.4,0.4],[17.6,0.4],[17.6,17.6],[0.4,17.6]] },
  "furniture":[ {"id":"ai_desk_1","defId":"desk-a","x":..,"y":..,"facing":"NE","zone":..} /* 8개 */ ],
  "assignments":{ "pickle":"ai_desk_1:seat_1", ... }, "spawns":[ {"actorId":"pickle","x":7.5,"y":3.0} ],
  "weatherAreas":[ {"polygon":[[...]], "mask":{"src":"assets/v9/window-glass-mask.png","x":788,"y":112,"w":176,"h":166}, "glassPixels":9687} ] }
// data/v9/actors.json
{ "schemaVersion":1, "actorsVersion":"v9-actors-002", "cell":[256,256],
  "actors":[ { "id":"claude", "displayName":"클로드", "role":.., "portrait":.., "scale":0.55,
   "poses":{ "idle":{"SW":{"src":..,"frames":1,"fps":..,"anchor":[128,243],"cell":[256,256]}},
              "walk":{"SW":{...}}, "sit":{"SW":{...,"anchor":[128,190],"measured":true}} } } ] }
// data/v9/furniture-catalog.json
{ "schemaVersion":1, "catalogVersion":"v9-catalog-002",
  "defs":[ { "id":"desk-a", "variants":{ "NE":{ "parts":[ {"id":"chair-back","src":..,"local":{...},"anchorPx":{...},"size":{...},"bounds":{...},"localOrder":..}, ... ],
     "slots":[ {"id":"seat_1","groundLocal":{...},"entryLocal":{...},"seatHeightPx":..,"facing":"SW","capacity":1} ],
     "order":["chair-back","actor:seat_1","chair-seat","desk-top","monitor"],
     "footprint":{"w":2,"d":1}, "colliders":[..], "ao":{"legs":[[..,..]],"legRadiusPx":11,"bodyPool":true} } } } ] }
// data/v9/environments.json
{ "schemaVersion":1, "environmentsVersion":"v9-env-001",
  "presets":[ {"id":"am","blend":"multiply","color":..,"opacity":..,"shadow":{...}}, ... ,
    {"id":"night","weatherTint":"#1E2742","weatherTintTop":"#141C33","weatherTintBottom":"#2A3550","weatherTintAlpha":0.74},
    {"id":"rain","weather":"rain","weatherCount":110}, {"id":"snow","weather":"snow","weatherCount":95} ] }
```

## 5. 검수 요청 (우선순위 순)

### ① 정확성 — 잘못된 부분 / 잠재 버그 · 누수 · 경합 조건
- `app/office.js` 틱 루프: `requestAnimationFrame` 중복 예약, 백그라운드 탭 복귀 시 dt 폭주, `visibilitychange` 처리.
- `engine/seat.js` 상태 전이(idle→walk→sit→work→stand)에서 **연속 탭·좌석 재요청·도중 이탈** 시 상태가 꼬이거나 좌석이 잠긴 채 남는 경로가 있는지.
- `engine/navigation.js` A*: 재탐색 폭주(경로 없음 반복), 경로 캐시 무효화, 대각 이동 시 모서리 관통.
- `engine/depth-dag.js`: 순환 시 폴백이 안정적인지, 동순위 정렬이 프레임마다 흔들리지 않는지.
- `engine/renderer.js`: 스크래치 캔버스 재사용/누수, `save()/restore()` 짝, `globalCompositeOperation`·`clip` 복원 누락, 마스크 캔버스 매 프레임 재생성 여부.
- `index.html` 인라인 스크립트: 이벤트 리스너 중복 등록(패널 열 때마다 addEventListener 등), `setInterval`/`setTimeout` 정리, 업무 카드 렌더 시 innerHTML 재생성 비용.
- `sw.js`: 캐시 정리 범위가 같은 origin의 다른 프로젝트 캐시를 지울 위험, 업데이트 타이밍(stale-while-revalidate vs network-first), `skipWaiting` 처리.
- 카메라 핀치/팬: 좌표 변환(`getBoundingClientRect`·DPR), 두 손가락 시작점 보정, 제스처 중 탭 오인.

### ② 모바일 성능·렌더링·메모리·터치 최적화
- 매 프레임 다시 그리는 영역을 줄일 수 있는 곳(정적 배경·바닥·벽 오프스크린 캐시 등)과 그때의 정확한 구현 위치.
- 이미지 디코딩/`imageSmoothingEnabled`/DPR 상한, 캐릭터 시트 atlas 대신 개별 PNG를 쓰는 현재 구조의 비용.
- 8인 스프라이트 + 파츠 32개 + 파티클(비 110·눈 95)에서 60fps 여유를 확보할 구체적 수치·코드.
- 터치: `touch-action`, `passive`, 좌표 소수점 처리, 1200×800 논리 좌표 스케일링.
- 메모리: `Image` 재사용, 캐시 캔버스 해제, `document.createElement('canvas')` 누적.

### ③ 테스트 하네스 보완
- `run_d4_test.py`/`run_d5_test.py`의 UI B안 선택자 불일치를 **현재 DOM 기준으로** 고치는 방법(어떤 선택자를 무엇으로 바꿔야 하는지). 현재 HUD DOM 구조는 `01_index_inline.js`에 있습니다.
- 헤드리스 검증이 놓치기 쉬운 항목(제스처 경합, 백그라운드 복귀, 오프라인 전환) 중 꼭 추가할 것.

### ④ 답변 형식
- 항목마다 **`파일:줄` → 증상 → 원인 → 수정 코드(그대로 붙여넣을 수 있는 수준) → 위험도(상/중/하) → 검증 방법** 순서로.
- 이번에 **바로 반영해도 안전한 것**(버그·최적화·선택자)과 **나중에/사용자 결정이 필요한 것**을 명확히 구분.
- 확신이 없는 부분은 "확인 필요"로 표시해 주세요. 추측을 사실처럼 쓰지 말아 주세요.

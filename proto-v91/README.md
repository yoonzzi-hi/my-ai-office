# MY AI OFFICE v9.1 시제품 — proto-v91 (Phase 1)

제3안(표준 규격 하이브리드) **Phase 1 시제품**: 표준 AI 책상 1세트 + 피클 착석.
운영 중인 v9.0 본앱(`/index.html`, `sw.js`, `assets/v9/*`, `data/v9/*`)은 **한 파일도 변경하지 않았습니다.**
이 폴더는 GitHub Pages의 별도 경로 `https://yoonzzi-hi.github.io/my-ai-office/proto-v91/` 로만 열립니다.

## 2026-12-21 서비스 워커 캐시 우회 (v4 그대로, 캐시만 수정)

- 실기기에서 v1(`v9.1-proto-p1 · 5FPS · keyboard (747, 333.5)`)이 계속 보이던 원인은 `/my-ai-office/` 스코프 `sw.js`가 `/proto-v91/` 요청까지 가로채 `cache.match(..., { ignoreSearch: true })`로 옛 캐시를 반환했기 때문입니다.
- `sw.js` fetch 핸들러에 `if (url.pathname.indexOf('/proto-') !== -1) return;`을 추가 — `/proto-` 미리보기는 서비스 워커가 절대 가로채거나 캐시하지 않습니다.
- `sw.js` `BUILD = 579db8c266` == `data/v9/cache-manifest.json` `build` (135 files) — 새 워커 설치 시 기존 `my-ai-office-pwa-v9-ecf97bc899` 캐시는 activate에서 삭제됩니다. v9.0 본앱 UI/로직/에셋은 변경 없음.
- `index.html` `loadImage`/`layout.json` 에 `?v=fix4` 쿼리를 붙여 HTTP 캐시도 우회합니다.
- 같은 v4 내용을 새 경로 `https://yoonzzi-hi.github.io/my-ai-office/proto-v91-v4/` 에도 둡니다(구 서비스 워커가 제어 중인 첫 방문에서도 캐시 미스 → 바로 v4).

## 2026-12-21 수정 (v4) — 짧은 팔 원본 피클 복원 + 몸통은 책상 뒤 + 앞발만 키보드 위 (현재)

사용자 피드백: v3의 "팔을 앞으로 뻗은" 원화는 *"너무 기괴해 못생겼어"* → **v3 폐기**, *"팔은 기존 디자인 그대로 두고 타이핑 치는 모션이 어려운거야?"* →
기존 귀여운 치이카와풍 **짧은 팔 피클 원본(2172×724 4프레임 시트, `work/v90/proto91/raw/pickle_sit_draft.png`)** 을 그대로 복원하고 레이어 구조만 고쳤습니다. 신규 이미지 생성·인페인트 없음.

- **`sit_body.png` (256×256, 1프레임)** — 원본 **F1 프레임 그대로**(양 앞발이 모두 낮은 프레임). 책상 스프라이트의 실루엣(알파) 아래를 잘라 **`desk` 뒤 레이어**로 그림.
  → 머리·몸통·사원증·어깨·짧은 상완 전체가 책상 뒤에 들어가고 책상이 배·옆면·하체를 100% 가림. F1을 쓰는 이유: 몸통 레이어에 정지된 앞발이 겹쳐 보이지 않음(렌더 실측 정지 앞발 가시 px 0).
- **`sit_arms.png` (1024×256, 4프레임, 8fps)** — 원본 4프레임에서 **동글동글한 앞발(손) 두 개만** 타원 실루엣(경계 실측 피팅, `work/v90/proto91/v4/paw_ellipses.json`)으로 분리. 소매·몸통 옆면·사원증 픽셀 0. `keyboard` 위 레이어.
  - 원본 시트의 실제 좌우 교대 이동을 그대로 사용: **F0/F2 = 왼발 누름·오른발 들림, F1/F3 = 왼발 들림·오른발 누름**.
  - 상승량(화면 logical px 실측): **왼발 4.00px, 오른발 5.42px**(F0→F1 기준) · 8fps(125ms).
  - 앞발 중심(화면 logical px): F0 L(731.86, 331.02)/R(760.41, 327.58) · F1 L(732.52, 327.02)/R(758.77, 333.00) · F2·F3 동일(±0.07).
- **좌표(`layout.json`)** — `actor.scale 0.39`·`anchor [128,235]` 유지(머리 폭 155 sprite = v2/v3와 동일). `actor.contact (752.0, 338.3)` → **(752.0, 337.4)** (0.9px 위: 내려온 왼발이 책상 앞모서리·앞판을 덮지 않게) → `drawRect (702.08, 245.75, 99.84, 99.84)`.
- **키보드 이동** — `keyboard-std` **`(726, 321)` → `(728, 320)` = (2.0, −1.0)**, 책상 깊이 방향(뒤쪽, 피클 몸 쪽)으로 약 2.3px 당김. `topQuad T(735.3,320.0) R(765.4,329.4) B(758.7,339.4) L(728.0,328.3)` · `keyboardMount (746.85, 329.28)`. 크기 38×20 유지.
- **렌더러(`index.html`)** — 레이어 순서 동일 `room-shell → chair-back → chair-seat → actor-body → desk → desk-contact-AO → keyboard → hand-contact-shadow → actor-arms → monitor`. `handContactShadow` 클립을 키보드 상면 → **책상 상판(`topSurfaceQuad`)** 으로 확장(눌린 앞발 아래 접촉 그림자가 양쪽 모두 보이게). 그 외 런타임 변경 없음.
- **실측(로컬·라이브)** — 책상 앞판/다리/옆면 피클 침범 **0px**(4프레임 모두), 앞판 초록 픽셀 0, 상판 밖 변경 0(`forbiddenDiffPx 0`).
  - `sit_arms`는 4프레임 모두 `topSurfaceQuad` 밖 책상 픽셀 **0** (`armsPxOnDeskFront [0,0,0,0]`).
  - **F0/F2(오른발 들림)에서 오른발 윗부분이 책상 뒤 모서리선 위로 최대 4.37px 올라와 몸통(어깨) 앞에 보임** — 원본 시트에서 앞발이 몸 앞에 있는 그림 그대로이며, 책상이 없는(몸통 위) 영역임. `topSurfaceQuad` 안 키보드·상판 위에서는 나머지 앞발이 4~5px 교대 타이핑.
  - 앞발 픽셀 중 키보드 상면(topQuad) 위 비율: F0/F2 **38.6%**, F1/F3 **67.1%** (앞발 두 개 폭 합 41px > 키보드 상면 폭 31px — 양 끝은 키보드 바깥 상판·모니터에 일부 걸침).

캡처·검증: `downloads/v91-proto-v4-2026-12-21/` (`local-v4-*`, `live-v4-*`, `compare-before-after-v3-to-v4*.png`, `compare-before-after-v2-to-v4*.png`).

## 이전 이력

### 2026-12-21 v3 — "팔을 앞으로 뻗은" 새 착석 원화 (폐기)

ChatGPT로 새 착석 상체 원화를 생성해 `sit_body`(책상 상판 실루엣 위쪽만) + `sit_arms`(상판 위로 뻗은 앞팔·앞발만, `topSurfaceQuad` 클립)로 반영.
실측은 통과했으나(앞판 침범 0px) 사용자가 긴 팔 디자인을 *"너무 기괴해 못생겼어"* 라며 거절 → v4에서 전부 폐기. (캡처: `downloads/v91-proto-v3-2026-12-21/`, 커밋 `608f90d`·`5886173`)

### 2026-12-21 v2 — "피클-책상 합체" & "타이핑 모션 안 보임" (이력)

사용자 실기기 피드백 *"피클 몸과 손이 책상과 겹쳐져있고 … 피클과 책상이 합체한거고 타이핑치는 모션이라고는 생각하기가 어렵네"* →
클로드·제미나이·지피티 3사 최종 취합안을 `proto-v91/`에만 반영(신규 이미지 생성 없이 기존 2172×724 4프레임 시트 재가공).
anchor 235, 키보드 34×18@(730,325.7) → 38×20@(726,321), 손 접촉 그림자 추가. 그러나 어깨~소매 전체를 `sit_arms`로 분리해 책상 위로 소매가 올라오는 한계가 있었음(v3에서 교체됨). (기록: `downloads/v91-proto-fix-2026-12-21/`)

## 1. 화면에서 볼 수 있는 것

- `전체 화면` — 1200×800 방 전체(새 책상 1세트가 피클 자리에만 적용)
- `피클 책상 2× / 3×` — 피클 책상 클로즈업
- `손·키보드 4×` — 양손·키보드 클로즈업
- `F0~F3` / `▶ 재생` — `sit_arms` 4프레임(**8fps**) 수동·자동 재생
- `접촉점·바운드 표시` — seatContact / keyboardMount / handL·handR / 레이어 박스
- `피클 표시` 해제 — 표준 책상 1세트(의자·책상·키보드·모니터)만 보기

## 2. 에셋과 좌표 (`layout.json`, v4)

| 레이어 | 파일 | 월드 표시(logical px) | 비고 |
|---|---|---|---|
| room-shell | `assets/room-shell.png` (1200×800) | (0,0) | `assets/v9/room-base.png`에서 **ai_desk_1만** 마스크 제거·카펫 복원 (변경 11,491px, ROI 밖 0px) |
| chair-back / chair-seat | `assets/desk-std-ai/chair-back.png` · `chair-seat.png` (84×115 @2x) | x734 y296 w42 h57.6 | ChatGPT 생성 chair-std를 등받이/좌판 분할 |
| desk | `assets/desk-std-ai/desk-std-ai.png` (186×148 @2x) | x691.5 y305 w93 h74.1 | ChatGPT 생성 `desk-std-ai` 정규화 (v3와 동일) |
| keyboard | `assets/desk-std-ai/keyboard-std.png` (68×36 @2x) | **x728 y320 w38 h20** | v2/v3 `(726,321)`에서 **(+2.0, −1.0)** 이동. topQuad T(735.3,320) R(765.4,329.4) B(758.7,339.4) L(728,328.3) |
| monitor | `assets/desk-std-ai/monitor-std.png` (62×65 @2x) | x703 y300 w31 h32.7 | ChatGPT 생성 `monitor-std` 정규화 |
| actor-body | `assets/pickle/sit_body.png` (256×256, 1프레임) | scale 0.39, anchor [128,235], contact (752.0,337.4) → drawRect (702.08,245.75) | 원본 F1 그대로, 책상 실루엣 아래 제거 — **desk 뒤** |
| actor-arms | `assets/pickle/sit_arms.png` (1024×256, 4프레임, **8fps**) | 동일 좌표계 | **앞발(손) 두 개만** 분리, 원본 4프레임 좌우 교대 이동 그대로 — **keyboard 위** |

접촉점: `seatContact (752.0, 337.4)` · `keyboardMount (746.85, 329.28)` · `leftHandTarget (731.86, 331.02)` · `rightHandTarget (758.77, 333.0)` · `monitorMount (718.5, 316.4)`
책상 상판(2:1 디메트릭) 코너: L(693,319) T(718,304) R(784,337) B(759,352)

## 3. 생성·정규화 경위

- 원본 시트: `work/v90/proto91/raw/pickle_sit_draft.png` (ChatGPT 생성 2172×724 4프레임, 2:1 시트 — v1/v2에서 사용)
- **v4 생성 스크립트**: `work/v90/proto91/v4/make_pickle_sit_v4.py`
  - 시트 4프레임 crop(공통 원점 424×605) → 알파 램프(`clip((a−25)/45)`) → premultiplied LANCZOS로 cell 256 배치(스케일 0.36993 = 155/419, PAD(50,18)). 프레임 간 정렬 실측(눈 위치 차이 ≤1px) 유지.
  - `sit_body` = F1 cell. 책상 스프라이트 알파(`desk-std-ai.png`, canvas 2x 실좌표)로 실루엣 아래를 페이드 컷.
  - `sit_arms` = 프레임별 좌·우 앞발 타원(경계 실측 → `cv2.fitEllipse` 트림 피팅, `work/v90/proto91/v4/paw_ellipses.json`) 마스크. shrink 0.7 cell px·feather 1.8 cell px.
  - 배치 미리보기·기하 체크: `work/v90/proto91/v4/preview_v4.py` · `check_geom_v4.py` (키보드 오프셋·접촉점 그리드 탐색 결과 `(2,−1)`·contact y 337.4 채택)
  - QA(Playwright): `work/v90/proto91/v4/review_shots_v4.py` · `verify_v4.py`
- 이전 스크립트(v1/v2/v3): `work/v90/proto91/make_pickle_sit.py`, `make_pickle_sit_v2.py`, `v3/make_pickle_sit_v3.py` (v3 원화 `work/v90/proto91/v3/raw/`)

## 4. 로컬·라이브 검증 요약

- 로컬: `downloads/v91-proto-v4-2026-12-21/local-v4-verify.json` · `local-v4-pixelcheck.json` — 콘솔·페이지·요청 오류 0 (`qa/proto-v4-verify-local.json`, `qa/proto-v4-pixelcheck-local.json`)
- 라이브: `https://yoonzzi-hi.github.io/my-ai-office/proto-v91/` — 배포 커밋 **`7377776`** (main 5886173 → 7377776 fast-forward), `layout.json` version `v9.1-proto-p1-fix4 (2026-12-21)`, `live-v4-verify.json`·`live-v4-pixelcheck.json` 콘솔·페이지·요청 오류 0, 로컬과 동일 픽셀 결과 (`qa/proto-v4-verify-live.json`, `qa/proto-v4-pixelcheck-live.json`)
- 운영 v9.0: `https://yoonzzi-hi.github.io/my-ai-office/` — `sw.js` BUILD `ecf97bc899` 그대로 (v9.0 앱/자산 무변경, `git diff --stat HEAD~1 -- . ':!proto-v91'` 0건)

### 2026-12-21 v4 실측 (로컬 = 라이브 동일)

- 콘솔 오류 0 · 페이지 오류 0 · 요청 실패 0 · HTTP 4xx/5xx 0
- drawRect(body)=drawRect(arms)=(702.08, 245.75, 99.84, 99.84) — 차이 0
- `desk_front`(앞판·다리·옆면) 변경 픽셀 **0** (4프레임) · 앞판 초록 픽셀 0 · 허용 영역(`topSurfaceQuad` ∪ 뒤 모서리선 위) 밖 변경 0
- 상판 위 변경 픽셀 F0 932 / F1 1187 / F2 928 / F3 1182 · 뒤 모서리선 위(몸통 고정) 14,212 (4프레임 동일)
- `sit_arms` 책상 앞면 침범 0px(4프레임) · 앞발 픽셀 중 키보드 상면 38.6 / 67.1 / 38.5 / 67.0 %
- `sit_arms` `topSurfaceQuad` 밖(뒤 모서리선 위, 몸통 앞) 픽셀 F0 220 / F2 216 (최대 4.37 / 4.17px) · F1·F3 0
- 몸통(sit_body) 책상 앞판 위 가시 0 · 뒤 모서리선 아래 비-책상 영역 가시 0 (AA 혼합 띠만)
- 정지 앞발(몸통 레이어) 가시 픽셀 0 · `handInfo` 좌우 분할 정상(mid 111~113.5, F0 L(75.9,218.1)/R(149.1,209.3), F1 L(77.6,207.9)/R(144.8,223.2) cell px)

## 5. 알려진 한계 / 남은 아쉬움

- **들어 올린 오른발의 윗부분(F0/F2)이 책상 뒤 모서리선 위로 최대 4.37px** 올라와 몸통 어깨 앞에 보입니다. 원본 일러스트(앞발이 몸 앞) 그대로이고 책상 픽셀 침범은 0이지만, `topSurfaceQuad` "안쪽"만으로 엄밀히 자르면 공 모양이 뒤 모서리선에서 잘려 이상해져 클립하지 않았습니다.
- 원본 짧은 팔 자세라 두 앞발 사이 간격(중심 간 약 28px)이 키보드 상면 폭(약 31px)에 비해 넓어, **앞발 두 개 폭 합(41px)이 키보드보다 큽니다** → 양 앞발의 바깥쪽 일부가 키보드 옆 상판·모니터 뒤로 걸칩니다(키보드 위 비율 38.6~67.1%). 키보드 크기를 키우면 개선되지만 표준 세트 규격(38×20)을 유지했습니다.
- 원본 시트 4프레임은 실질적으로 2포즈(F0≈F2, F1≈F3) 교대라 8fps에서 L/R 4Hz 교대 리듬입니다(손가락 단위 움직임 없음).
- 왼발(화면 왼쪽 앞발)은 모니터(위 레이어) 뒤에 일부 가립니다(v1~v3와 동일).
- 피클 몸통이 의자(폭 42)보다 커서 의자 등받이는 거의 가려집니다(표준 세트 무변경 유지).
- 이 시제품은 `ai_desk_1` 한 자리만 교체한 정적 프리뷰입니다. 나머지 7석·걷기/일어서기·깊이 DAG 연동은 Phase 2 이후 작업입니다.

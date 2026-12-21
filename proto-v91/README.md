# MY AI OFFICE v9.1 시제품 — proto-v91 (Phase 1)

제3안(표준 규격 하이브리드) **Phase 1 시제품**: 표준 AI 책상 1세트 + 피클 착석.
운영 중인 v9.0 본앱(`/index.html`, `sw.js`, `assets/v9/*`, `data/v9/*`)은 **한 파일도 변경하지 않았습니다.**
이 폴더는 GitHub Pages의 별도 경로 `https://yoonzzi-hi.github.io/my-ai-office/proto-v91/` 로만 열립니다.

## 2026-12-21 수정 (v3) — "팔을 앞으로 뻗은" 새 착석 원화 (현재)

v2 반영 후에도 *"앞발 두 개가 몸 옆에 붙어 있다"*는 한계가 남아, ChatGPT(**PART 6 방식**)로 **새 착석 원화**를 생성해 반영했습니다.

- **ChatGPT 생성 (2026-12-21, 스레드 `6b268ce9-af98-83ec-9d01-0c2586ec3f95`)**
  - 이미지 1 `원목 책상 뒤에서 타이핑하는 피클-1.png` (1254×1254 RGBA) — 착석 마스터(가구 포함, 자세 검수용). 원본 `work/v90/proto91/v3/raw/master_with_desk.png`
  - 이미지 2 `타이핑하는 피클 마스코트-2.png` (1254×1254 RGBA) — **독립 착석 상체 원화(가구 없음)**. 원본 `work/v90/proto91/v3/raw/upper_only.png`
  - 자세: 몸통은 책상 뒤, 양 어깨에서 **두 팔을 앞으로 뻗어** 책상 상판을 넘어간 양 앞발이 키보드 위에 나란히 올라간 타이핑 자세
- **`sit_body.png` (256×256, 1프레임)** — 머리·몸통·어깨(팔 위쪽 포함). **책상 상판 뒷모서리 실루엣 위쪽만 남기고 아래를 잘라** `desk` 뒤 레이어로 그림 → 책상이 하체·배·옆면을 100% 가림.
- **`sit_arms.png` (1024×256, 4프레임, 8fps)** — **책상 상판(`topSurfaceQuad`) 위로 올라온 앞팔·앞발만** 분리.
  - 에셋 단계에서 `topSurfaceQuad` 안으로 클립(밖으로 나가는 픽셀 **0**) → **책상 앞판·다리·옆면을 가리는 픽셀이 원천적으로 0**.
  - 4프레임: 뒤 모서리선(변위 0) 고정 + 팔꿈치~손끝 가중 변위(smoothstep), 누른 손 scaleY 0.96(손바닥 아래끝 고정).
  - 상승량(화면 logical px): F0 L 0(누름)/R 5 · F1 L 3/R 2 · F2 L 5/R 0(누름) · F3 L 2/R 3 — 실측 L 최대 5.00px · R 최대 4.82px.
- **좌표(`layout.json`)**: `actor.contact (758.77, 332.21)` → `drawRect (708.85, 240.56, 99.84, 99.84)` · `anchor [128,235]` · `scale 0.39` 유지(피클 머리 폭 155 sprite = v2와 동일) · 책상·의자·키보드·모니터 표준 세트 **무변경**.
- **렌더러(`index.html`)**: 레이어 순서 동일 `room-shell → chair-back → chair-seat → actor-body → desk → desk-contact-AO → keyboard → hand-contact-shadow → actor-arms → monitor`. `measureHands()` 좌우 분할을 최대 빈 열(gap) 기준으로 변경(앞팔 두 덩어리 대응).
- **실측**: 책상 앞판/다리/옆면 피클 픽셀 침범 **0px**(4프레임 모두, `verify_v3.py`), 앞판 초록 픽셀 0, 허용 영역(상판 ∪ 뒤 모서리 위) 밖 변경 픽셀 0. 키보드 가시 **64.3 / 65.0 / 67.4 / 64.8 %**(v2 평균 35% → 개선).

캡처·검증: `downloads/v91-proto-v3-2026-12-21/` (`local-v3-*`, `live-v3-*`, `compare-before-after-f*.png`).

## 2026-12-21 수정 (v2) — "피클-책상 합체" & "타이핑 모션 안 보임" (3사 최종 취합안 반영, 이력)

사용자 실기기 피드백: *"피클 몸과 손이 책상과 겹쳐져있고 … 이 상태로는 피클과 책상이 합체한거고 타이핑치는 모션이라고는 생각하기가 어렵네"*
클로드·제미나이·지피티 3사 검수 → 지피티 최종 취합안(2026-12-21)을 `proto-v91/`에만 반영했습니다. (신규 이미지 생성 없이 기존 2172×724 4프레임 시트 재가공)

- **좌표**: `actor.anchor [128,220] → [128,235]`, `scale 0.39` 유지, 책상·의자·모니터 무변경.
- **키보드**: 34×18 @(730,325.7) → **38×20 @(726,321)** (중심 745,331). 키캡 실측 quad: T(733.3,321) R(763.4,330.4) B(756.7,340.4) L(726,329.3).
- **타이핑 모션(화면 logical px, −Y=위)**: F0 L 0(눌림)/R −5, F1 L −3/R −2, F2 L −5/R 0(눌림), F3 L −2/R −3 · **8fps(125ms)** · 누른 손만 손끝 scaleY 0.96 · 몸통 bob·머리 끄덕임·키 하이라이트 없음.
- **렌더러**: 런타임 클립 제거, `desk-contact-AO`(뒤 모서리 겹침 구간, 폭 1.5px·알파 0.12·블러 0.8px), `hand-contact-shadow`(6×2.5px · `#594321` · 눌림 0.20/들림 0.08 · 블러 0.6px · 키보드 상면 내부 클립).
- (v3에서 에셋·좌표가 위 항목으로 교체됨. v2 기록: `downloads/v91-proto-fix-2026-12-21/`)

## 1. 화면에서 볼 수 있는 것

- `전체 화면` — 1200×800 방 전체(새 책상 1세트가 피클 자리에만 적용)
- `피클 책상 2× / 3×` — 피클 책상 클로즈업
- `손·키보드 4×` — 양손·키보드 클로즈업
- `F0~F3` / `▶ 재생` — `sit_arms` 4프레임(**8fps**) 수동·자동 재생
- `접촉점·바운드 표시` — seatContact / keyboardMount / handL·handR / 레이어 박스
- `피클 표시` 해제 — 표준 책상 1세트(의자·책상·키보드·모니터)만 보기

## 2. 에셋과 좌표 (`layout.json`, v3)

| 레이어 | 파일 | 월드 표시(logical px) | 비고 |
|---|---|---|---|
| room-shell | `assets/room-shell.png` (1200×800) | (0,0) | `assets/v9/room-base.png`에서 **ai_desk_1만** 마스크 제거·카펫 복원 (변경 11,491px, ROI 밖 0px) |
| chair-back / chair-seat | `assets/desk-std-ai/chair-back.png` · `chair-seat.png` (84×115 @2x) | x734 y296 w42 h57.6 | ChatGPT 생성 chair-std를 등받이/좌판 분할 |
| desk | `assets/desk-std-ai/desk-std-ai.png` (186×148 @2x) | x691.5 y305 w93 h74.1 | ChatGPT 생성 `desk-std-ai` 정규화 |
| keyboard | `assets/desk-std-ai/keyboard-std.png` (68×36 @2x) | **x726 y321 w38 h20** | 키캡 quad T(733.3,321) R(763.4,330.4) B(756.7,340.4) L(726,329.3) |
| monitor | `assets/desk-std-ai/monitor-std.png` (62×65 @2x) | x703 y300 w31 h32.7 | ChatGPT 생성 `monitor-std` 정규화 |
| actor-body | `assets/pickle/sit_body.png` (256×256, 1프레임) | scale 0.39, anchor [128,235], contact (758.77,332.21) → drawRect (708.85,240.56) | 머리·몸통·어깨, **책상 뒷모서리 실루엣 위쪽만** |
| actor-arms | `assets/pickle/sit_arms.png` (1024×256, 4프레임, **8fps**) | 동일 좌표계 | **상판 위로 뻗은 앞팔·앞발만**, 4프레임(motion baked), 상판 quad 안으로 클립됨 |

접촉점: `seatContact (758.77, 332.21)` · `keyboardMount (745.0, 331.0)` · `leftHandTarget (732.9, 326.9)` · `rightHandTarget (757.1, 333.5)` · `monitorMount (718.5, 316.4)`
책상 상판(2:1 디메트릭) 코너: L(693,319) T(718,304) R(784,337) B(759,352)

## 3. 생성·정규화 경위

- ChatGPT 스레드 "에셋 제작 규격 합의" (`https://chatgpt.com/c/6b268ce9-af98-83ec-9d01-0c2586ec3f95`) — 2026-12-21
  - 표준 AI 책상 세트 4종(desk·chair·monitor·keyboard) 생성: 1254×1254 RGBA 투명 PNG → 알파 bbox 크롭 → 프리멀티플라이드 LANCZOS로 logical px(+2× 판) 정규화
  - (v1/v2) 피클 착석 마스터 시안 1장 + 독립 SIT(허리 위) 4프레임 시트(2172×724, 3:1) 생성 → v3에서 아래 새 원화로 교체
- **2026-12-21 v3 (`work/v90/proto91/v3/make_pickle_sit_v3.py`)**
  - 입력: `work/v90/proto91/v3/raw/upper_only.png` (독립 착석 상체 원화, 1254×1254 RGBA). 참고 `master_with_desk.png`
  - 알파 정리(최대 연결 실루엣만, 잔여 알파 제거) → bbox 크롭 → **머리 폭 155 sprite px** 기준 스케일(0.223) → 256 셀 (48,18) 배치 → `sit_master_reference.png`
  - `sit_body`: 책상 상판 실루엣 상단(`desk-std-ai.png` alpha 실측)과 뒤 모서리선 중 아래쪽에서 자름(그 아래 alpha 0)
  - `sit_arms`: 좌/우 팔 폴리곤 마스크(소매+앞발, 사원증·배·몸통 제외) → 뒤 모서리선 고정·가중 변위 4프레임 → `topSurfaceQuad` 안으로 클립(0.75px 페더)
  - 검수 데이터 `sit_pose.json` (프레임별 앞발 중심·bbox·상승량)
  - 이전 스크립트(v1/v2): `work/v90/proto91/make_pickle_sit.py`, `make_pickle_sit_v2.py`

## 4. 로컬·라이브 검증 요약

- 로컬: `downloads/v91-proto-v3-2026-12-21/local-v3-verify.json` · `local-v3-pixelcheck.json` — 콘솔·페이지·요청 오류 0 (`qa/proto-v3-verify-local.json` · `qa/proto-v3-pixelcheck-local.json`)
- 라이브: `https://yoonzzi-hi.github.io/my-ai-office/proto-v91/` — 배포 커밋 `608f90d`, `layout.json` version `v9.1-proto-p1-fix3 (2026-12-21)`, `live-v3-verify.json`·`live-v3-pixelcheck.json` 콘솔·페이지·요청 오류 0, 로컬과 동일 픽셀 결과 (`qa/proto-v3-verify-live.json` · `qa/proto-v3-pixelcheck-live.json`)
- 운영 v9.0: `https://yoonzzi-hi.github.io/my-ai-office/` — `sw.js` BUILD `ecf97bc899` 그대로 (v9.0 앱/자산 무변경)
- 이전(v2) 검증: `qa/proto-v2-verify-local.json` · `qa/proto-v2-verify-live.json` (배포 커밋 `d20ecb6`·`2a21b3e`)

### 2026-12-21 v3 실측

- 콘솔 오류 0 · 페이지 오류 0 · 요청 실패 0 · HTTP 4xx/5xx 0
- drawRect(body)=drawRect(arms)=(708.85, 240.56, 99.84, 99.84) — 차이 0
- 앞발 중심(화면 logical px) 4프레임: L (732.9, 326.9→323.9→321.9→324.9) · R (757.1, 328.7→331.5→333.5→330.5)
  - 상승량 L [0, 3.01, 5.00, 1.98] · R [4.82, 2.00, 0, 3.02] (목표 5, 허용 4~6 ✓) · 좌우 2프레임 위상차 ✓
- **책상 앞판/다리/옆면 침범: 0px (4프레임 모두)** · 앞판 초록 픽셀 0 · 허용 영역(상판 ∪ 뒤 모서리 위) 밖 변경 픽셀 0
- `sit_arms` 상판 quad 밖 픽셀 0 (4프레임) · `sit_body` 뒤 모서리선 아래 잔여 0 (0.25px 안티앨리어스 띠만)
- 키보드 가시(팔·그림자 커버 제외): F0 64.3% · F1 65.0% · F2 67.4% · F3 64.8% (v2 평균 35% → 40% 기준 통과)
- 운영 v9.0 파일 변경 0건 (`git diff --stat 2a21b3e..HEAD -- . ':!proto-v91' ':!docs'`)

## 5. 알려진 한계

- 새 원화는 몸통이 책상 뒤에 있고 양팔이 앞으로 뻗은 자세이지만, **2:1 디메트릭 정면**이라 손이 키보드보다 약간 크게 보이고 왼발(화면 왼쪽 앞발)이 모니터 오른쪽 아래 모서리에 일부 가립니다(모니터는 `actor-arms` 위 레이어).
- 몸통 하단을 책상 뒷모서리에서 자르므로 사원증 아랫부분이 책상에 가립니다(가슴·어깨·사원증 상단은 보임).
- 피클 몸통이 의자(폭 42)보다 커서 의자 등받이는 거의 가려집니다(표준 세트 무변경 유지).
- 4프레임은 정지 원화 1장에서 팔만 변형한 것이므로 손가락 단위 움직임은 없습니다(손바닥·앞팔 단위 5px 교대 상승).
- 이 시제품은 `ai_desk_1` 한 자리만 교체한 정적 프리뷰입니다. 나머지 7석·걷기/일어서기·깊이 DAG 연동은 Phase 2 이후 작업입니다.

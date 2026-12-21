# MY AI OFFICE v9.1 시제품 — proto-v91 (Phase 1)

제3안(표준 규격 하이브리드) **Phase 1 시제품**: 표준 AI 책상 1세트 + 피클 착석.
운영 중인 v9.0 본앱(`/index.html`, `sw.js`, `assets/v9/*`, `data/v9/*`)은 **한 파일도 변경하지 않았습니다.**
이 폴더는 GitHub Pages의 별도 경로 `https://yoonzzi-hi.github.io/my-ai-office/proto-v91/` 로만 열립니다.

## 2026-12-21 수정 — "피클-책상 합체" & "타이핑 모션 안 보임" (3사 최종 취합안 반영)

사용자 실기기 피드백: *"피클 몸과 손이 책상과 겹쳐져있고 … 이 상태로는 피클과 책상이 합체한거고 타이핑치는 모션이라고는 생각하기가 어렵네"*
클로드·제미나이·지피티 3사 검수 → 지피티 최종 취합안(2026-12-21)을 `proto-v91/`에만 반영했습니다. (신규 이미지 생성 없이 기존 2172×724 4프레임 시트 재가공)

- **좌표**: `actor.anchor [128,220] → [128,235]` (상체 +5.85px 상향, `drawRect` y 252.50 → 246.65), `seatContact (752,338.3)` 유지, `scale 0.39` 유지, 책상·의자·모니터 무변경.
- **키보드**: 34×18 @(730,325.7) → **38×20 @(726,321)** (중심 745,331). 키캡 실측 quad: T(733.3,321) R(763.4,330.4) B(756.7,340.4) L(726,329.3).
- **에셋**(`assets/pickle/`):
  - `sit_body.png` 256×256 1프레임 — F0 마스터 고정 상체(머리·몸통·사원증·어깨). 움직이는 팔 영역은 주변 몸통색으로 채움(기존 BFS 거친 패치 제거).
  - `sit_arms.png` 1024×256 4프레임 — 어깨 고정·팔꿈치/손끝 변형(**motion baked**), 1px 페더 마스크. 손바닥 중심 목표 L(735,328.5) R(760,333.0) — 키보드 2:1 사선에 맞춘 실측값.
  - `sit_full_reference.png` 1024×256 — 원본 4프레임 보존본(검수 전용).
  - `sit_pose.json` — 어깨·손바닥 중심·접촉점·프레임 데이터.
- **타이핑 모션(화면 logical px, −Y=위)**: F0 L 0(눌림)/R −5, F1 L −3/R −2, F2 L −5/R 0(눌림), F3 L −2/R −3 · **8fps(125ms)** · 누른 손만 손끝 scaleY 0.96 · 몸통 bob·머리 끄덕임·키 하이라이트 없음.
- **렌더러**(`index.html`): 런타임 클립(하드/소프트) 전부 제거. 렌더 순서
  `room-shell → chair-back → chair-seat → actor-body → desk → desk-contact-AO → keyboard → hand-contact-shadow → actor-arms → monitor`
  - `desk-contact-AO`: 상판 뒤 모서리와 몸통이 겹치는 구간(x 722~782)에 폭 1.5px·알파 0.12·블러 0.8px, 상판 내부로 클립.
  - `hand-contact-shadow`: 6×2.5px · `#594321` · 눌린 손 0.20 / 들어 올린 손 0.08(보간) · 블러 0.6px · 키보드 상면 내부로 클립.
  - `pointInDeskTop()`은 접촉점 검증용으로만 유지(팔 절단에 사용하지 않음).

수정 전/후 비교·검증 캡처: `downloads/v91-proto-fix-2026-12-21/` (`local-v2-*`, `compare-before-after-4x-f*.png`).

## 1. 화면에서 볼 수 있는 것

- `전체 화면` — 1200×800 방 전체(새 책상 1세트가 피클 자리에만 적용)
- `피클 책상 2× / 3×` — 피클 책상 클로즈업
- `손·키보드 4×` — 양손·키보드 클로즈업
- `F0~F3` / `▶ 재생` — `sit_arms` 4프레임(**8fps**) 수동·자동 재생
- `접촉점·바운드 표시` — seatContact / keyboardMount / handL·handR / 레이어 박스
- `피클 표시` 해제 — 표준 책상 1세트(의자·책상·키보드·모니터)만 보기

## 2. 에셋과 좌표 (`layout.json`)

| 레이어 | 파일 | 월드 표시(logical px) | 비고 |
|---|---|---|---|
| room-shell | `assets/room-shell.png` (1200×800) | (0,0) | `assets/v9/room-base.png`에서 **ai_desk_1만** 마스크 제거·카펫 복원 (변경 11,491px, ROI 밖 0px) |
| chair-back / chair-seat | `assets/desk-std-ai/chair-back.png` · `chair-seat.png` (84×115 @2x) | x734 y296 w42 h57.6 | ChatGPT 생성 chair-std를 등받이/좌판 분할 |
| desk | `assets/desk-std-ai/desk-std-ai.png` (186×148 @2x) | x691.5 y305 w93 h74.1 | ChatGPT 생성 `desk-std-ai` 정규화 |
| keyboard | `assets/desk-std-ai/keyboard-std.png` (68×36 @2x) | **x726 y321 w38 h20** | 키캡 quad T(733.3,321) R(763.4,330.4) B(756.7,340.4) L(726,329.3) |
| monitor | `assets/desk-std-ai/monitor-std.png` (62×65 @2x) | x703 y300 w31 h32.7 | ChatGPT 생성 `monitor-std` 정규화 |
| actor-body | `assets/pickle/sit_body.png` (256×256, 1프레임) | scale 0.39, anchor [128,235], contact (752,338.3) | 고정 상체(허리 위, 팔 제외·몸통색 채움) |
| actor-arms | `assets/pickle/sit_arms.png` (1024×256, 4프레임, **8fps**) | 동일 좌표계 | 연속 팔 4프레임(motion baked), **클립 없음** |

접촉점: `seatContact (752.0, 338.3)` · `keyboardMount (745.0, 331.0)` · `leftHandTarget (735.0, 328.5)` · `rightHandTarget (760.0, 333.0)` · `monitorMount (718.5, 316.4)`
책상 상판(2:1 디메트릭) 코너: L(693,319) T(718,304) R(784,337) B(759,352)

## 3. 생성·정규화 경위

- ChatGPT 스레드 "에셋 제작 규격 합의" (`https://chatgpt.com/c/6b268ce9-af98-83ec-9d01-0c2586ec3f95`) — 2026-12-21
  - 표준 AI 책상 세트 4종(desk·chair·monitor·keyboard) 생성: 1254×1254 RGBA 투명 PNG → 알파 bbox 크롭 → 프리멀티플라이드 LANCZOS로 logical px(+2× 판) 정규화
  - 피클 착석 마스터 시안 1장 + 독립 SIT(허리 위) 4프레임 시트(2172×724, 3:1) 생성
- 4프레임 시트 후처리(2026-12-21 1차): ChatGPT 알파 잔여(alpha≤25) 제거 → 프레임별 bbox 정렬 → 셀 256×256(머리 폭 155px) 배치
- 2026-12-21 수정(v2): `work/v90/proto91/make_pickle_sit_v2.py`
  - F0 마스터를 기준 원화로 고정 → 좌/우 팔 마스크(어깨~앞발 연속, 사원증·얼굴 제외) → 어깨(y≤172) 고정·팔꿈치/손끝 변위(가중 smoothstep)로 4프레임 생성(원본 고해상도에서 변형 후 256셀 축소) → 1px 페더
  - `sit_body`: 팔 영역을 주변 몸통색 확산 채움(어두운 테두리 제외)
  - 수정 전 스크립트: `work/v90/proto91/make_pickle_sit.py`(타원 2개 마스크·BFS 채움), `normalize_gen.py`, `make_room_shell.py`

## 4. 로컬·라이브 검증 요약 (`qa/proto-verify-local.json` · `qa/proto-verify-live.json`)

- 라이브: `https://yoonzzi-hi.github.io/my-ai-office/proto-v91/` — 2026-12-21 수정 배포 커밋 `d20ecb6`(+ qa), `layout.json` version `v9.1-proto-p1-fix (2026-12-21)`, `live-v2-verify.json` 콘솔·페이지·요청 오류 0
- 운영 v9.0: `https://yoonzzi-hi.github.io/my-ai-office/` — `sw.js` BUILD `ecf97bc899` 그대로 (v9.0 앱/자산 무변경)
- 수정 전 라이브 기록: 배포 커밋 `2ed4bde` (`qa/proto-verify-live.json`)

### 2026-12-21 수정 후 실측 (v2)

- 콘솔 오류 0 · 페이지 오류 0 · 요청 실패 0 · HTTP 4xx/5xx 0
- drawRect(body)=drawRect(arms)=(702.08, 246.65, 99.84, 99.84) — 차이 0
- 앞발 중심 4프레임 실측(화면 logical px): L (734.5, 328.3→323.8→326.5) · R (760.0, 327.3→331.6→328.9); 프레임 상승량 L 최대 4.5px · R 최대 4.3px (목표 5, 허용 4~6)
- 누름 교대: F0 왼손 눌림 / F2 오른손 눌림 (2프레임 위상차)
- 키보드 가시(손·모니터 제외): F0 29.6% · F1 36.0% · F2 41.4% · F3 32.9% — 지피티 합격 기준 40%에는 미달(4프레임 평균 35%)
- 허리 절단면·하체 노출: 데스크 뒤 모서리선이 상체 하단(y=233 sprite) 위를 지나 노출 0px (anchor 235 안전 여유 3.45px logical, 최대 안전 anchor 243)
- 운영 v9.0 파일 변경 0건 (`git diff --stat e12d86e..HEAD -- . ':!proto-v91' ':!docs'`)

## 5. 알려진 한계

- ChatGPT 마스터의 팔은 "팔을 앞으로 뻗은" 자세가 아니라 몸 옆의 둥근 소매+앞발 덩어리입니다. 이번 라운드는 이 마스터를 재가공(어깨 고정·손끝 변형)해 원호형 타이핑 모션을 입혔고, 오른팔은 키보드 사선에 맞게 아래로 ~6px 늘려 배치했습니다. 정면 실루엣은 여전히 "앞발 두 개"에 가깝습니다(지피티도 "팔의 원본 자세가 몸 옆에 붙어 있어 앞으로 뻗는 자세를 만들기 어려우면 새 원화 생성" 조건을 명시).
- 키보드 가시 면적이 지피티 기준 40%에 못 미칩니다(평균 35%). 앞발 지름(~13.6 logical px)이 키보드 단면 높이(~11.5 logical px)보다 커서 키보드를 키워도 비율이 개선되지 않았습니다.
- 피클 몸통이 의자(폭 42)보다 커서 의자 등받이는 여전히 거의 가려집니다(지피티 최종안대로 의자 이동·확대는 1차 제외).
- 이 시제품은 `ai_desk_1` 한 자리만 교체한 정적 프리뷰입니다. 나머지 7석·걷기/일어서기·깊이 DAG 연동은 Phase 2 이후 작업입니다.

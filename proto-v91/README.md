# MY AI OFFICE v9.1 시제품 — proto-v91 (Phase 1)

제3안(표준 규격 하이브리드) **Phase 1 시제품**: 표준 AI 책상 1세트 + 피클 착석.
운영 중인 v9.0 본앱(`/index.html`, `sw.js`, `assets/v9/*`, `data/v9/*`)은 **한 파일도 변경하지 않았습니다.**
이 폴더는 GitHub Pages의 별도 경로 `https://yoonzzi-hi.github.io/my-ai-office/proto-v91/` 로만 열립니다.

## 1. 화면에서 볼 수 있는 것

- `전체 화면` — 1200×800 방 전체(새 책상 1세트가 피클 자리에만 적용)
- `피클 책상 2× / 3×` — 피클 책상 클로즈업
- `손·키보드 4×` — 양손·키보드 클로즈업
- `F0~F3` / `▶ 재생` — `sit_arms` 4프레임(5fps) 수동·자동 재생
- `접촉점·바운드 표시` — seatContact / keyboardMount / handL·handR / 레이어 박스
- `피클 표시` 해제 — 표준 책상 1세트(의자·책상·키보드·모니터)만 보기

합성 순서(뒤 → 앞):
`room-shell → chair-back → chair-seat → actor-body → desk → keyboard → actor-arms → monitor`

- `actor-body`(허리 위 1프레임)는 책상 뒤에 그려져 하단이 책상 상판에 가려집니다.
- `actor-arms`(타이핑 4프레임)는 책상 상판 폴리곤(`desk.topSurfaceQuad`) **안으로 클립**되어
  desk·keyboard 위에 놓입니다. (팔이 책상 앞면·바깥으로 나오지 않음)

## 2. 에셋과 좌표 (`layout.json`)

| 레이어 | 파일 | 월드 표시(logical px) | 비고 |
|---|---|---|---|
| room-shell | `assets/room-shell.png` (1200×800) | (0,0) | `assets/v9/room-base.png`에서 **ai_desk_1만** 마스크 제거·카펫 복원 (변경 11,491px, ROI 밖 0px) |
| chair-back / chair-seat | `assets/desk-std-ai/chair-back.png` · `chair-seat.png` (84×115 @2x) | x734 y296 w42 h57.6 | ChatGPT 생성 chair-std를 등받이/좌판 분할 |
| desk | `assets/desk-std-ai/desk-std-ai.png` (186×148 @2x) | x691.5 y305 w93 h74.1 | ChatGPT 생성 `desk-std-ai` 정규화 |
| keyboard | `assets/desk-std-ai/keyboard-std.png` (68×36 @2x) | x730 y325.7 w34 h18 | ChatGPT 생성 `keyboard-std` 정규화 |
| monitor | `assets/desk-std-ai/monitor-std.png` (62×65 @2x) | x703 y300 w31 h32.7 | ChatGPT 생성 `monitor-std` 정규화 |
| actor-body | `assets/pickle/sit_body.png` (256×256, 1프레임) | scale 0.39, anchor [128,220], contact (752,338.3) | 허리 위 상체(하체·발 없음) |
| actor-arms | `assets/pickle/sit_arms.png` (1024×256, 4프레임, 5fps) | 동일 좌표계 | 양손·소매 4프레임 타이핑, 상판 폴리곤 클립 |

접촉점: `seatContact (752.0, 338.3)` · `keyboardMount (747.0, 333.5)` · `leftHandTarget (733.5, 334.1)` · `rightHandTarget (760.3, 334.7)` · `monitorMount (718.5, 316.4)`
책상 상판(2:1 디메트릭) 코너: L(693,319) T(718,304) R(784,337) B(759,352)

## 3. 생성·정규화 경위

- ChatGPT 스레드 "에셋 제작 규격 합의" (`https://chatgpt.com/c/6b268ce9-af98-83ec-9d01-0c2586ec3f95`) — 2026-12-21
  - 표준 AI 책상 세트 4종(desk·chair·monitor·keyboard) 생성: 1254×1254 RGBA 투명 PNG → 알파 bbox 크롭 → 프리멀티플라이드 LANCZOS로 logical px(+2× 판) 정규화
  - 피클 착석 마스터 시안 1장 + 독립 SIT(허리 위) 4프레임 시트(2172×724, 3:1) 생성
- 4프레임 시트 후처리: ChatGPT 알파 잔여(alpha≤25) 제거 → 프레임별 bbox 정렬 → 셀 256×256(머리 폭 155px, idle 158px과 동일 실루엣 폭) 배치 →
  - `sit_body.png`: 1프레임 본체, 양팔 영역 제거 후 주변 색으로 메움
  - `sit_arms.png`: 손이 움직이는 4개 블롭을 감싸는 **둥근 타원 2개** 마스크로 소매+앞발만 분리(4프레임)
- 정규화 스크립트: `work/v90/proto91/make_room_shell.py`, `normalize_gen.py`, `make_pickle_sit.py`, 검증·캡처 `run_proto_shots.py`

## 4. 로컬·라이브 검증 요약 (`qa/proto-verify-local.json` · `qa/proto-verify-live.json`)

- 라이브: `https://yoonzzi-hi.github.io/my-ai-office/proto-v91/` — 배포 커밋 `2ed4bde`, 로컬과 동일 수치(콘솔·페이지·요청 오류 0)
- 운영 v9.0: `https://yoonzzi-hi.github.io/my-ai-office/` — `sw.js` BUILD `ecf97bc899` 그대로 (v9.0 앱/자산 무변경)

- 4프레임 사이 **arms 레이어 박스 밖 변경 픽셀 0px** (가구·모니터·본체 고정)
- 좌석 접촉선 아래 **배우(body) 노출 픽셀 0px** (책상·키보드·모니터 가림 후) — 하체·발 없음
- 양손(앞발) 중심 4프레임 전부 **키보드 사각형 내부** · 키보드 불투명 픽셀 위 위치 8/8
- 앞발 중심 이동 범위: L (0.78, 2.95)px · R (0.52, 4.12)px (logical screen px)
- `seatContact`가 의자 알파 내부 · 몸통 하단 중심 (751.5, 344.0)과 5.7px 이내
- 콘솔 오류 0 · 페이지 오류 0 · 요청 실패 0 · HTTP 4xx/5xx 0
- 앞발 면적 중 키보드 불투명 픽셀 위 비율: L 40.7~53.9% · R 54.3~78.7% (4프레임), 뒤에 모니터가 가린 앞발 비율 L 최대 16.2%(F1·F3) · R 0%
- 캡처: `downloads/v91-proto-2026-12-21/` (`local-*` 로컬, `live-*` GitHub Pages)

## 5. 알려진 한계

- ChatGPT 생성 마스터는 픽셀 단위 2:1 투시가 완전히 일치하지 않아 정규화·수동 배치로 보정했습니다.
- 피클 본체가 의자보다 넓어 착석 상태에서는 의자 등받이가 거의 가려집니다(`피클 표시` 해제 시 확인 가능).
- 이 시제품은 `ai_desk_1` 한 자리만 교체한 정적 프리뷰입니다. 나머지 7석·걷기/일어서기·깊이 DAG 연동은 Phase 2 이후 작업입니다.

# MY AI OFFICE v9.0 — 밤 창유리 마스크 재구축 + 전체 캐릭터 착석 7.02px 하향 (2026-12-20)

사용자가 실기기 밤 화면 캡처(`attachments/2026-12-20/59791-75a9eeeb6c564a129729e23af5dd4160.jpg`)와 함께 요청:

> "전체 케릭터 좌표 10정도만 아래로 이동시켜줘"
> "그리고 밤 표현된 창문이 그래픽이 깨지는 것 처럼 이상해 수정해줘"

`archive/v8.4`, `archive/v9.1` 무변경 · `rebuild/v9.0`·`main` 만 갱신 · 캐시 빌드 **`b64c28bc1a`** · 106 files
(`actorsVersion v9-actors-011` · `catalogVersion v9-catalog-008`).

---

## 1. 밤 창문 마스크 — 아치 창유리 "판" 기하로 재구축 (`assets/v9/window-glass-mask.png`)

### 원인
`tools/make_room_v92.py` 의 옛 `build_window_mask()` 는 창 영역 안에서 **색 임계값(잎·하늘) + 세로 닫기(9×45) + 대충 그린 3개 폴리곤 침식**으로 마스크를 만들었다.
- 잎/하늘 색 검출이 창틀·아치 위 **베이지 벽면**과 창틀 안쪽까지 번지고, 9×45 닫기가 창틀 위로 세로로 삐져나와,
- 밤 틴트(`drawGlassTint`, 알파 0.74)가 창틀 위 벽면에 각진 검은 조각으로 튀어나왔다(사용자 캡처의 "깨진 것처럼" 보인 부분).
- 옛 마스크 픽셀 10,401px 중 상당수는 창틀·벽면이었다.

### 수정
`build_window_mask()` 를 **최종 캔버스(1200×800) 실측 유리판 기하**로 교체 (`WINDOW_PANES`, `build_window_mask()` → `write_window_mask_assets()`).

- 창 3개(대표실 `ceo`, AI 사무실 `ai1`·`ai2`) × 유리판 4개(2열 × 2행) = **12판** 만 채운다.
- 벽면 가로줄 좌표 `v = y − s·x` (창별 실측 기울기 s: ceo −0.465, ai1 +0.500, ai2 +0.500)로 판 범위 실측:
  | 창 | 열 x 범위(좌 / 우) | 위칸 v | 아래칸 v | 아치 라운딩 rx×rv |
  |---|---|---|---|---|
  | ceo | 352.0–390.0 / 396.3–432.0 | 398.3 – 415.9 | 418.3 – 435.8 | 8 × 9 |
  | ai1 | 832.0–864.0 / 870.4–902.0 | −176.25 – −160.25 | −154.25 – −134.25 | 9 × 10 |
  | ai2 | 981.0–1015.2 / 1022.2–1056.3 | −176.25 – −160.25 | −154.25 – −135.25 | 9 × 10 |
- 가운데 세로 창살(x 6px)·가로 레일(5px)·창틀·벽면은 마스크에서 제외. 위칸 바깥 위 모서리만 타원 아치 라운딩.
- 픽셀당 **4×4 슈퍼샘플링** 알파 → 1px 이하 소프트 페더. 알파 0 경계가 정확히 창틀 안쪽에서 끝난다.
- 결과: `glassPixels` **10,401 → 7,513** (ceo 2,696 · ai1 2,336 · ai2 2,481), bbox `[352,200]–[1056,392]`.
  `data/v9/map.json` `weatherAreas[0].windows` bbox·glassPixels, `docs/window-mask-measurements.json`(paneGeometry 추가) 동기화.
- 생성: `python3 tools/make_room_v92.py --window-mask-only --update-map` (room-base·가구는 그대로, 마스크·계측·map weatherAreas 만 갱신).
- 밤 틴트·비/눈 파티클이 같은 마스크를 쓰므로 자동 밤 모드(`자동 · 밤`)·수동 밤 모두 동일하게 적용된다.
- 오버레이 정밀 점검: 12판 위에 마스크(빨강)를 겹쳐 6~14배 확대 확인 — 아치 라운딩·창살·창틀 안쪽 정합, 창틀/벽면 침범 0. 밤 시뮬레이션(환경 multiply 0.52 + 틴트 0.74)에서도 창유리만 어두워짐.

## 2. 전체 캐릭터 착석 좌표 하향 — 표준 `sit` 앵커 `[128,190] → [128,172]` (−7.02px)

- `data/v9/actors.json` 8명 전원 `poses.sit.SW.anchor` `[128,190]` → **`[128,172]`**, `actorsVersion v9-actors-010` → **`v9-actors-011`**, `sitAnchorNote` 추가.
- `drawRect.y = seat.contact.y − anchor.y × 0.39` 이므로 anchor.y −18 = 화면 **−7.02px** (아래로).
- **왜 10px(190→164)가 아니라 172인가**: `seatChecks.footExposurePx`(좌석 바닥선 `screenGround.y+1.5` 아래로 드러난 배우 픽셀) 를 0 으로 유지하는 최대 하향값이 172다.
  - 172: 8인 모두 `footExposurePx 0` · `sitSinkPx 30.42`(v93 4명) / `7.02`(구버전 4명) · `chairCoverPx 0` · `floatingPx 0`.
  - 171 이하: v93 피클·클로드(대표실은 제외)의 아치 하단 불투명 픽셀이 책상 아래로 2~3px 드러나 `footExposurePx 5~33` → `seatChecks.pass false`.
  - 164(10.14px): 제미나이 18px·클로드 33px 이 책상 아래로 실제 노출(피클·GPT 는 앞줄 캐릭터에 가려 보이지 않지만 검사에는 잡힘), 회의석도 2~31px.
  - ⇒ 10px 를 강행하면 "책상 아래로 몸통 밑단이 삐져나오는" 상태가 되므로, **깨끗한 최대치 −7.02px** 로 적용. 한 줄(`[128,172]` → `[128,164]`)로 더 내릴 수 있음(트레이드오프 명시).
- **스툴·벤치 보정**: `data/v9/furniture-catalog.json` (`catalogVersion v9-catalog-008`)
  - `pantry-stool-1/2` `seatHeightPx` 23.398829 → **30.418829**, `garden-bench-1/2` 23.832141 → **30.852141** (= +7.02, 앵커 하향분 보상).
  - 스툴·벤치는 v93 sit 하단이 이미 바닥선에 닿아 있어 추가 하향이 불가능하므로, 좌면(contact)을 7.02px 올려 **기존 앉은 자리 그대로** 유지(스툴·벤치에서 `footExposurePx 0`). `tools/make_room_v92.py` 생성식도 `21.6*S+7.02`·`22.0*S+7.02` 로 동기화.
- HUD 하단 이름표는 `seat.screenGround.y` 기준이라 위치 불변, 겹침 0·밖 0·캐릭터 가림 0 (hud_footer 테스트 44/44).
- 2그룹(v93 교체 예정) 기준: `work/v90/actors-v93/normalize_v93.py` 기본 sit anchor 도 `[128,172]` 로 변경(주석 포함), `actors-v93/README.md` 에 스툴 30.42·벤치 30.85 보정 메모.
- 테스트 기대값 정합: `run_hud_footer_test.py`·`run_pickle_sit_stroll_test.py`·`run_pickle_sit_typing_test.py`·`run_v93_group1_test.py`·`run_v93_pickle_test.py`·`run_chair_layer_test.py` — anchor 172 · sitSink 30.42 · actorsVersion 011 · catalogVersion 008.

## 3. 검증 (로컬 · 라이브)

| 스크립트 | 로컬 | 라이브 |
|---|---|---|
| `run_chair_layer_test.py` | **32 / 32** | **32 / 32** |
| `run_v93_group1_test.py` | **29 / 29** | **31 / 31** |
| `run_v93_pickle_test.py` | **30 / 30** | **36 / 36** |
| `run_hud_footer_test.py` | **44 / 44** | **47 / 47** |
| `run_pickle_sit_stroll_test.py` | **37 / 37** | **40 / 40** |
| `run_pickle_sit_typing_test.py` | **30 / 30** | **30 / 30** |

- 18석 전수(데스크 8 · 회의 6 · 스툴 2 · 벤치 2): 전원 `seatChecks.pass` · `chairCoverPx 0` · `footExposurePx 0` · `floatingPx 0` · `orderOK true`.
- 콘솔 0 · 페이지 오류 0 · 요청 실패 0 · HTTP 4xx/5xx 0 (데스크톱 1280×1000 · 모바일 390×844 DPR2).
- 캐시 빌드 `b64c28bc1a` == manifest · 106 files · 라이브 캐시 `my-ai-office-pwa-v9-b64c28bc1a` 생성 확인.

### 밤 창문 라이브 실측 (`qa/evidence/night-window-live-check.json`)

- 라이브 `assets/v9/window-glass-mask.png` HTTP 200 · 8,439 bytes (로컬과 바이트 동일) · `actorsVersion v9-actors-011` · `catalogVersion v9-catalog-008`.
- **틴트 레이어만 분리 측정** (`night` 캔버스 − 같은 밤 프리셋에서 `weatherTint`만 끈 캔버스):
  - 변경 픽셀 **7,803px** (마스크 α≥128 7,313px + 1px 페더) — 창별 ceo 2,735 · ai1 2,456 · ai2 2,612.
  - **마스크 밖 변경 픽셀 0px · 최대 차이 0.0** (창틀·아치·창살·벽면 무변화) — 데스크톱·모바일 동일.
  - 자동 밤 모드(`autoTod=true → autoApply()` → preset `night`) 캔버스가 수동 밤 캔버스와 **픽셀 완전 동일**.
- 라이브 착석 8인: 전원 `anchor [128,172]`(하향 −7.02px) · `pass true` · `footExposurePx 0` · `chairCoverPx 0` · `sitSinkPx 30.42`(v93 4명) / `7.02`(구버전 4명).

### 증거 (`qa/evidence/`)

- `night-window-live-check.json` — 라이브 실측(빌드·자산·착석·틴트 격리·오류).
- `night-window-live-{desktop|mobile}-night-{ceo|ai1|ai2}.png` — 밤 창문 3개 5배 클로즈업(틴트가 유리판 안에만).
- `night-window-live-{desktop|mobile}-night-windows-wide.png` — 밤 창문 3개 한눈 보기(2배).
- `night-window-live-{desktop|mobile}-night-page.png` · `-am-page.png` — 라이브 페이지 전체(밤·오전, 8인 착석).
- `night-window-live-{desktop|mobile}-seated-ai-desks-2x.png` · `-seated-ceo-3x.png` — 8인 착석 하향 후 확대.
- `night-window-live-{desktop|mobile}-{am|night|autonight}-canvas.png` · `-am-{ceo|ai1|ai2}.png` — 캔버스 원본·오전 비교.
- 기존 6종 테스트 결과 JSON·스크린샷은 빌드 `b64c28bc1a` 기준으로 갱신.

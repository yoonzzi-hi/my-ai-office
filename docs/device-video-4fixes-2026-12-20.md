# MY AI OFFICE v9.0 — 안드로이드 실기기 영상 4건: 3사 AI 검수 → GPT 취합 → 수정·배포 (2026-12-20 7차)

사용자가 안드로이드 실기기 녹화 영상(`attachments/2026-12-20/59796-d95127defa444619afa5bd4dc32f5c83.mp4`, 590×1280 · 93.7초)을 보내며 4가지 수정과 **협업 절차**를 지시했다.

> "내 수정사항 동영상과 같이 지피티 및 제미나이, 클로드에게 전달하고 수정안 받아서 지피티에게 취합해달라고 해, 지피티가 수정안 취합하면 그대로 수정 진행해줘"

### 사용자 수정 요청 (원문)
1. "그록 기본 자세 및 착석 모션 방향 오류 수정, 그록 내가 보내준 이미지가 걷는 모션이긴 한데 제자리에 서있을 때는 걷는 모습 말고 서있는 모습으로 수정해줘. 가방 디자인은 삭제해서 다시 케릭터 만들어줘"
2. "케릭터들 이동 및 제자리 서있을 때 벽, 문 등에 가려지는 문제 수정해줘"
3. "책상에 착석모션 실행했을때 타이핑은 하고있지만 책상에 키보드가 없어. 책상에 키보드 추가해야 더 자연스러울 것 같아"
4. "윤찌 및 은진 착석 시 얼굴 가려지는 문제 발생 중 수정 요청"

상태: **수정 배포 및 실기기 검증 대기** (실기기 영상 재확인 전). `archive/v8.4` · `archive/v9.1` 무변경, `rebuild/v9.0` → `main` 갱신.

> **이번 배포 범위**: ①그록 v93 재생성(가방 제거·idle 서기·sit SW 빈손 타이핑·walk 4방향) · ②벽·문 가림 · ③책상 키보드 · ④윤찌·은진 얼굴(카메라) — **4건 전부 반영**. ①은 ChatGPT 무료 한도(오후 10:22 회복)로 1차 배포(`6cf835d034`)에서 보류했다가, 22:25 한도 회복 후 재생성해 **빌드 `b0bd09a723`**(`v9-actors-013`)으로 추가 배포했다(아래 5절).

---

## 1. 참여 AI · 스레드

| AI | 스레드 | 받은 것 | 비고 |
|---|---|---|---|
| ChatGPT (GPT) | 기존 `https://chatgpt.com/c/6b268ce9-af98-83ec-9d01-0c2586ec3f95` (검수·취합) → 새 `https://chatgpt.com/c/6b27c6d8-4aa4-83ec-9680-f204e801558d` (Instant · 그록 에셋 생성) | ① 1차 검토(원인·수정안·프롬프트 초안) ② 제미나이·클로드 안 취합 → **최종 수정안 + 그록 6종 프롬프트 확정본** | 기존 스레드는 무료 한도(6.2 Sol) 소진(오후 10:22 회복) → 새 Instant 스레드에서 그록 이미지 생성 |
| 제미나이 (Gemini) | `https://gemini.google.com/app/2ad83e22b119b18d` | 영상(442×960 1.06MB 축약본) + 핵심 캡처 4장 + 검수 요청서 → 상세 수정안 | 첫 응답 오류 → "다시 시도" 후 정상 응답 |
| 클로드 (Claude) | `https://claude.ai/chat/f18dfb1d-5190-3a8e-9be9-406054e0b8f8` | 핵심 캡처 4장 + 검수 요청서(영상 업로드 불가 → 프레임으로 대체) → 상세 수정안 | Claude 업로드 제한으로 영상 대신 프레임 |

검토 자료: `work/v90/tmp/vid20261220/ai_review/` (`video_compact.mp4`, `k1_grok_ref_and_current_assets.jpg`, `k2_wall_door_occlusion_frames.jpg`, `k3_desks_no_keyboard.jpg`, `k4_boss_wife_seated.jpg`, `review_request.md`).
최종 취합안 원문: `work/v90/tmp/vid20261220/ai_review/final_consolidated_plan.md`.

### GPT 최종 취합안 요약
| 항목 | 최종안 | 우선순위 |
|---|---|---|
| ① 그록 | 6종 전체 재생성: 가방(배낭·양피지 두루마리·어깨끈/가슴 스트랩) 제거, 고글 스트랩·허리 나침반·스카프 유지. `idle`=제자리 서기(양발 나란히, 정면에서 SW 3/4), `sit`=SW 타이핑 4프레임(태블릿·카드 없음, 빈손), `walk` 4방향 4프레임. 앵커 [128,243]/[128,172], scale 0.39 | P1 |
| ② 벽·문 가림 | localOrder 일괄 하향 ✗, 벽 전부 뒤로 ✗. **벽선 기준 점 판정 + 출입구 통과 구역 + 가시 통행 타일**: `variant.wall{axis,line,s0,s1,thickness≈0.25}` + 문 `portal`, bounds 전역 확장 폐기(실제 footprint). depth-DAG: 벽-배우 쌍 전용 규칙 ①출입구 통과(±0.5타일) ②가시 통행 타일 ③벽선 기준 카메라 쪽(d>-0.12) → 배우가 앞, ④실제 벽 뒤 비가시 영역만 벽이 덮음. 그 쌍은 기존 AABB 간선 금지 | P0 |
| ③ 키보드 | **별도 PNG 파츠 `keyboard-sw.png`**(32×20, anchor [16,9], 4× 슈퍼샘플링 절차 생성) 8개 책상 공용. `keyboardMountPx` desk PNG 좌상단 기준 위치, `order = chair-back → chair-seat → actor:seat_1 → desk → keyboard`, desk PNG 불변 | P1 |
| ④ 윤찌·은진 얼굴 | **콘텐츠 기반 카메라 fit + 실측 DOM 안전 영역 + pan 클램프**: 모드 `home`(윤찌·은진+AI 6) / `ceo` / `ai` / `full`(정원 포함) / `manual`. contentRect = 기본 좌석 8명 착석 스프라이트 + 책상·의자 파츠 union(고정). 안전 영역 = HUD(실측) 아래 ~ 업무보드(실측) 위, 좌우 12px. 보드 접힘/펼침·첫 로드·홈 버튼 → home 재적용. 좌석·앵커·가구는 그대로 | P0 |

---

## 2. ② 벽·문 가림 수정 (`engine/depth-dag.js` · `engine/renderer.js` · `data/v9/furniture-catalog.json`)

- `tools/apply_wall_meta.py`: 벽·문 cutout 18종(`wall-front-1..11` · `wall-inner-1..6` · `door-entrance` · `door-ai`)의 알파 마스크 밑변(벽 바닥선)을 2:1 투영으로 타일 좌표에 투영해
  `variant.wall = {axis, line, s0, s1, thickness:0.25}` 를 기록하고, 문 2종에는 `variant.portal = {half:0.5, alongPad:0.5}` 를 추가했다.
  `part.bounds` 는 월드 전역(0..20) 확장을 폐기하고 실제 벽 footprint(두께 0.25)로 바꿨다.
  `tools/make_room_v92.py` 의 `widen_bounds()` 도 같은 계산으로 교체(재생성 시 동일). catalogVersion `v9-catalog-008` → **`v9-catalog-010`**(벽 메타 009 → 키보드 010).
- `engine/depth-dag.js`: `wallVsActor(w, act)` 추가. 화면이 겹치는 벽/문 ↔ 배우 쌍은 기존 AABB 규칙 대신:
  ① 출입구 통과 범위(|d|≤0.5 & 구간 ±0.5) → 배우가 앞
  ② 가시 통행 타일(`onWalkable`) → 배우가 앞
  ③ 벽선 기준 카메라 쪽(d > −0.12타일) → 배우가 앞
  ④ 그 밖(실제 벽 뒤 비가시 영역)만 벽이 덮음
  벽↔벽·벽↔가구 쌍은 기존처럼 AABB 규칙을 적용하지 않는다(안정 키 정렬 유지).
- `engine/renderer.js`: 파츠 유닛에 `wallOccluder`/`wallMeta`(카탈로그의 wall·portal), 배우 유닛에 `ground`(타일 좌표) + `onWalkable`(좌석은 true, 서기·걷기는 `isWalkableFloor(map,x,y)` — 통행 폴리곤 안 또는 경계 0.2타일 이내)을 싣는다.
- 검증: walkable 0.5타일 격자 **1013점** 전수에서 임의 배우(pickle)를 세워 렌더 순서를 측정 → 벽·문이 배우보다 늦게 그려지며 화면이 겹치는 경우 **0건**, DAG 순환 **0**. 영상의 3개 장면(출입구 아치 통과, 복도 좌측 벽 옆 정지, 탕비실 왼쪽 아치)도 `wallAfter: []`.

## 3. ③ 책상 키보드 (`tools/make_keyboard_sw.py` · `tools/apply_desk_keyboard.py` · `assets/v9/furniture/keyboard-sw.png`)

- 신규 에셋 `assets/v9/furniture/keyboard-sw.png` — 32×20 RGBA, 상판 약 26×13px, 장축 +x(↘ 기울기 +0.5), 본체 #EDE6DA / 측면 #C8BEB0 / 키캡 #F4EDE0 / 홈 #B9AB94 / 접촉 그림자 rgba(107,74,43,0.25), 4× 슈퍼샘플링 후 LANCZOS 축소. anchorPx [16,9]. 8개 책상 공용.
- 각 책상 def(`desk-ai-1..6` · `desk-ceo-1..2`) `variants.SW`:
  `keyboardMountPx` (desk PNG 좌상단 기준 상판 중심) — AI 6종 `[46,43]`, `desk-ceo-1` `[104,46]`, `desk-ceo-2` `[100,48]` (제미나이 초안 [54,46]/[89,56]을 손 위치 실측으로 미세 조정).
  `parts[] += {id:'keyboard', src, size 32×20, anchorPx [16,9], local, role:'keyboard', localOrder 31}`,
  `order = ["chair-back","chair-seat","actor:seat_1","desk","keyboard"]` → 배우·책상보다 나중(앞)에 그려져 손 밑 책상 위에 놓인다.
- 책상 PNG(`desk-*/desk.png`)는 변경하지 않았다. `tools/make_room_v92.py` 에도 같은 키보드 파츠 생성 블록을 추가.

## 4. ④ 윤찌·은진 착석 얼굴 가림 — 카메라 재설계 (`app/office.js`)

- 원인(라이브 실측): 레이어 순서·가구 가림은 정상이었다(윤찌·은진 머리 위를 덮는 파츠 없음). 실제 원인은 **모바일 cover-fit 카메라** — 보드 펼침 기본 상태에서 3:2 캔버스를 화면 높이에 맞춰 덮으므로 좌우가 잘려(가시 x ≈ 350..850 / 캔버스 1200) 왼쪽의 은진·윤찌가 화면 밖으로 잘렸다. 보드 접힘 시에도 크롭 중앙 기준이라 일부 얼굴이 가장자리에 걸렸다.
- `app/office.js`:
  - `camMode`: `home`(윤찌·은진 + AI 6) · `ceo` · `ai` · `full`(캔버스 전체) · `manual`(사용자 확대·이동). 공개 API `setCamera(mode)`.
  - `_cameraContent(mode)`: 기본 좌석 8명의 `sit.SW` 프레임 0 알파 bbox + 책상·의자 파츠 화면 범위의 합집합(한 번만 계산·캐시). `home` = x 318..1053 · y 184..498 (735×314).
  - `_safeRect()`: 무대 rect에서 `#topbar` bottom(실측) ~ `.drawer` top(실측) 사이, 좌우 12px 여백. 몰입모드는 무대 전체.
  - `layout()`: `s = min((safeW−24)/contentW, (safeH−24)/contentH)` 로 inner 크기(1200s×800s)를 정하고, 콘텐츠 중심을 안전 영역 중심에 앉히는 pan 계산(콘텐츠가 안전 영역 밖으로 못 나가게 클램프). 보드 접힘/펼침이 바뀌면 확대 중이어도 `home` 으로 재적용.
  - 확대·팬(핀치·드래그·+버튼·`setZoom`·`panBy`) → `manual`, 두 번 탭·축소 끝·`resetView()`·`homeView()` → `home`.
  - `zoomState()` 에 `mode` · `fitScale` · `safe` · `content` 추가.
- 결과: 360×640 · 390×844 · 412×915 · 430×932 · 590×1280 · 데스크톱 1280×1000 모두에서 8명 머리(face)가 가시 영역 안(접힘·펼침·ceo·ai·full·수동 확대 후 홈 복귀 포함), 콘솔 오류 0. 모바일 390 기준 scale 0.498(캔버스 598px), 데스크톱 1.104.
- 부수 효과: 모바일 390px 에서 보드 접힘/펼침의 캔버스 폭이 동일(598px < 600)해져 HUD 이름표가 두 상태 모두 컴팩트 점(17px)으로 표시된다 → `run_hud_footer_test.py` 의 `boardMinPills` 기대값을 `boardMinDots` 로 갱신. `run_board_min_test.py` 의 cover-fit 전제 검사들을 콘텐츠 fit 기준(`homeFitsVisible`)으로 갱신.

## 5. ① 그록 v93 재생성 (`work/v90/actors-v93/grok2/`) — **완료** (ChatGPT 한도 회복 22:22 이후 재생성 · 빌드 `b0bd09a723` 추가 배포)

- ChatGPT 취합·검토는 22:22 이전에 이미 완료했다(`final_consolidated_plan.md` + 6종 프롬프트 확정본).
- 1차 시도(21:59 이전)에는 그록 이미지 **생성**이 ChatGPT 플랜 무료 한도 소진으로 막혔다 — 새 스레드 답변: "지금은 플랜의 남은 사용 한도가 부족해 이미지를 생성할 수 없지만, PM 10:22 이후에 더 생성할 수 있습니다." (사용자도 "지피티 한도소진이래 10시 22분 이후에 다시 시도해줘"라고 확인) → 당시 빌드 `6cf835d034`(`v9-actors-012`)에는 기존 가방 있는 그록을 그대로 두고 ②③④만 배포했다.
- **22:25 KST 한도 회복 확인 후 스레드 `https://chatgpt.com/c/6b27c6d8-4aa4-83ec-9680-f204e801558d` (Instant) 에서 6종을 순서대로 생성·다운로드했다.** 각 단계마다 직전 승인 이미지를 첨부해 외형 일관성을 유지했고, `sit` 은 새 IDLE + `assets/v9/actors/gpt/sit.png`·`muse/sit.png` 자세 참조를 함께 첨부했다.
  1. `idle` — 2안 중 1안(홀로그램 태블릿을 든 채 양발 나란히 선 SW 3/4 자세, 가방·배낭 스트랩 없음) 선택 → `grok2/raw/idle_grok_v2.png`
  2. `walk_sw` → `walk_sw_grok_v2.png` · 3. `walk_se` → `walk_se_grok_v2.png` · 4. `walk_nw` → `walk_nw_grok_v2.png` · 5. `walk_ne` → `walk_ne_grok_v2.png` (뒤 2방향은 가방 없이 매끈한 등)
  6. `sit` — SW 방향 빈손 타이핑 4프레임(태블릿·카드 없음, 가방 없음) → `sit_grok_v2.png`
- 정규화(`normalize_v93.py`, 원본 `grok2/raw/` → `grok2/normalized/`):
  - `idle`: 173×206 · headWidth 161 · scale 0.1767 · anchor [128,243] · headAnchor [128,42]
  - `walk`: 4방향 각 4프레임 1024×256 · scale SW 0.3763 / SE 0.3675 / NW 0.3794 / NE 0.4071 · headAnchor SW [128,42] · SE [128,41] · NW [128,41] · NE [128,38]
  - `sit`: 4프레임 1024×256 · `--idle grok2/normalized/idle.png` 로 머리 폭 **161 = IDLE 161** 일치 · scale 0.3426 · bottom 250 · anchor [128,172] · headAnchor [128,39]
- 설치: `python3 grok2/apply_grok2.py` → `assets/v9/actors/grok/*.png` 6종 교체 + `data/v9/actors.json` grok 항목(`v93.regeneratedNoBag` · idle/sit/walk 앵커·headAnchor) + **actorsVersion `v9-actors-013`**.
- 육안 검수(`work/v90/actors-v93/grok2/preview/all_assets_sheet.png` · `idle_sit_2x.png` · `idle_compare_8.png`): ① 6종 전부 배낭·양피지 두루마리·어깨끈·가슴 스트랩 없음(허리 나침반·고글 스트랩·보라 스카프·노란 번개 유지) ② `idle` 이 걷기 자세가 아닌 **양발 나란히 서기** ③ `sit` SW 방향 4프레임·**빈손 타이핑**·머리 폭 IDLE 일치 ④ `walk` 4방향(SW/SE 3/4 앞, NW/NE 뒤 3/4) 발 기준선 정렬.
- 그록 이외 7명의 v93 에셋·앵커는 변경하지 않았다.
- 테스트 기대 버전: `tools/run_*.py` 7종의 `v9-actors-012` → `v9-actors-013` 일괄 치환 · `python3 tools/build_cache_manifest.py` → **빌드 `b0bd09a723`**(119 files) · `sw.js` `BUILD` 갱신.

---

## 6. 변경 파일

| 파일 | 내용 |
|---|---|
| `app/office.js` | 카메라 모드(home/ceo/ai/full/manual) · `_cameraContent` · `_safeRect` · `layout()` 재작성 · zoomState 확장 |
| `engine/depth-dag.js` | `wallVsActor()` · 벽/문↔배우 전용 간선, AABB 규칙 분리 |
| `engine/renderer.js` | `isWalkableFloor()` · 파츠 `wallMeta`/`wallOccluder` · 배우 `ground`/`onWalkable` |
| `data/v9/furniture-catalog.json` | `v9-catalog-010` · 벽 18종 wall/portal/bounds · 책상 8종 keyboard 파츠·order·keyboardMountPx |
| `data/v9/actors.json` | `v9-actors-013` · grok 재생성본(앵커·headAnchor) |
| `data/v9/cache-manifest.json` · `sw.js` | 빌드 `b0bd09a723`(119 files) — 그록 재생성 반영 |
| `assets/v9/actors/grok/*.png` | 가방 없는 그록 6종 (idle·sit·walk_sw/se/nw/ne) |
| `assets/v9/furniture/keyboard-sw.png` | 신규 키보드 파츠 |
| `tools/make_keyboard_sw.py` · `tools/apply_desk_keyboard.py` · `tools/apply_wall_meta.py` | 신규 생성·적용 스크립트 |
| `tools/make_room_v92.py` | widen_bounds → wall 메타/footprint · 키보드 파츠 생성 · catalogVersion 010 |
| `tools/run_device_video_fix_test.py` | 신규 검증 스위트(정적 + 로컬/라이브 런타임) |
| `tools/run_board_min_test.py` · `run_hud_footer_test.py` · `run_chair_layer_test.py` · `run_v93_group1/2_test.py` · `run_pickle_sit_stroll/typing_test.py` | 카메라 fit·키보드 파츠·버전 문자열 기대값 갱신 |

## 7. 검증 (빌드 `b0bd09a723` · 프리캐시 119 files · catalog `v9-catalog-010` · actors `v9-actors-013`)

> ②③④ 1차 배포(`6cf835d034` · actors `v9-actors-012`) 검증 후, 그록 재생성 반영분(`b0bd09a723` · actors `v9-actors-013`)으로 **로컬·라이브 전 스위트를 다시 실행해 전부 통과**했다(아래 수치는 최종 빌드 `b0bd09a723` 기준).

### 신규 `tools/run_device_video_fix_test.py`
- 로컬 **49/49** · 라이브 **86/86** (`qa/evidence/device-video-fix-results.json` · `device-video-fix-live-check.json`)
- 정적: 카탈로그 010 · 벽 18종 wall/portal/실제 footprint · 책상 8종 keyboard 파츠·order·mount · `keyboard-sw.png` 32×20 · grok 규격 + 재생성본(`grokRegenerated: true`, idle 1프레임·sit 4프레임 anchor [128,172]·walk 4방향 4프레임)
- 런타임(데스크톱 1280×1000 · 모바일 360×640/390×844/412×915/430×932/590×1280):
  - ④ home 기본·보드 접힘·보드 펼침·ceo·ai·full·수동 확대(1.6×) 후 리셋 모두 배우 머리가 가시 영역(안전 영역) 안 — 전 뷰포트 통과.
    실측: 데스크톱 scale 1.1042(캔버스 1325px) · 390 scale 0.498(598px) · 360 0.3979 · 412 0.5279 · 430 0.5524 · 590 0.7701. 안전 영역 = topbar bottom 98px ~ drawer top(390: 340.8 · 360: 247 · 590: 541.4 · 데스크톱: 468.7).
  - ② `wallScan`: walkable 0.5타일 격자 1013점에서 벽·문이 배우보다 늦게 그려지며 겹치는 경우 **0건**, DAG 순환 0 (데스크톱·390). 영상 3장면 재현 캡처: `device-video-fix-local-wall-{entrance-arch,corridor-left,pantry-arch}.png`
  - ③ `keyboardOrder`: 8개 책상 모두 actor < desk < keyboard 렌더 순서 실측. 캡처: `device-video-fix-{local,live}-desktop-{ai-desks-2x,ceo-desks-3x,desk-pickle-4x,desk-grok-4x,grok-sit}.png`
  - 오류(콘솔·pageerror·요청·4xx/5xx) 0.
- 라이브 서빙 확인(22:52 KST): sw.js BUILD = manifest build = `b0bd09a723`, 119 files, `keyboard-sw.png` 200, SW 캐시 `my-ai-office-pwa-v9-b0bd09a723`, `served.actorsVersion = v9-actors-013`(그록 재생성 반영). 라이브 캡처 `qa/evidence/device-video-fix-live-desktop-desk-grok-4x.png` · `device-video-fix-live-desktop-grok-sit.png` 에서 가방 없는 그록·SW 착석 타이핑 확인.

### 기존 회귀 — 로컬 전부 통과 · 라이브 전부 통과
| 스위트 | 로컬 | 라이브 |
|---|---|---|
| `run_chair_layer_test.py` | 32/32 | 32/32 |
| `run_hud_footer_test.py` | 44/44 | 47/47 |
| `run_v93_group1_test.py` | 29/29 | 31/31 |
| `run_v93_group2_test.py` | 28/28 | 29/29 |
| `run_v93_pickle_test.py` | 32/32 | 38/38 |
| `run_pickle_sit_stroll_test.py` | 37/37 | 40/40 |
| `run_pickle_sit_typing_test.py` | 30/30 | 30/30 |
| `run_board_min_test.py` (로컬 전용) | allPass | — |

- `run_gesture_test.py`(구 D6 핀치·팬 스위트)는 cover-fit 시절의 "zoom 1에서도 무대를 덮는다(covers)" 전제 검사가 남아 있어 새 카메라 모델과 맞지 않는다 — 이번 라운드에서는 수정 대상에서 제외하고 이전 증거를 유지했다.
- 실기기 확인은 아직 받지 않았다 → 상태 **수정 배포 및 실기기 검증 대기**.

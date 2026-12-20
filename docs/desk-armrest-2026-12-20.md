# MY AI OFFICE v9.0 — 책상 파츠 잔여 의자 팔걸이 픽셀 제거 (피클 손 위 팔걸이 조각) · 2026-12-20

사용자 실기기 캡처 (`attachments/2026-12-20/59790-08a1d1bb4c164952a34734d36f3d5a69.jpg`, 빨간 동그라미 = 피클 오른손/손목 위):

> "내가 보내준 사진속 빨간 동그라미 안을 보면 의자 팔걸이가 작게 보이고있어 수정해줘"

직전 라운드(`efcf625` 의자 레이어 규칙: chair 파츠를 착석 배우 뒤로) 이후에도 **남아 있던 팔걸이 조각**을 찾아
책상 8종(`desk-ai-1..6` · `desk-ceo-1..2`) 전수에서 제거하고, `rebuild/v9.0`·`main` 에 배포했다.
(`archive/v8.4`, `archive/v9.1` 무변경 · 캐시 빌드 **`c05651059e`** · 97 files)

---

## 1. 원인 실측 — `desk.png` 안에 섞여 있던 의자 왼팔걸이 훅

`desk` 파츠는 `variant.order` 상 착석 배우 **뒤(나중 = 화면 위)** 에 그려진다
(`chair-back → chair-seat → actor:seat_1 → desk`). 그런데 `tools/make_room_v92.py` 가 책상 crop 에서
의자 파츠를 떼어낼 때 쓰는 `chair_poly`(AI 책상 `CHAIR_REL fx0 0.56` / 대표실 `chair_rel`)가
**의자 왼쪽 팔걸이 훅(armrest hook)** 을 덮지 못했다. 훅은 `chair_poly` 왼쪽 바깥으로 3~12px 튀어나와 있어
`desk = fg & ~chair_poly` 에 그대로 남았고, 그래서 팔걸이 조각이 피클·대표실 캐릭터의 손·손목 위로 그려졌다.

수정 전(빌드 `8c80280fee`) `desk.png` 의 팔걸이 훅 영역(아래 span) 안 **비초록(fg) 픽셀 중 desk 알파>40** 실측:

| 책상 defId | 훅 영역(px) | 수정 전 desk 잔여 픽셀 | 수정 후 desk 잔여 | chair-back 귀속 | 비고 |
|---|---|---|---|---|---|
| `desk-ai-1` (피클) | 48 | **13** | **0** | 48 | 사용자 빨간 동그라미 위치 — 피클 오른손 위 |
| `desk-ai-2` (GPT) | 46 | **19** | **0** | 46 | |
| `desk-ai-3` (제미나이) | 36 | **16** | **0** | 36 | |
| `desk-ai-4` (클로드) | 35 | **16** | **0** | 35 | |
| `desk-ai-5` (그록) | 99 | **74** | **0** | 99 | 훅 + 의자 좌판 왼쪽 가장자리(크롭이 넓어 chair_poly 왼쪽 밖으로 2~3px 노출) |
| `desk-ai-6` (뮤즈) | 39 | **26** | **0** | 39 | |
| `desk-ceo-1` (윤찌) | 139 | **12** | **0** | 139 | 대표실 의자 왼팔걸이 훅 왼쪽 끝 |
| `desk-ceo-2` (은진) | 109 | **78** | **0** | 109 | |
| **합계** | **551** | **254** | **0** | **551** | |

- 추가로, 각 `desk.png` 에 **본체와 떨어진 작은 잔여 조각**(이웃 가구·바닥 반점, 400px 미만)이 책상마다 1~4개씩
  붙어 있었다(총 20개). 그중 `desk-ai-5/desk.png` 의 이웃 책상 조각(88..94, 1..22 → 캔버스 892..898, 406..427)은
  **제미나이 오른손**을, `desk-ai-4/desk.png` 의 이웃 조각(84..90, 1..11 → 798..804, 375..385)은
  **GPT 왼손**을 덮고 있었다(수정 전/후 라이브 캔버스 픽셀 diff 로 확인). 함께 제거했다.
- `desk` ↔ `chair-seat` 경계의 안티에일리어싱(두 파츠 알파 40~64)은 종전과 동일하게 남는다(시각 영향 없음).

## 2. 수정 내용

| 파일 | 변경 |
|---|---|
| `tools/make_room_v92.py` | `AI_DESK_ARM_SPANS`(6종) · `CEO_DESK_ARM_SPANS`(2종) — 의자 왼팔걸이 훅 픽셀을 파츠 crop(final px) 기준 `(y, x0, x1)` 포함 범위로 정의. `PartBuilder.add` 에 `crop_add` / `crop_remove` 추가 — 훅 픽셀을 `chair-back.png`(배우 뒤 레이어)에 넣고 `desk.png` 에서 뺀다(rows < seat_line → chair-back, ≥ → chair-seat 분기 유지). `drop_small_components(mask, 400)` 로 `desk` 마스크의 본체와 떨어진 잔여 조각 제거. `crop_final_box` · `arm_spans_crop_mask` 헬퍼 추가. 방·가구 카탈로그 수치(anchor·bounds·order·catalogVersion v9-catalog-006)는 무변경. |
| `assets/v9/furniture/desk-*/desk.png` (8) | 훅 픽셀·잔여 조각 알파 제거 — 8개 `desk.png` 불투명 픽셀 합 40,612 → 39,215 (−1,397px: 팔걸이 훅 + 잔여 조각) / 크기·앵커 무변경 |
| `assets/v9/furniture/desk-*/chair-back.png` (8) | 훅 픽셀 추가 귀속(배우 뒤 레이어) |
| `tools/verify_desk_armrest.py` (신규) | 8개 책상 전수 정적 검증 — `desk.png` 훅 영역 잔여 0 · `chair-back.png` 훅 전부 귀속 · 400px 미만 잔여 조각 0 · `sw.js` BUILD == manifest(97 files). 결과 `qa/evidence/desk-armrest-check.json` |
| `sw.js` · `data/v9/cache-manifest.json` | `tools/build_cache_manifest.py` → build **`c05651059e`** · 97 files |

- 파츠 PNG 크기(`size`)·`anchorPx`·`bounds`·`collab` 등 나머지 파츠/가구는 재생성 결과 바이트 동일(생성기 결정적).
- `room-base.png`·`window-glass-mask.png`·`map.json`·`furniture-catalog.json`·`room-geometry.json` 무변경.
- `make_room_v92.py` 를 그대로 실행하면 `data/v9/actors.json` 이 옛 값(v9-actors-004/scale 0.39)으로 덮이므로
  이번 작업에서는 생성기 출력 중 바뀐 16개 PNG 만 반영했다(스크래치 사본에서 생성 후 diff 확인).

## 3. 정적 검증 (`python3 tools/verify_desk_armrest.py`)

```
desk-ai-1   hookZone   48  deskLeak   0  chairBackHook   48  smallStrays 0  comps [3742]  OK
desk-ai-2   hookZone   46  deskLeak   0  chairBackHook   46  smallStrays 0  comps [3726]  OK
desk-ai-3   hookZone   36  deskLeak   0  chairBackHook   36  smallStrays 0  comps [3884]  OK
desk-ai-4   hookZone   35  deskLeak   0  chairBackHook   35  smallStrays 0  comps [3837]  OK
desk-ai-5   hookZone   99  deskLeak   0  chairBackHook   99  smallStrays 0  comps [4036]  OK
desk-ai-6   hookZone   39  deskLeak   0  chairBackHook   39  smallStrays 0  comps [3970]  OK
desk-ceo-1  hookZone  139  deskLeak   0  chairBackHook  139  smallStrays 0  comps [8414]  OK
desk-ceo-2  hookZone  109  deskLeak   0  chairBackHook  109  smallStrays 0  comps [7606]  OK
build c05651059e manifest c05651059e files 97 ok True
```

- 수정 전 빌드(0a1e72c) 캔버스 대비 수정 후 로컬 데스크톱 캔버스 픽셀 diff: 총 **188px / 7개 군집** —
  (736..741, 312..315) 피클 오른손 팔걸이 20px · (776, 309..314) 우측 1px 슬리버 5px ·
  (891..898, 406..416) 제미나이 손 복원 77px · (797..804, 375..384)·(752..757, 375..378) GPT 손 복원 82px ·
  (866..867, 451..452) 미세 잔여 4px. 그 외 캔버스 변화 0.

---

## 4. 검증 결과 (로컬 · 라이브 GitHub Pages)

| 테스트 | 로컬 (build `c05651059e`) | 라이브 (`https://yoonzzi-hi.github.io/my-ai-office/`) |
|---|---|---|
| **`tools/verify_desk_armrest.py`** (신규 정적) | **8 / 8 책상 OK** (`deskLeak 0` · `chairBackHook == hookZone` · `smallStrays 0`) | — (로컬 정적 검증) |
| `run_chair_layer_test.py` | **32 / 32** `ok: true` | **32 / 32** `ok: true` |
| `run_pickle_sit_typing_test.py` | **30 / 30** | **30 / 30** |
| `run_hud_footer_test.py` | 44 / 44 | **47 / 47** |
| `run_pickle_sit_stroll_test.py` | 37 / 37 | **40 / 40** |
| `run_v93_pickle_test.py` | 28 / 28 | **34 / 34** |

- 라이브 `chair-layer-live-check.json`: 데스크톱 1280×1000 · 모바일 390×844(DPR2) 모두
  책상 8석 `pass 8/8 · chairCoverPx 0 · footExposurePx 0 · orderOK true · cycles 0` ·
  회의 6석 `6/6 · chairCoverPx 0` · 스툴·벤치 4석 `4/4 · chairCoverPx 0` ·
  오류: 콘솔 0 · 페이지 오류 0 · 요청 실패 0 · HTTP 4xx/5xx 0.
- 라이브 `pickle-sit-typing-live-check.json`: 피클 `sit` 4프레임(fps 5, anchor [128,190]) 스틸 0→1→2→3 ·
  실시간 순환 0→1→2→3 (mismatch 0) · `seatChecks(pickle)` pass · `sitSinkPx 23.4` · `footExposurePx 0` ·
  라이브 자산 `sit.png` 200 · 캐시 `my-ai-office-pwa-v9-c05651059e` · 오류 0.
- 라이브 서빙 확인: `sw.js` BUILD **`c05651059e`** == `cache-manifest.json` build · 97 files ·
  `desk-ai-1/desk.png`·`chair-back.png` SHA-256 로컬과 라이브 일치
  (`desk.png 9e87be4c…`, `chair-back.png ccc8f3e2…`).

### 스크린샷 (`qa/evidence/`)

- **`desk-armrest-before-after-pickle-sit.png`** — 수정 전(왼쪽, `8c80280fee`: 피클 오른손 위 주황 팔걸이 조각) /
  수정 후(오른쪽, `c05651059e` 라이브: 깨끗한 손)
- **`desk-armrest-live-mobile-pickle-sit-f0-3-zoom.png`** · **`desk-armrest-live-desktop-pickle-sit-f0-3-zoom.png`** —
  라이브 모바일(390×844) · 데스크톱 피클 `sit` 4프레임(`pickle-sit-typing-live-{mobile|desktop}-pickle-sit-f0..3.png`)의
  빨간 동그라미 위치(피클 오른손) 클로즈업 — 4프레임 모두 팔걸이 조각 없음
- **`desk-armrest-parts-ai1-before-after.png`** — `desk-ai-1` `desk.png`·`chair-back.png` 수정 전/후 확대
- `chair-layer-{local|live}-{desktop|mobile}-pickle-sit.png` · `-ai-desks-2x.png` — 8인 착석 클로즈업(재촬영)
- `pickle-sit-typing-{local|live}-{desktop|mobile}-pickle-sit-f0..3.png` — 피클 `sit` 4프레임(재촬영)
- `qa/evidence/desk-armrest-check.json` — 정적 검증 결과

---

## 5. 배포 · 라이브 확인

- 커밋 `a73ff71 fix(v9.0): 책상 파츠 잔여 의자 팔걸이 픽셀 제거 — 8개 책상 desk.png 의 왼팔걸이 훅(13~78px)을 chair-back(배우 뒤 레이어)으로 귀속·잔여 조각 정리 + make_room_v92 크롭/마스크 반영 + 캐시 빌드 c05651059e`
- 푸시: `origin/rebuild/v9.0` · `origin/main` 모두 `a73ff71` (`archive/v8.4`, `archive/v9.1` 무변경)
- GitHub Pages 라이브: `sw.js` BUILD **`c05651059e`** · `cache-manifest.json` 97 files · `furniture-catalog.json` **`v9-catalog-006`** 확인 후 라이브 검증 실행.
- 라이브 스크린샷에서 피클 상태 배지가 `오류`로 보이는 것은 정적 호스팅에 `api/refresh` 백엔드가 없어 기존과 같은 동작.

---

## 6. 실기기(안드로이드) 확인 대기

자동 라이브 검증(데스크톱 1280×1000 · 모바일 390×844 DPR2)에서 피클 `sit` 4프레임 모두 팔걸이 조각이 사라진 것을 확인했지만,
최종 판정은 사용자 실기기 캡처 기준이므로 **실기기에서 빨간 동그라미 위치에 팔걸이 조각이 없는 것이 확인되기 전까지는
'수정 배포 및 실기기 검증 대기'** 상태로 둔다.

---

## 7. 이번 수정 범위 밖 — 함께 확인한 사항

- **`chair-seat` 파츠에 포함된 책상 상판 모서리 픽셀(기존 동작)**: AI 책상 `chair-seat.png` 의 아래쪽(예: `desk-ai-1` crop 로컬
  (66..82, 43..51))에 책상 상판 오른쪽 모서리 픽셀이 함께 들어 있다(수정 전부터). 착석 배우 스프라이트 하단이
  crop 로컬 y≈39 에서 끝나 이 영역과 겹치지 않아 화면에는 보이지 않는다. 이번에는 desk→chair 누수만 바로잡았다.
- **`desk-ai-3/desk.png` 왼쪽 아래 이웃 의자 등받이 윗부분(기존)**: `desk-ai-5` 의자 등받이 끝(로컬 (0..10, 50..81))이
  `desk-ai-3` 책상 본체와 1~2px 연결되어 있어 잔여 조각 필터로 분리되지 않는다. 깊이 순서상 `desk-ai_3`(뒤) → 그록(앞)이라
  그록을 가리지 않아 이번에도 유지했다.
- **회의 모드 원거리 3석 벽 가림** 등 직전 라운드에서 기록한 기존 문제는 변동 없음(`docs/chair-layer-2026-12-20.md` §7).

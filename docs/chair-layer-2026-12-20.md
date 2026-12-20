# MY AI OFFICE v9.0 — 의자 레이어 규칙 수정 (의자 팔걸이가 캐릭터 위로 올라오지 않게) · 2026-12-20

사용자 실기기 피드백:

> "속도 괜찮는디 의자 팔걸이가 케릭터 위로 표시돼 그부분만 체크해줘"

착석한 캐릭터 위로 의자 파츠(등받이·좌판·팔걸이)가 그려지던 문제를 **18석 전수** 실측해 고치고,
`rebuild/v9.0`·`main` 에 배포했다. (`archive/v8.4`, `archive/v9.1` 무변경 · 캐시 빌드 **`8c80280fee`** · 97 files)

---

## 1. 원인 실측 — chair 파츠가 배우보다 늦게(앞에) 그려진 픽셀 수

`role:"chair"` 파츠 중 착석 배우보다 **뒤 순서(늦게 = 화면 위로)** 그려져 배우의 불투명 픽셀(알파>40)을
덮은 픽셀을 렌더러 레이어 픽셀로 직접 셌다(수정 전 `09ca0e0` / 빌드 `e57e2d8b45` 기준 · 1200×800 논리 px).

| 좌석(18석) | 캐릭터 | 수정 전 chair 가림 | 비고 | 수정 후 chair 가림 |
|---|---|---|---|---|
| `ai_desk_1:seat_1` | 피클 | **18px** (`chair-seat`) + 124px(desk) | chair-seat 화면 박스 (754,330)–(775,347) 이 피클 sit 스프라이트 하단 2행에 걸침 | **0px** (desk 124px = 정상) |
| `ai_desk_2..6`, `ceo_desk_1..2` | GPT·제미나이·클로드·그록·뮤즈·윤찌·은진 | 0px (책상 desk 상판만 11~94px) | — | **0px** |
| `collab_table:seat_r` | 클로드 | **456px** (`chairs-near`) | 회의 근거리 의자 3개가 배우 뒤에 그려져 등받이·팔걸이가 몸통을 덮음 | **0px** |
| `collab_table:seat_bl` | 그록 | **761px** (`chairs-near`) | 〃 | **0px** |
| `collab_table:seat_br` | 뮤즈 | **2296px** (`chairs-near`) | 캐릭터의 대부분이 의자에 가림 | **0px** |
| `collab_table:seat_tl/tr/l` | 피클·GPT·제미나이 | chair 0px · 테이블 48/230/890px(정상) · **벽 1557+1433 / 296 / 774+654px** | chair 문제는 없음. 벽 가림은 아래 §7 참고 | chair **0px** |
| `pantry_stool_1/2:seat_1` | (탕비실 스툴 2석) | 0px | 스툴이 이미 배우 앞 순서 | **0px** |
| `garden_bench_1/2:seat_1` | (정원 벤치 2석) | 0px | 벤치가 이미 배우 앞 순서 | **0px** |

**해석**
- 사용자가 본 "의자 팔걸이가 캐릭터 위로" 의 뚜렷한 원인은 **단체 회의석(collab-table) 근거리 3석**이었다:
  `chairs-near`(근거리 의자 3개: 등받이+팔걸이)가 근거리 배우들보다 뒤 순서에 있어, 앉은 캐릭터의 몸통·얼굴을
  의자 등받이와 팔걸이가 덮었다(클로드 456 · 그록 761 · 뮤즈 2296px).
- 책상 8석은 `chair-seat`(좌판+팔걸이 합성)가 배우 뒤 순서였지만, 실제 겹침은 피클 `ai_desk_1` 의 하단 2행 18px 뿐이었고
  기본 착석 화면(8석)에서는 순서를 바꿔도 **캔버스 픽셀 차이 0**(before/after 캔버스 동일)이었다.
  그럼에도 규칙상 의자 파츠는 배우 뒤가 맞으므로 함께 바로잡았다.

---

## 2. 확정한 레이어 규칙 (SW ↙ 45° 아이소메트릭)

> **좌석 그룹 안에서 `role:"chair"` 파츠(등받이·좌판·팔걸이)는 자기가 감싸는 좌석(`coversSlots`)의
> 착석 배우보다 항상 먼저(뒤)에 그린다. `role:"desk"` 파츠(책상 상판·모니터·공유 테이블)는
> 원거리 좌석 배우의 하단을 가리는 자리인 `variant.order` 그대로 둔다.**

- **책상 8종(단일 슬롯)**: `chair-back` → `chair-seat` → `actor:seat_1` → `desk`
  (기존 `chair-back` → `actor:seat_1` → `chair-seat` → `desk` 에서 `chair-seat` 를 배우 앞으로 이동)
- **단체 테이블(6슬롯 공용)**:
  `chairs-far` → 원거리 3인(`seat_tl, seat_tr, seat_l`) → `table` → `chairs-near` → 근거리 3인(`seat_r, seat_bl, seat_br`)
  (기존 `chairs-near` 가 맨 끝 = 근거리 배우들 뒤에 있었음)
  - `chairs-far` 는 원거리 3석(`coversSlots: seat_tl, seat_tr, seat_l`), `chairs-near` 는 근거리 3석(`coversSlots: seat_r, seat_bl, seat_br`).
  - `table` 은 원거리 3인 뒤·근거리 3인 앞 — 테이블 상판이 원거리 착석자의 하단을 가리는 것은 정상(desk 규칙)이고,
    근거리 착석자는 테이블 앞에 앉은 것이라 테이블 위로 그려지며, `chairs-near` 가 그보다 뒤(아래 레이어)에 있다.
- **스툴·벤치**: `stool`/`bench`(`coversSlots: seat_1`) → `actor:seat_1` (기존 그대로, 규칙에 부합).
- 이 카탈로그에는 `SW` 변형만 있다. NE 등 다른 방향 변형을 추가하더라도 같은 규칙(의자는 배우 뒤)을 쓰고,
  의자가 카메라 쪽에 물리적으로 놓이는 변형만 그 좌석을 `coversSlots` 에서 빼고 별도 order 로 분리한다
  (`engine/renderer.js` `normalizeSeatGroupOrder` 주석).

---

## 3. 수정 내용

| 파일 | 변경 |
|---|---|
| `data/v9/furniture-catalog.json` | `catalogVersion` **v9-catalog-005 → v9-catalog-006** · 책상 8종 `order` `chair-back, chair-seat, actor:seat_1, desk` · collab-table `order` `chairs-far, ★, table, chairs-near, ★` · chair 파츠에 `coversSlots`(책상 `seat_1` / 의자 2파츠 = 각 3석 / 스툴·벤치 `seat_1`) |
| `engine/renderer.js` | **`normalizeSeatGroupOrder(entries, variant)`** 추가 — 좌석 그룹 순서를 만들 때 `role:"chair"` 파츠가 `coversSlots` 좌석의 배우보다 늦게 오면 배우 바로 앞(뒤 레이어)으로 안정 이동. 카탈로그 순서가 규칙과 어긋나도 팔걸이가 캐릭터 위로 올라오지 않는다(구 order 로 강제 적용해도 chair 가림 0 확인). |
| `app/office.js` | `seatChecks` 에 **`chairCoverPx`** 추가 — 같은 좌석 그룹의 chair 파츠가 배우보다 늦게 그려져 배우 픽셀을 덮은 수(0 이어야 함). `pass` 조건에 `chairCoverPx === 0` 포함. 기존 `cycles 0 · orderOK · footExposurePx 0 · floatingPx ≤ 2 · duplicateRender 0 · seatSlipPx 0` 유지. (이웃 스툴처럼 다른 가구와의 일반 깊이 겹침은 세지 않음) |
| `tools/make_room_v92.py` | 생성기 동기화 — `coversSlots`·새 `order`·catalogVersion v9-catalog-006 |
| `tools/run_chair_layer_test.py` | **신규** — 18석 전수(chairCoverPx 0 · seatChecks pass · orderOK · cycles 0 · footExposurePx 0) + 렌더 순서 실측 + 스크린샷 + 오류 0. `--live` 지원 |
| `sw.js` · `data/v9/cache-manifest.json` | `tools/build_cache_manifest.py` → build **`8c80280fee`** · 97 files |

---

## 4. 검증 결과 (로컬 · 라이브 GitHub Pages)

| 테스트 | 로컬 | 라이브 (`https://yoonzzi-hi.github.io/my-ai-office/`) |
|---|---|---|
| **`run_chair_layer_test.py` (신규)** | **32 / 32** `ok: true` | **32 / 32** `ok: true` |
| `run_pickle_sit_typing_test.py` | 30 / 30 | **30 / 30** |
| `run_hud_footer_test.py` | 44 / 44 | **47 / 47** |
| `run_pickle_sit_stroll_test.py` | 37 / 37 | **40 / 40** |
| `run_v93_pickle_test.py` | 28 / 28 | **34 / 34** |

- 라이브 생성 확인: `sw.js` BUILD **`8c80280fee`** == `cache-manifest.json` build(97 files) · `furniture-catalog.json` **`v9-catalog-006`** ·
  `engine/renderer.js` `normalizeSeatGroupOrder` · `app/office.js` `chairCoverPx` · 채널 캐시 `my-ai-office-pwa-v9-8c80280fee`.
- **18석 전수(데스크톱 1280×1000 · 모바일 390×844 DPR2 공통)** — 라이브 실측:

| 좌석군 | 인원 | `pass` | `chairCoverPx` | `footExposurePx` | `orderOK` | `cycles` | 렌더 순서(실측 인덱스) |
|---|---|---|---|---|---|---|---|
| AI 책상 6 + 대표실 2 | 8 | 8/8 | 전원 **0** (피클 `sitSinkPx 23.4`) | 0 | true | 0 | `chair-back < chair-seat < actor < desk` |
| 단체 회의 6 (`collab_table`) | 6 | 6/6 | 전원 **0** | 0 | true | 0 | `chairs-far < 원거리 3인 < table < chairs-near < 근거리 3인` |
| 탕비실 스툴 2 + 정원 벤치 2 | 4 | 4/4 | 전원 **0** | 0 | true | 0 | `stool/bench < actor` |
| **합계** | **18** | **18/18** | **18/18 = 0px** | **0** | **전원 true** | **0** |  |

- 오류: 데스크톱·모바일 모두 콘솔 0 · 페이지 오류 0 · 요청 실패 0 · HTTP 4xx/5xx 0.
- 결과 JSON: `qa/evidence/chair-layer-test-results.json`(로컬) · `qa/evidence/chair-layer-live-check.json`(라이브).
  같은 라이브 실행에서 `pickle-sit-typing-live-check.json`, `hud-footer-live-check.json`, `pickle-stroll-live-check.json`,
  `v93-pickle-live-check.json` 및 관련 스크린샷이 빌드 `8c80280fee` 로 갱신됨.

### 스크린샷 (`qa/evidence/`, `{mode}` = local | live)

- `chair-layer-{mode}-{desktop|mobile}-pickle-sit.png` — 피클 `sit` 클로즈업: 팔걸이가 몸통 위로 겹치지 않음
- `chair-layer-{mode}-{desktop|mobile}-ai-desks-2x.png` — AI 책상 6인(GPT·제미나이·클로드·그록·뮤즈·피클) 착석 2배, 전원 의자 등받이 뒤·책상 상판 앞
- `chair-layer-{mode}-{desktop|mobile}-canvas-seated.png` · `-page-seated.png` — 착석 전체 캔버스·페이지
- `chair-layer-{mode}-{desktop|mobile}-canvas-meeting.png` · `-meeting-zoom.png` — 단체 회의 6인(근거리 의자 3개가 캐릭터 뒤로)
- `chair-layer-{mode}-{desktop|mobile}-canvas-extras.png` · `-extras-pantry.png` · `-extras-garden.png` — 탕비실 스툴 2 + 정원 벤치 2 착석
- **`chair-layer-before-after-meeting.png`** — 수정 전(왼쪽: 클로드·그록·뮤즈가 의자 등받이·팔걸이에 가림) / 수정 후(오른쪽, 라이브) 비교
- `chair-layer-before-meeting-canvas.png` — 수정 전 캔버스(참고용, `09ca0e0` 렌더)

---

## 5. 배포 · 라이브 확인

- 커밋 `efcf625 fix(v9.0): 의자 레이어 규칙 — chair 파츠(등받이·좌판·팔걸이)를 착석 배우 뒤로(카탈로그 order·coversSlots + renderer normalizeSeatGroupOrder, seatChecks chairCoverPx) + 캐시 빌드 8c80280fee`
- 푸시: `origin/rebuild/v9.0` · `origin/main` 모두 `efcf625` (`archive/v8.4` `420b263`, `archive/v9.1` `6a9a51b` 무변경)
- GitHub Pages 라이브: `sw.js` BUILD **`8c80280fee`** · `cache-manifest.json` 97 files · `furniture-catalog.json` **`v9-catalog-006`** 확인 후 라이브 검증 실행.
- 라이브 스크린샷에서 피클 상태 배지가 `오류`·말풍선 "업무대장 연결을 다시 확인할게요"로 보이는 것은
  정적 호스팅에 `api/refresh` 백엔드가 없어 새 브라우저 컨텍스트에서 `sync-fail` 신호가 가는 기존 동작(이전 라운드와 동일).

---

## 6. 실기기(안드로이드) 확인 대기

자동 라이브 검증(데스크톱 1280×1000 · 모바일 390×844 DPR2)에서 18석 전수 `chairCoverPx 0` 을 확인했지만,
최종 판정은 사용자 실기기 캡처 기준이므로 **실기기에서 의자 팔걸이가 캐릭터 위로 올라오지 않는 것이 확인되기 전까지는
'수정 배포 및 실기기 검증 대기'** 상태로 둔다.

---

## 7. 이번 수정 범위 밖 — 함께 발견한 기존 문제

- **회의 모드 원거리 3석(`collab_table:seat_tl/tr/l`) 벽 가림**: `wall_inner_3`·`wall_inner_4` 파츠가 착석 배우(피클·GPT·제미나이)보다
  늦게 그려져 캐릭터 일부를 덮는다(피클 1557+1433px, GPT 296px, 제미나이 774+654px). 의자(role:chair) 가림은 0px 로 고쳐졌고,
  이는 벽 파츠 깊이 정렬·회의석 위치의 기존 문제라 이번 "의자 팔걸이" 수정 범위에는 넣지 않았다(다음 라운드 후보).
- **회의 테이블 상판 가림(48/230/890px)**: 원거리 착석 배우의 하단을 테이블이 가리는 정상 동작(desk 규칙).
- **이웃 스툴 겹침**: `pantry_stool_1:stool` 이 이웃 `pantry_stool_2` 착석 배우의 옆구리 4px 를 덮는 것은 서로 다른 가구 간 일반 깊이 정렬 결과(시각적 영향 없음).

# MY AI OFFICE v9.0 — 피클 앉기 위치 하향 + 걷기 모션 확인 기능 (2026-12-20)

> 후속 2차(2026-12-20): [hud-footer-2026-12-20.md](hud-footer-2026-12-20.md) — 피클 `sit` anchor 를 `162 → [128,150]` 으로 더 내리고, 이름·상태 표시창을 캐릭터 하단으로 옮겼습니다. 이 문서의 162·"HUD 이름표는 머리 위" 서술은 1차 기준입니다.
> 후속 3차(2026-12-20): [pickle-sit-anchor-130-2026-12-20.md](pickle-sit-anchor-130-2026-12-20.md) — 피클 `sit` anchor 를 `[128,150] → [128,130]`(`v9-actors-008`)으로 추가 하향했습니다.

사용자 실기기 캡처(`attachments/2026-12-20/59783-1cf3931dcd774f499b90f2e148d7bed8.jpg`)와 요청:

> "의자 위에 떠있는것처럼 보여 위치 좀 더 아래로 조정해야해 그리고 케릭터들이 앉아만있어서 움직이는 모션을 확인할수가넚어"

두 가지를 함께 반영했다: **① 피클(`pickle`) 앉기 위치를 의자 안으로 내림**, **② 자율 산책 순환 + 상단 `...` 메뉴의 '산책·모션 확인' 버튼(4방향 걷기 즉시 확인)**.
(`archive/v8.4`, `archive/v9.1` 브랜치·태그는 건드리지 않음 · `rebuild/v9.0` 과 `main` 만 갱신)

---

## 1. 피클 앉기 위치 하향 — `sit` anchor `190 → 162`

### 원인 실측 (ai_desk_1 · 논리 1200×800 캔버스 px)

| 요소 | 화면 y 범위 | 비고 |
|---|---|---|
| 좌석 hip line (`seat.contact.y`) | **308.53** | `ground 338.32 − seatHeightPx 29.79` |
| chair-back(등받이, actor 뒤 레이어) | 297 – 330 | `desk-ai-1` 파츠 anchorPx(68.68, 43.36) |
| chair-seat(좌판 앞, actor 앞 레이어) | 330 – 346 | order `chair-back → actor → chair-seat → desk` |
| desk(책상, actor 앞 레이어) | 296 – 379 | 모니터·상판이 몸통 아래를 가림 |

- 기존 `poses.sit.SW.anchor = [128, 190]` 은 sit 스프라이트의 **마지막 불투명 행(191)+1** 로 잡혀 있었다(구 7명과 같은 규칙).
  `drawRect.y = contact.y − anchor.y × scale` 이므로 피클 스프라이트 하단(192행)이 정확히 hip line 308.92 에 걸쳐
  **등받이 꼭대기(297~309 구간)에 올라앉은 것처럼** 보였다. v93 치이카와풍 피클은 구 스프라이트보다 몸통이 좁고(45px vs 58px)
  둥글어서 이 11px 차이가 "의자 위에 떠 있음"으로 더 크게 읽혔다.
- `anchor.y` 를 낮추면(값이 작아지면) `drawRect.y` 가 커져 스프라이트 전체가 아래로 내려간다. 1px = 0.39 논리 px.

### 보정

- `data/v9/actors.json` — **`pickle` 의 `poses.sit.SW.anchor` 만 `[128, 162]`** 로 변경 (`headAnchor [128, 28]` 유지 — 스프라이트 셀 기준이라 함께 내려감).
  - `actorsVersion`: `v9-actors-005` → **`v9-actors-006`**
  - `anchorNote` 추가: 스프라이트 하단(192)보다 30px 위 = 몸통이 좌석 안으로 **11.7px** 들어감(`sitSinkPx 11.7`)
  - 나머지 7명(`boss`·`wife`·`gpt`·`gemini`·`claude`·`grok`·`muse`) anchor `[128, 190]` **불변**
- 비교 실측(같은 책상): 190 떠 있음 → 175 약간 내려옴 → 165/162 몸통이 의자 안·책상 뒤로 들어가 책상에 앉은 모습 → 150 모니터에 얼굴까지 가림. **162 채택**
  (탕비실 스툴·정원 벤치에서도 190 은 등받이 위에 떠 있었고 162 는 좌판 위에 앉는다 — 같은 값으로 해결)
- 피클 sit 의 `headAnchor`·`walk` 4방향·`idle` 은 변경 없음. 에셋 PNG 변경 없음.

### 검사(`seatChecks`) 갱신 — `app/office.js`

- `footExposurePx` 는 원래 "hip line 아래로 삐져나온 불투명 배우 픽셀(앞 레이어 미가림)" 을 셌다. 구 7명은 anchor = 스프라이트 하단이라 항상 0 이었지만,
  피클은 **의도적으로 hip line 아래 11.7px 이 좌석 안으로 들어가므로** 기준선을 **좌석 바닥선(`seat.screenGround.y`)** 으로 옮겼다
  (의자/스툴/벤치 바닥 아래로 캐릭터가 삐져나오지 않는지).
- `seatChecks` 결과에 `sitSinkPx`(hip line 아래로 들어간 몫) 추가 — 피클 `11.7`, 나머지 7명 `0`.
- 나머지 기준(`floatingPx ≤ 2`, `orderOK`, `cycles 0`, `duplicateRender 0`, `seatSlipPx 0`)은 그대로.

---

## 2. 걷기 모션 확인 — 자율 산책 순환 + '산책·모션 확인' 버튼

### 2-1. 엔진 — `engine/seat.js` 에 `strolling` 상태 추가

```
seated --requestStroll(stops)--> strolling(phase out → wait → out … → back) --> settling --> seated
```

- `requestStroll(actorId, stops[{x,y,wait}])` — 앉은 배우가 `seat.entry` 로 나와 stops 를 차례로 걷고 wait(초) 만큼 서 있다가(서기 포즈)
  `seat.entry` 로 돌아와 기존 `settling` 경로로 다시 앉는다. **좌석 예약(`reservations`/`entryReservations`)은 도는 동안 그대로 유지**되어
  다른 배우가 좌석을 가져갈 수 없다. 도중에 다른 요청이 와도 `not_seated`/`seat_reserved` 로 안전하게 거절된다.
- `cancelStroll(actorId)` — 곧바로 `phase='back'` 으로 복귀(회의 시작·업무 배정·수동 조작 때).
- `update()` 의 `strolling` 분기: `_stepOut` → `_follow` → wait → 복귀 → 기존 `settling` 재사용. 이벤트 `strollStarted` / `strollCancelled`.
- 걷는 동안은 `actor.seatId` 가 남아 있어도 `mode='strolling'` 이라 렌더러가 `walk` 포즈(방향별 `walk_*.png`, 4프레임 8fps)로 그린다.

### 2-2. 자율 순환 — `app/office.js`

- `STROLL_SPOTS` — 탕비실 `(3.25,14.25)` · 중앙 복도 `(6.75,12.75)` · 정원 `(13.75,13.25)` · 단체석 앞 `(6.25,6.25)` · 통로 `(9.25,11.25)`.
  8명 책상 입구에서 모두 `nav.findPath` 경로가 있는 자리(실측)만 사용. 도착하면 3.0~5.0초 머문다.
- `_tickRoam()` — 8명 자동 착석이 끝난 뒤 `8~12초` 후 첫 산책, 이후 **`12 + random×8`초(12~20초)마다 한 명씩** 번갈아 일어나 산책하고 자기 자리로 돌아와 앉는다.
  - 시작하지 않는 조건: `frozen`(테스트·스틸 컷) · 모션 OFF · 자동 착석 중 · 회의 모드/복귀 중 · 투어 중
  - 고르지 않는 배우: 자기 자리가 아닌 배우 · **사용자가 선택(`selected`)한 배우** · **작업중/검토/승인대기 배지 배우**(업무 배정 충돌 방지)
  - 다른 산책자가 서 있는 지점은 건너뛰고, 지점을 차례로 순환. 짧은 말풍선(`STROLL_LINES`, 2.4초)으로 누가 나가는지 알린다.
- **충돌 처리**
  - `setMeeting(true)` → 회의 참석자 중 산책 중인 배우를 `cancelStroll` 로 즉시 복귀시킨 뒤 기존 회의 로직이 단체석으로 보낸다. 회의 중에는 자율 산책을 시작하지 않는다.
  - `setStatus`/`setTasks` 로 `working`·`review`·`approve` 가 되면 그 배우가 산책 중일 때 즉시 복귀(`_recallStroller`).
  - `goSeat`·`leaveSeat`·`sitAll`·`standAll` 은 산책 중인 배우를 만나면 `cancelStroll` 후 `{ok:true, returning:true}`.

### 2-3. 즉시 모션 확인 — '산책·모션 확인' 버튼

- **상단 `...`(더보기) 시트 → '보기 · 모션'** 줄에 `🚶 산책·모션 확인` 버튼(`#stroll-btn`) + 안내 문구 추가(`index.html`).
- **캐릭터 상세 카드**(`office-detail`)에도 같은 버튼(`.od-stroll`) — 상세 카드가 열린 캐릭터를 즉시 산책시킨다(산책 중엔 '산책 중' 표시, 버튼 비활성).
- `OfficeView.motionTour(actorId?)` — 기본은 **피클**. 피클이 앉아 있지 않으면 대기 중인 다른 배우. 모션 OFF면 켜서 보여 준다.
  - 버튼을 누르면 시트를 닫아 걷는 모습이 가려지지 않게 하고, 토스트 `산책 시작 — 네 방향 걷기를 보여 드려요`, 말풍선 `한 바퀴 걷고 올게요! 🚶`.
  - 동선 `MOTION_TOUR` (실측, 9개 경유지): 책상 입구 `(6.75,2.75)` → 뒤쪽 통로 `(6.25,1.25)` **NE** → `(9.75,1.25)` **SE** →
    `(11.25,2.25)` → 문 밖 정원 `(13.75,13.25)`·`(15.75,11.25)` (**SW·NW·NE·SE** 혼합) → 복도 `(11.25,12.25)`·`(8.25,12.25)` **NW/SW** →
    `(6.25,9.75)`·`(6.25,5.25)` **NE** → 제자리 `ai_desk_1:seat_1` 착석. 한 바퀴 약 **26.5초**, 네 방향이 모두 나온다.
  - 투어 중에는 자율 산책 타이머를 `+26초` 로 미루고, 투어가 끝나면(착석 정착 시작) 자율 순환이 다시 이어진다.

---

## 3. 서비스워커 · 캐시 빌드

- `tools/build_cache_manifest.py` 재실행 → `data/v9/cache-manifest.json` **build `747763288f` · 97 files**
- `sw.js` `const BUILD = '747763288f'` (매니페스트 build 와 일치)
- 추가된 파일 없음(기존 파일 수정만) — 프리캐시 97 files 유지

---

## 4. 검증 결과

검증 스크립트: `tools/run_pickle_sit_stroll_test.py` (`--live` 로 라이브 모드)
결과 파일: `qa/evidence/pickle-stroll-test-results.json`(로컬) · `qa/evidence/pickle-stroll-live-check.json`(라이브)

| 항목 | 로컬 | 라이브 (GitHub Pages) |
|---|---|---|
| 체크 통과 | **37 / 37** (`ok: true`) | **40 / 40** (`ok: true`) |
| 정적 | actorsVersion `v9-actors-006` · pickle anchor `[128,162]` · 나머지 7명 `[128,190]` · BUILD==manifest `747763288f` · 97 files | `actors.json` anchor `[128,162]` · BUILD==manifest |
| 좌석 검사 8인 | 8/8 pass · 부양 0px · `sitSinkPx` 피클 **11.7** / 나머지 0 · 발 노출 0 · orderOK · 순환 0 · 중복 0 | 동일 |
| `...` 메뉴 버튼 | 시트 열림 · `🚶 산책·모션 확인` 보임 · 누르면 시트 닫힘(aria-hidden true)·피클 `strolling` 시작 | 동일 |
| 4방향 걷기(실시간) | SW·SE·NW·NE 모두 관찰 · 시트/프레임 불일치 **0** · 방향별 `walk_*.png` 일치 · 프레임 0~3 모두 · 26.5초 · 제자리 복귀 seated · seatChecks pass | 동일 |
| 자율 산책(실시간) | 투어 직후 `boss` 가 스스로 일어나 18초 산책 후 복귀(착석 8→7→복귀) · 걷기 스틸 확보 | 동일 |
| 자율 순환(시뮬 78초) | 5회 시작 · 간격 12.5 / 19.8 / 16.1초 · 5명 순환(서로 다른 배우) · 각자 복귀 | 동일 |
| 회의 충돌 | 투어 중 회의 ON → `phase back` 즉시 복귀 → `collab_table:seat_tl` 착석 | 동일 |
| 업무 배정 충돌 | 산책 중 `진행중` 배정 → `phase back` 즉시 복귀 → 제자리 재착석 | 동일 |
| 오류 | 콘솔 0 · 페이지 오류 0 · 요청 실패 0 · HTTP 4xx/5xx 0 (데스크톱·모바일) | 동일 |

- 뷰포트: 데스크톱 1280×1000 DPR1 · 모바일 390×844 DPR2(터치) 양쪽 모두 통과.
- 기존 회귀: `tools/run_v93_pickle_test.py`(로컬) **26 / 28** — 실패 2건은 둘 다 `*_boot` 의 `actorsVersion == 'v9-actors-005'` 하드코딩(이번에 006 으로 올린 부분)뿐이고,
  프레임 표 16/16 · 4방향 실투어 불일치 0 · 8인 왕복 8/8(부양 0·발 노출 0·순서 OK·순환 0·중복 0) · HUD 착석 8 · 오류 0 은 모두 통과했다.

### 스크린샷 (`qa/evidence/`)

- `pickle-stroll-{local|live}-{desktop|mobile}-pickle-sit.png` — 피클이 의자 안·책상 뒤에 앉은 클로즈업 (3배 확대)
- `pickle-stroll-{local|live}-{desktop|mobile}-page-sit.png`, `-canvas-sit.png` — 착석 화면 전체 · 캔버스 원본
- `pickle-stroll-{local|live}-{desktop|mobile}-sheet-button.png` — 상단 `...` 시트의 '🚶 산책·모션 확인' 버튼
- `pickle-stroll-{local|live}-{desktop|mobile}-walk-{sw,se,nw,ne}.png` — 버튼 클릭 뒤 실제로 걷는 4방향 스틸
- `pickle-stroll-{local|live}-{desktop|mobile}-page-walk1.png`, `-page-walk2.png` — 걷는 중 페이지 전체(토스트 포함)
- `pickle-stroll-{local|live}-{desktop|mobile}-roam-walk.png`, `-page-roam.png` — 자율 산책 중인 배우(투어 직후 다른 캐릭터) 스틸·페이지

---

## 5. 배포 · 라이브 확인

- 커밋
  - `3158c03 fix(v9.0): 피클 앉기 위치 하향(sit anchor 190→162, actorsVersion v9-actors-006) + 자율 산책 순환·'산책·모션 확인' 4방향 걷기 버튼 + 캐시 빌드 747763288f`
  - `821f103 docs(v9.0): 피클 앉기·산책 모션 로컬 검증 증거(빌드 747763288f) — 스크린샷 28장·체크 JSON·문서`
  - (본 문서의 라이브 절 갱신 커밋 포함)
- 푸시: `origin/rebuild/v9.0`, `origin/main` 모두 동일 커밋 (archive/v8.4 · archive/v9.1 무변경)
- GitHub Pages(`https://yoonzzi-hi.github.io/my-ai-office/`): Pages 빌드 `built 821f103` →
  라이브 `sw.js` BUILD **`747763288f`** == `cache-manifest.json` build `747763288f` (97 files) ·
  라이브 `data/v9/actors.json` `actorsVersion` **`v9-actors-006`** · pickle `sit` anchor **[128,162]** ·
  새 브라우저 컨텍스트에서 캐시 `my-ai-office-pwa-v9-747763288f` 생성 ·
  피클 에셋 6개 HTTP 200 (sit 33,274 / idle 54,521 / walk_sw 180,611 / walk_se 189,550 / walk_nw 146,729 / walk_ne 147,827 bytes)
- 라이브 검증(`tools/run_pickle_sit_stroll_test.py --live`): **40 / 40 통과** (`qa/evidence/pickle-stroll-live-check.json`)
  - 데스크톱(1280×1000)·모바일(390×844 DPR2) 모두: 8인 착석 · 피클 seatChecks pass(부양 0 · `sitSinkPx 11.7` · 발 노출 0 · orderOK) ·
    시트 버튼 클릭 → 피클 `strolling` · 실시간 4방향 걷기(SW 47–49 / SE 57–58 / NW 56–59 / NE 67–68 샘플, 불일치 0, 프레임 0–3 모두) ·
    26.5초 뒤 `ai_desk_1:seat_1` 착석 · 투어 직후 `boss` 자율 산책 18초 후 복귀 · 충돌(회의·업무 배정)·순환 시뮬 5회(간격 13.5–18.5초) ·
    콘솔 0 · 페이지 오류 0 · 요청 실패 0 · HTTP 4xx/5xx 0

### 실기기(안드로이드) 확인 대기

데스크톱·모바일 브라우저 라이브 자동 검증은 통과했지만, 사용자가 보내 준 실기기 캡처 기준으로 최종 판정하는 규칙에 따라
**실기기에서 피클 앉기 위치와 걷기 모션이 확인되기 전까지는 '수정 배포 및 실기기 검증 대기'** 상태로 둔다.

---

## 남은 관찰 / 참고

- HUD 이름표는 각자 머리 위에 그려지는 기존 규칙 그대로다. 피클이 책상 안으로 내려오면서 바로 아래 책상에 앉은 `클로드` 의 이름표가
  피클의 몸통 아래쪽(태블릿 부근)과 겹쳐 보인다(데스크톱의 이름표 표시 모드에서만, 모바일 기본은 점 표시). HUD 배치 규칙 자체는 이번에 건드리지 않았다.
- 자율 산책·투어는 `frozen`(스틸/테스트) 과 모션 OFF 에서는 움직이지 않는다.

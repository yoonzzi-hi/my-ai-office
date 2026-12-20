# MY AI OFFICE v9.0 — v93 피클(pickle) 선적용 (2026-12-19)

사용자 요청 `"응 느낌 일단 좋은데 피클만 먼저 모션 적용해서 배경과 어울리는지 확인해보고싶어"` 에 따라,
나머지 7명을 뽑기 전에 **피클(`pickle`) 한 명만** 새 치이카와풍 v93 에셋
(`work/v90/actors-v93/pickle/normalized/`)으로 앱에 선적용하고 라이브에서 확인했다.
(`archive/v8.4`, `archive/v9.1` 브랜치·태그는 건드리지 않음 · `rebuild/v9.0` 과 `main` 만 갱신)

## 1. 에셋 반영

`work/v90/actors-v93/pickle/normalized/*.png` 6개를 `assets/v9/actors/pickle/` 에 복사·교체하고,
더 이상 `actors.json` 에서 참조하지 않는 옛 `assets/v9/actors/pickle/walk.png` 는 제거했다
(프리캐시 목록은 앱이 실제로 읽는 파일만 담는 규칙 — 94 → **97 files**: -1 +4).

| 파일 | 크기 | 알파 bbox | 내용 |
|---|---|---|---|
| `assets/v9/actors/pickle/idle.png` | 256×256 | (49,40)–(207,246) | 서기 1프레임 |
| `assets/v9/actors/pickle/sit.png` | 256×256 | (70,26)–(186,192) | 앉기 1프레임 |
| `assets/v9/actors/pickle/walk_sw.png` | 1024×256 | (56,40)–(967,246) | 걷기 SW 4프레임 |
| `assets/v9/actors/pickle/walk_se.png` | 1024×256 | (58,40)–(967,246) | 걷기 SE 4프레임 |
| `assets/v9/actors/pickle/walk_nw.png` | 1024×256 | (60,36)–(967,246) | 걷기 NW 4프레임 |
| `assets/v9/actors/pickle/walk_ne.png` | 1024×256 | (60,39)–(965,246) | 걷기 NE 4프레임 |

`data/v9/actors.json` — **`pickle` 항목만** `proposed-actors-pickle-v93.json` 대로 갱신
(`actorsVersion` v9-actors-004 → **v9-actors-005**):

- `poses.idle.SW`: `idle.png` 1프레임 · anchor (128,243) · headAnchor (128,42)
- `poses.sit.SW`: `sit.png` 1프레임 · anchor (128,190) · headAnchor (128,28) · `anchorMeasured: true`
- `poses.walk`: `SW`→`walk_sw.png`(head 42) · `SE`→`walk_se.png`(head 42) · `NW`→`walk_nw.png`(head 38) · `NE`→`walk_ne.png`(head 41), 모두 4프레임 · 8fps · anchor (128,243)
- `v93` 메타(출처 ChatGPT 스레드·정규화일·bbox) 추가
- 나머지 7명(`boss`·`wife`·`gpt`·`gemini`·`claude`·`grok`·`muse`)은 그대로(`idle/sit/walk` × `SW` 1방향, 기존 `*.png` 참조)

## 2. 엔진 4방향 걷기 — 코드 수정 없이 기존 엔진으로 동작 확인

- `engine/seat.js` `facingOf(dx,dy)`: +x→`SE`, -x→`NW`, +y→`SW`, -y→`NE` (이동 중 `actor.facing` 갱신)
- `engine/renderer.js` `actorPose(actorDef, poseId, facing)` = `dirs[facing] || dirs.SW || …` → `poses.walk` 에 4방향이 있으면 방향별 시트 선택
- `engine/renderer.js` 걷기 프레임 = `floor(walkTime * fps) % frames`, 그리기 = `frame * cell[0]` 오프셋(256px씩) → `walk_*.png`(1024×256) 4프레임 정상 재생
- 앉기는 좌석 `slot.facing` = `SW` → `poses.sit.SW` 사용 (기존과 동일)
- `app/office.js` 는 `facing` 을 좌석 컨트롤러(`seatCtl`)에서 받아 그대로 넘기므로 수정 없음

실측 확인(로컬·라이브 동일):

- `frameTable` **16/16** (4방향 × 4프레임): `facing=SE, frame=2` → `walk_se.png` + `frame 2` 등 전부 일치
- 실제 경로 투어(`collab_table:seat_tl` 왕복, `spawn(8.25,0.75)` ↔ 좌석): 걷기 중 샘플
  `SW 143 · SE 47 · NW 66 · NE 165` 프레임, 방향별 `frames {0,1,2,3}` 모두 관찰, **시트/프레임 불일치 0**
- 부팅 자동 착석 중 실제 걷기 샘플(피클 스폰→`ai_desk_1:seat_1`): `NW` 방향, `walk_nw.png`, 불일치 0

## 3. 서비스워커 · 캐시 빌드

- `tools/build_cache_manifest.py` 재실행 → `data/v9/cache-manifest.json` **build `b71755c321` · 97 files**
  - `assets/v9/actors/pickle/`: `idle.png`, `sit.png`, `walk_ne.png`, `walk_nw.png`, `walk_se.png`, `walk_sw.png` 포함(옛 `walk.png` 없음)
- `sw.js` `const BUILD = 'b71755c321'` (매니페스트 build 와 일치 — 불일치 시 설치 거부 규칙 통과)
- 라이브 서비스워커 설치 확인: 새 브라우저 컨텍스트에서 캐시 `my-ai-office-pwa-v9-b71755c321` 생성됨

## 4. 검증 결과

검증 스크립트: `tools/run_v93_pickle_test.py` (`--live` 로 라이브 모드)
결과 파일: `qa/evidence/v93-pickle-test-results.json`(로컬) · `qa/evidence/v93-pickle-live-check.json`(라이브)

| 항목 | 로컬 | 라이브 (GitHub Pages) |
|---|---|---|
| 체크 통과 | **28 / 28** (`ok: true`) | **34 / 34** (`ok: true`) |
| 월드 | mapVersion `v9-p2c-003` · catalog `v9-catalog-005` · actors `v9-actors-005` · validation ok · 18석/8인 | 동일 (빌드 `b71755c321` · 97 files) |
| 에셋 로드 | 6개 이미지 `complete`, 크기 256/256/1024×256 | 6개 HTTP 200 (54,521 / 33,274 / 180,611 / 189,550 / 146,729 / 147,827 bytes) |
| `pose` 방향 선택 | `walk.SW/SE/NW/NE` → 각 `walk_*.png`, `idle.SW`→idle, `sit.SW`→sit | 동일 |
| 걷기 4프레임 | 4방향 시트 모두 프레임별 bbox 상이(움직임 있음) · `frameTable` 16/16 | 동일 |
| 서기(idle) | 이탈 후 `idle.png` frame 0 · 유닛 소스 일치 | 동일 |
| 앉기(sit) | `sit.png` frame 0 · `seatChecks.pass` · 부양 0px · 발 노출 0px · 순서 OK | 동일 |
| 4방향 실제 걷기 | 위 투어 실측, 불일치 0 | 동일 |
| 도달성 | 8 스폰 × 18석 = **144/144**, 단절 0 | 동일 |
| 8인 착석/이탈 왕복 | 이탈 8/8 · 착석 8/8 · 부양 0px · 발 노출 0 · 순서 실패 0 · DAG 순환 0 · 중복 0 | 동일 |
| HUD 착석 카운터 | 8 | 8 |
| 오류 | 콘솔 0 · 페이지 오류 0 · 요청 실패 0 · HTTP 4xx/5xx 0 (데스크톱·모바일 양쪽) | 동일 |
| SW | BUILD == manifest | `b71755c321` == `b71755c321` · 캐시 `my-ai-office-pwa-v9-b71755c321` |

- 뷰포트: 데스크톱 1280×1000 DPR1 · 모바일 390×844 DPR2(터치) 양쪽 모두 통과.

### 스크린샷 (`qa/evidence/`)

라이브:

- `v93-pickle-live-desktop.png` / `v93-pickle-live-mobile.png` — 라이브 페이지 전체(오전, 8인 착석·피클 새 에셋)
- `v93-pickle-live-{desktop,mobile}-sit.png`, `-pickle-sit.png` — 피클 앉기 클로즈업(실제 AI 책상 자리)
- `v93-pickle-live-{desktop,mobile}-idle.png` — 피클 서기 클로즈업(빈 자리 스틸, 가림 0px)
- `v93-pickle-live-{desktop,mobile}-walk-{sw,se,nw,ne}.png` — 걷기 4방향 스틸(방향별 시트·프레임 렌더)
- `v93-pickle-live-{desktop,mobile}-canvas.png`, `-canvas-sit.png` — 라이브 캔버스 1200×800 원본
- `v93-pickle-live-{desktop,mobile}-page-seated.png` — 라이브 첫 착석 화면(기본 프리셋)

로컬: 동일 파일명의 `v93-pickle-local-*` 22장 + `page-seated.png`

## 5. 배포

- 커밋: `a197778 feat(v9.0): v93 피클(pickle) 선적용 — 치이카와풍 idle·sit·4방향 walk(SW/SE/NW/NE) + 캐시 빌드 b71755c321` (및 본 문서·라이브 증거 커밋)
- 푸시: `origin/rebuild/v9.0`, `origin/main` 모두 동일 커밋
- GitHub Pages: `https://yoonzzi-hi.github.io/my-ai-office/` — Pages 빌드 `built` (commit `a197778…`), 라이브 `sw.js` BUILD `b71755c321` · 매니페스트 97 files · `actorsVersion` `v9-actors-005`

## 다음 단계(대기)

- 사용자가 라이브에서 피클 새 외형·모션과 배경의 어울림을 확인하면, 같은 규격으로 나머지 7명
  (`gpt → gemini → claude → boss · wife · grok · muse`) 순서로 생성·적용을 진행한다.

> 2026-12-20 후속: 피클 sit anchor 를 `190 → 162` 로 내려 의자 안에 앉도록 보정하고, 자율 산책 순환·'산책·모션 확인' 버튼을 추가했다 — `docs/pickle-sit-stroll-2026-12-20.md` 참조(actorsVersion `v9-actors-006`, build `747763288f`).

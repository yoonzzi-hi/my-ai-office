# MY AI OFFICE v9.0 — v93 2그룹 캐릭터(윤찌·은진·그록·뮤즈) 에셋 적용 (2026-12-20 6차)

사용자가 1그룹(피클·GPT·제미나이·클로드) v93 을 확인한 뒤

> "그리고 2그룹 케릭터들 작업 시작해줘"

라고 지시했고, 2026-12-19 지시:

> "윤찌, 은진, 그록, 뮤즈 이미지도 보내줄건데 이 4 케릭터는 미리 작업 중인 케릭터들(피클 등)과 비율이나 케릭터성이 조금 다른것처럼 느껴져, 윤찌 은진 그록 뮤즈는 치이카와풍 디자인이 맞춘 규격으로 다시 작업해줘"

에 따라 **2그룹 4명(윤찌 `boss` · 은진 `wife` · 그록 `grok` · 뮤즈 `muse`)** 을 1그룹 v93(치이카와풍 2등신 3D 클레이) 스타일·규격으로 다시 생성·정규화·적용·배포했다.
이로써 **8명 전원이 v93 규격(idle 256 · walk 4방향 1024×256 · sit 타이핑 4프레임 1024×256 · sit anchor [128,172])으로 통일**됐다.
`archive/v8.4`, `archive/v9.1` 브랜치·태그는 건드리지 않음 · `rebuild/v9.0` 과 `main` 만 갱신.

---

## 1. 생성 (ChatGPT 스레드 `에셋 제작 규격 합의`)

- 스레드: https://chatgpt.com/c/6b268ce9-af98-83ec-9d01-0c2586ec3f95 (1그룹·피클과 같은 스레드)
- 첨부(2장): ① 각 캐릭터의 2026-12-19 참고 디자인 원본 ② `style_ref_v93_group1.png` — 방금 완성한 1그룹(피클·GPT·제미나이·클로드) v93 IDLE 4명.
  "이 4명과 나란히 놓았을 때 한 가족처럼 보이는 비율·얼굴형·질감"으로 맞추라고 지시.
- 캐릭터마다 **IDLE → WALK SW → SE → NW → NE → SIT 타이핑(4프레임, 소품 없음)** 순서로 한 장씩 생성(총 24장 + 재생성 1장).
  프롬프트 원문: `work/v90/actors-v93/<id>/prompts/msg01~06*.txt`

| 캐릭터 | 참고 원본 | 핵심 특징(유지) | ChatGPT 생성 특이사항 |
|---|---|---|---|
| 윤찌 `boss` | `attachments/2026-12-19/58623-960fa666452d49ff95a9bc89a5e2a4e4.jpg` | 갈색 웨이브 머리 · 남색 정장 · 흰 칼라 · 파란 사선 줄무늬 넥타이 · 금색 단추 · 손 흔들기 | SIT 요청 시 2개 후보 → 1번 선택 |
| 은진 `wife` | `attachments/2026-12-19/58622-4a376c1cf6fe4b66a18d9060da2b2484.jpg` | 초콜릿 긴 웨이브 머리 · 흰 꽃 머리핀 · 진주 귀걸이 · 분홍 원피스 · 흰 피터팬 칼라 · 단추 3개 · 프릴 밑단 | SIT 1차본 4프레임이 투명 열 없이 맞닿아 있음 → 열 최소점(554/1100/1643)에서 분할(각 프레임 단일 컴포넌트) · 2개 후보 중 1번 선택 |
| 그록 `grok` | `attachments/2026-12-19/59778-20341c569f7447c185815b7b8adda8f5.jpg` (4컷 시트 중 1번째 컷) | 그레이퍼플 웨이브 머리 · 보라 렌즈 고글 · 보라 스카프+노란 번개 · 갈색 배낭+두루마리 · 나침반 · 홀로그램 행성 태블릿 | WALK SE 1차본이 불투명 회색 배경(알파 255)으로 나와 **투명 알파 PNG로 재생성**(`walk_se_grok_v2.png`, 4프레임 유지). SIT은 태블릿·카드 제거 |
| 뮤즈 `muse` | `attachments/2026-12-19/59354-851438f6861b44c0a4defaa37792e347.jpg` | 크림 후드 슈트 · 라벤더 베레모 · 목의 라벤더 헤드폰 · 노란 별 1개 | SIT·WALK 모두 소품 없음 |

- 결과 원본은 모두 **투명 알파 PNG** — 단일 `1254×1254`(idle), 걷기 시트 `2172×724`(4프레임), sit 타이핑 시트 `2172×724`(4프레임).
  ChatGPT 생성본의 저알파 배경 노이즈는 `normalize_v93.py` 의 `clean_alpha` 가 제거.
- 다운로드 원본: `downloads/` 에 자동 생성 파일명 그대로 남아 있고, `work/v90/actors-v93/<id>/raw/*_v1.png`(grok SE는 `walk_se_grok_v2.png`)로 복사해 보관.

## 2. 정규화 (`work/v90/actors-v93/normalize_v93.py`)

1그룹과 같은 규격: `idle` 206px·하단 246·중심 128(anchor `[128,243]`), `walk` 4프레임 공통 배율(중앙 프레임 높이 206, 하단 246),
`sit` 4프레임은 **머리 폭(bbox 상단 62% 구간 최대 행 폭)이 idle 머리 폭과 100% 일치**하도록 배율을 정하고 하단 y=250.
그룹2 `sit` 의 `actors.json` anchor 는 최신 표준 **`[128,172]`**(밤 창유리 마스크·10px 하향 라운드, v9-actors-011 이후 표준)을 적용했다.

| 캐릭터 | idle (bbox · 실루엣 · 머리 폭) | walk 배율 (SW/SE/NW/NE) · 실루엣 높이 | sit 배율 · 실루엣 · 머리 폭 (IDLE 대비) | sit headAnchor |
|---|---|---|---|---|
| 윤찌 (`boss`) | (48,40)–(206,245) · 159×206 · **157** | 0.3157 / 0.3027 / 0.3105 / 0.3072 · 202~208 | 0.3115 · 157~158×212~213 · **157~158 (100%)** | [128, 39] |
| 은진 (`wife`) | (36,40)–(220,245) · 185×206 · **185** | 0.3262 / 0.3124 / 0.3252 / 0.3278 · 203~210 | 0.3398 · 180~188×230~231 · **180~188 (97~102%)** | [128, 21] |
| 그록 (`grok`) | (42,40)–(212,245) · 171×206 · **159** | 0.3445 / 0.3453 / 0.3669 / 0.3643 · 200~210 | 0.3685 · 161×216 · **160~161 (100~101%)** | [128, 36] |
| 뮤즈 (`muse`) | (54,40)–(200,245) · 147×206 · **147** | 0.3428 / 0.3355 / 0.3477 / 0.3465 · 204~208 | 0.3056 · 152~153×197~198 · **146~148 (99~101%)** | [128, 54] |

- 참고(1그룹): gpt idle 167×206·머리 166 · gemini 183×206·177 · claude 194×206·194 · 피클 158×206·155.
- 검수 시트: `work/v90/actors-v93/<id>/preview/all_assets_sheet.png` · `preview_group2_all_assets_sheets.png` · `preview_group2_vs_group1_idle_8.png` (8명 나란히) · `make_group2_sheets.py`.
- 뮤즈는 후드형 몸통이 좁고 짧아(머리 폭 147) sit 실루엣이 152~153×197~198 로 다른 캐릭터보다 약간 작지만, 머리 폭은 idle 과 99~101% 일치한다.

## 3. 앱 반영

- `assets/v9/actors/{boss,wife,grok,muse}/` — `idle.png`(256×256) · `walk_{sw,se,nw,ne}.png`(1024×256) · `sit.png`(1024×256, 4프레임) 로 교체, 옛 `walk.png` 삭제.
- `data/v9/actors.json` → **`actorsVersion v9-actors-012`**
  - `boss`·`wife`·`grok`·`muse`: `poses.idle.SW`(headAnchor [128,42]) · `poses.walk.{SW,SE,NW,NE}`(frames 4 · fps 8 · anchor [128,243] · headAnchor 각 시트 실측) ·
    `poses.sit.SW`(frames 4 · fps 5 · anchor **[128,172]** · headAnchor 각 [128,39]/[128,21]/[128,36]/[128,54] · anchorNote = 표준 note + 2그룹 이전 메모) ·
    `v93` 메타(원본·bbox·idle 실측·walk 배율·sitTyping 실측).
  - `sitAnchorNote` — "2그룹도 v93 교체 완료(2026-12-20, v9-actors-012) — 8명 전원 sit 하단 y=250 · 머리 폭=idle · anchor [128,172]" 로 갱신.
- `engine/renderer.js`, `app/office.js`, `data/v9/furniture-catalog.json`(v9-catalog-008) 은 수정 없음 — 2그룹도 기존 다중 프레임 `sit`(4프레임·fps 5)·4방향 `walk` 를 그대로 사용.
- 캐시 빌드 **`3c52cf70dd` · 118 files** (106 + 그룹2 24개 PNG − 옛 walk.png 4개 = 118). `sw.js` BUILD == `data/v9/cache-manifest.json`.

## 4. 테스트 갱신

- **신규 `tools/run_v93_group2_test.py`** — 2그룹 전용(정적 실측 + 8명 착석/타이핑 순환/걷기 투어 + 라이브 HTTP).
  - 8명 자동 착석 후 **8명 전원 seatChecks pass** — `chairCoverPx 0` · `footExposurePx 0` · `orderOK` · `cycles 0` · `floatingPx 0` · `sitSinkPx 30.42` · `pose sit` · `frames 4` · `fps 5`.
  - 프레임 표: 8명 각각 walk 4방향×4프레임(16) + sit 4프레임(4), src·frame·fps 일치.
  - 실시간(비-frozen) sit 순환: 8명 각 2.4초 관찰에서 `0→1→2→3` 반복, `frame == floor(clock×5)%4` 불일치 0.
  - 실제 경로 걷기 투어: boss〈SW366/SE171/NE365/NW208〉· wife〈SW238/SE158/NE235/NW208〉· grok〈NW194/NE117/SE195/SW105〉· muse〈NW235/SW26/NE27/SE198〉 — 4명 모두 4방향 facing 관찰·frame/src 불일치 0·seat/leave pass.
  - 8인 자동 착석·실시간 watch(총 19.2초) 뒤에는 윤찌가 앱 자체 산책(`strolling`) 중일 수 있어, 투어 전 `settle()` 로 seated/idle 로 돌린 뒤 이탈한다.
- 기존 테스트 정합: `v9-actors-011 → 012` · `EXPECT_FILES 106 → 118` · `run_v93_pickle_test.py` 의 나머지 배우 검사(`othersUnchanged` → `othersV93` / `group2Walk4dirs`)를 **8명 전원 v93** 기준으로 정리.
- 좌석 카탈로그(v9-catalog-008, 탕비실 스툴 23.40) 그대로 — 그룹2 sit 이 스툴·벤치·회의 의자에서도 `footExposurePx 0`·`chairCoverPx 0` 로 통과.

## 5. 배포

- 코드 커밋 `ea473f0` → `origin/rebuild/v9.0` 푸시 → 증거 9배치(`8fe52ce` … `ebfa453`, 각 ~10MB) 푸시 → `origin/main` 도 `ebfa453` 으로 푸시.
  (증거 200여 파일 ≈ 94MB 는 GitHub HTTP 413(payload too large) 때문에 11MB 이하 배치 9개 커밋·푸시로 나눠 올렸다.)
- GitHub Pages 반영 확인: `sw.js` BUILD `3c52cf70dd` · 매니페스트 118 files · `actorsVersion v9-actors-012` · `catalogVersion v9-catalog-008` · 2그룹 24개 PNG HTTP 200·10KB+.

## 6. 검증 결과 (로컬 · 라이브, 데스크톱 1280×1000 · 모바일 390×844 DPR2)

| 스크립트 | 로컬 | 라이브 |
|---|---|---|
| **`run_v93_group2_test.py` (신규)** | **28/28** | **29/29** |
| `run_v93_group1_test.py` | 29/29 | 31/31 |
| `run_chair_layer_test.py` | 32/32 | 32/32 |
| `run_hud_footer_test.py` | 44/44 | 47/47 |
| `run_pickle_sit_stroll_test.py` | 37/37 | 40/40 |
| `run_pickle_sit_typing_test.py` | 30/30 | 30/30 |
| `run_v93_pickle_test.py` | 32/32 | 38/38 |

- 라이브 스크린샷: `qa/evidence/v93-group2-live-desktop-page-seated.png` · `v93-group2-live-mobile-page-seated.png` · `v93-group2-live-{desktop|mobile}-{boss,wife,grok,muse}-sit.png` (착석 클로즈업) ·
  `v93-group2-live-desktop-{boss,wife,grok,muse}-sit-f0..f3.png` (타이핑 4프레임 스틸) · `v93-group2-live-{desktop|mobile}.png` · `-canvas.png` · `-ai-desks.png`.
- 결과 JSON: `qa/evidence/v93-group2-test-results.json`(로컬) · `v93-group2-live-check.json`(라이브), 기존 6종 테스트 JSON 도 빌드 3c52cf70dd·v9-actors-012 로 갱신.
- 콘솔 0 · 페이지 오류 0 · 요청 실패 0 · HTTP 4xx/5xx 0 (로컬·라이브, 데스크톱·모바일).
- 참고: 라이브 화면의 `연결 지연` 배지는 GitHub Pages 에 `api/refresh` 백엔드가 없어 생기는 기존 `sync-fail` 신호(직전 라운드와 동일, 이번 변경과 무관).

## 7. 번들 자료

- `work/v90/actors-v93/{boss,wife,grok,muse}/` — `ref/`(참고 원본+스타일 참조) · `prompts/`(프롬프트 원문) · `raw/`(생성 원본) · `normalized/`(PNG+실측 JSON) · `preview/`.
- `work/v90/actors-v93/make_group2_sheets.py` · `preview_group2_all_assets_sheets.png` · `preview_group2_vs_group1_idle_8.png`.

## 8. 남은 정리

- `work/v90/actors-v93/README.md` 의 2그룹 안내를 완료 상태로 갱신.
- 8명 전원 v93 통일 완료 — 별도 후속 배포 없음.

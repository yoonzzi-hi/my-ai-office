# MY AI OFFICE v9.0 — v93 1그룹 캐릭터(GPT · 제미나이 · 클로드) 에셋 적용 (2026-12-20 5차)

사용자가 피클 v93(타이핑 4프레임 `sit` + 크기 일치 + 의자 레이어 수정)을 확인하고

> "좋아 이대로 다른 케릭터들도 제작진행해줘"

라고 승인했다. 한 ChatGPT 계정의 이미지 동시 생성 한도를 피하기 위해 **1그룹(원본 외형 유지 3명: GPT `gpt` · 제미나이 `gemini` · 클로드 `claude`)** 을
한 명씩 순서대로 생성 → 정규화 → 적용 → 배포·검증했다. (2그룹 윤찌·은진·그록·뮤즈는 다음 라운드.)
`archive/v8.4`, `archive/v9.1` 브랜치·태그는 건드리지 않음 · `rebuild/v9.0` 과 `main` 만 갱신.

---

## 1. 생성 (ChatGPT 스레드 `에셋 제작 규격 합의`)

- 스레드: https://chatgpt.com/c/6b268ce9-af98-83ec-9d01-0c2586ec3f95
- 원본 디자인 첨부(그대로 유지):
  - GPT `attachments/2026-12-19/58590-c9486801fee24059a9114819f552dcf3.jpg`
  - 제미나이 `attachments/2026-12-19/58587-24c8a10b0941432589c54b916dce3796.jpg`
  - 클로드 `attachments/2026-12-19/58589-8ca0bdae1c804abe882faed12cab2dea.jpg`
- 캐릭터마다 `gpt/ref·gemini/ref/claude/ref` 로 복사한 원본을 첨부하고 **IDLE → WALK SW → SE → NW → NE → SIT 타이핑** 순서로
  메시지를 보내 한 장씩 생성했다(프롬프트 원문: `work/v90/actors-v93/<id>/prompts/msg01~06*.txt`).
- 결과 원본은 모두 **투명 알파 PNG** — 단일 `1254×1254`(idle), 걷기 시트 `2172×724`(4프레임), sit 타이핑 시트 `2172×724`(4프레임).
  ChatGPT 생성본의 배경에 섞인 저알파 노이즈(alpha 1~20)는 정규화 스크립트가 solid(alpha>32) 본체 성분 주변만 남기고 제거했다.
- 외형 유지 확인(생성 결과 직접 검수):
  - **GPT**: 하늘색 머리(정수리 콩 머리 1가닥·갈라진 앞머리)·흰/크림 몸통·흰 칼라·파란 넥타이·하늘색 꼬리·한 손 흔들기·다른 손에 은회색 태블릿(뒷면 OpenAI 로고).
    *참고: 브리프에 적힌 '고글'은 원본 GPT 디자인에 없어 원본 그대로(고글 없음) 유지했다.*
  - **제미나이**: 보라 별 모양 후드(5뿔)·이마 노란 별·보라 스카프+노란 별·노란 망토·보라 스프링 노트(노란 별)·금테 보라 렌즈 돋보기.
  - **클로드**: 주황·테라코타 머리 볼륨·둥근 갈색 안경·흰 칼라+주황 넥타이·갈색 클립보드(체크 3줄)·노란 연필.
  - **SIT 타이핑**: 세 캐릭터 모두 소품(태블릿 / 노트·돋보기 / 클립보드·연필)을 완전히 빼고, 양손을 앞쪽 아래로 뻗어 번갈아 움직이는 4프레임.
- 다운로드 파일명은 ChatGPT 자동 생성 이름 그대로 `downloads/` 에 남아 있고, `work/v90/actors-v93/<id>/raw/*_v1.png` 로 복사해 보관.

## 2. 정규화 (`work/v90/actors-v93/normalize_v93.py`)

피클 v93 확정 규격 그대로: `idle` 실루엣 높이 206px·하단 y=246·중심 x=128(anchor `[128,243]`), `walk` 4프레임 공통 배율(중앙 프레임 높이 206, 하단 246, anchor `[128,243]`),
`sit` 4프레임은 **머리 폭(bbox 상단 62% 구간 최대 행 폭)이 idle 머리 폭과 100% 일치**하도록 배율을 정하고 하단 y=250·anchor `[128,190]`.

| 캐릭터 | idle (bbox · 실루엣 · 머리 폭) | walk 배율 (SW/SE/NW/NE) · 실루엣 높이 | sit 배율 · 실루엣 · 머리 폭 (IDLE 대비) | sit headAnchor |
|---|---|---|---|---|
| GPT (`gpt`) | (44,40)–(210,245) · 167×206 · **166** | 0.3267 / 0.3296 / 0.3252 / 0.3219 · 205~211 | 0.3220 · 166×209~210 · **166~167 (100%)** | [128, 42] |
| 제미나이 (`gemini`) | (36,40)–(218,245) · 183×206 · **177** | 0.3315 / 0.3341 / 0.3328 / 0.3155 · 204~209 | 0.3526 · 180×226 · **177~178 (100%)** | [128, 26] |
| 클로드 (`claude`) | (31,40)–(224,245) · 194×206 · **194** | 0.3363 / 0.3380 / 0.3135 / 0.3114 · 202~209 | 0.3709 · 197~198×227~232 · **192~196 (99~101%)** | [128, 20] |

- 피클(참고): idle 158×206·머리 155, sit 155×227·머리 155(100%), headAnchor [128,25].
- 번들 내부 자료: `work/v90/actors-v93/<id>/raw/`(생성 원본) · `normalized/`(PNG+실측 JSON) · `preview/all_assets_sheet.png` ·
  그룹 합성 `work/v90/actors-v93/preview_group1_ai_desks_seated.png` · `make_group1_sheets.py`.

## 3. 앱 반영

- `assets/v9/actors/{gpt,gemini,claude}/` — `idle.png`(256×256) · `walk_{sw,se,nw,ne}.png`(1024×256) · `sit.png`(1024×256, 4프레임) 로 교체,
  옛 `walk.png` 삭제(피클과 동일).
- `data/v9/actors.json` → **`actorsVersion v9-actors-010`**
  - `gpt`·`gemini`·`claude`: `poses.idle.SW`(headAnchor 각 [128,42]) · `poses.walk.{SW,SE,NW,NE}`(frames 4 · fps 8 · anchor [128,243]) ·
    `poses.sit.SW`(**frames 4 · fps 5 · anchor [128,190] · headAnchor 각 [128,42]/[128,26]/[128,20]**) · `v93` 메타(원본·실측).
  - 피클·나머지 4명(boss·wife·grok·muse) 항목은 그대로.
- `engine/renderer.js` 는 수정 없음 — 피클 라운드에서 추가된 `sit` 다중 프레임(`sitFrame = floor(clock×fps)%frames`)을 그대로 사용(7명 `frames:1` 은 항상 0).
- 의자 레이어 검사 정합 2건(새 v93 `sit` 실루엣이 커지며 드러난 것):
  1. `app/office.js seatChecks.chairCoverPx` — `renderer.normalizeSeatGroupOrder` 와 같은 규칙으로 **이 배우의 좌석을 감싸는(`coversSlots`) chair 파츠만** 가림으로 센다.
     (단체 테이블 `collab_table` 의 `chairs-near` 는 `seat_r/bl/br` 용 — 왼쪽 `seat_l` 에 앉은 제미나이와의 43px 겹침은 일반 깊이 정렬이지 팔걸이 가림이 아니다.)
  2. `data/v9/furniture-catalog.json` (`catalogVersion v9-catalog-007`) — 탕비실 스툴 `pantry-stool-1/2` `seatHeightPx` 21.67 → **23.40** (=v93 sit 하단 23.4px이 바닥선에 정확히 닿도록, `make_room_v92.py` 반영).
     그 전에는 스툴에서 새 sit 하단이 좌석 바닥선 아래 1.7px(0.7 논리 px) 넘쳐 `footExposurePx` 8~9가 잡혔다.
- 테스트 갱신: `v9-actors-009 → v9-actors-010`, 프리캐시 `97 → 106 files`, `run_v93_pickle_test.py` 의 others 검사를 그룹1(4방향 walk·4프레임 sit) 포함으로,
  `run_chair_layer_test.py` catalogVersion 007. **신규 `tools/run_v93_group1_test.py`** — 그룹1 전용(정적 실측 + 4명 착석/타이핑 순환/걷기 투어 + 라이브 자산 HTTP).

## 4. 배포

- 캐시 빌드 **`8afd575dfb` · 106 files** (`sw.js` BUILD == `data/v9/cache-manifest.json`).
- 커밋 `ddb46dc` → `origin/rebuild/v9.0`·`origin/main` 푸시 → GitHub Pages 반영 확인(`sw.js`·매니페스트 빌드 8afd575dfb·106 files,
  `actorsVersion v9-actors-010`·`catalogVersion v9-catalog-007`, 그룹 18개 PNG HTTP 200·10KB+).

## 5. 검증 결과 (로컬 · 라이브, 데스크톱 1280×1000 · 모바일 390×844 DPR2)

| 스크립트 | 로컬 | 라이브 |
|---|---|---|
| **`run_v93_group1_test.py` (신규)** | **29/29** | **31/31** |
| `run_chair_layer_test.py` | 32/32 | 32/32 |
| `run_hud_footer_test.py` | 44/44 | 47/47 |
| `run_pickle_sit_stroll_test.py` | 37/37 | 40/40 |
| `run_pickle_sit_typing_test.py` | 30/30 | 30/30 |
| `run_v93_pickle_test.py` | 30/30 | 36/36 |

그룹1 테스트가 확인한 실제 동작(로컬·라이브 동일):
- 8인 자동 착석 후 **pickle·gpt·gemini·claude 4명 seatChecks 전원 pass** — `chairCoverPx 0` · `footExposurePx 0` · `floatingPx 0` · `orderOK` · `cycles 0` · `sitSinkPx 23.4` · `pose sit` · `frames 4` · `fps 5`.
- 프레임 표: 4명 각각 walk 4방향×4프레임(16) + sit 4프레임(4), src·frame·fps 모두 일치.
- 실시간(비-frozen) sit 순환: 4명 각 2.4초 관찰에서 `0→1→2→3` 반복(13회 변경), `frame == floor(clock×5)%4` **불일치 0**.
- 실제 경로 걷기 투어: gpt〈NW144/SW26/NE27/SE107〉· gemini〈NW220/SW39/NE27/SE185〉· claude〈NW129/NE124/SE143/SW105〉 — 3명 모두 4방향 facing 관찰·frame/src 불일치 0·seat/leave pass.
- 재착석 8/8, 콘솔 0 · 페이지 오류 0 · 요청 실패 0 · HTTP 4xx/5xx 0.
- 참고: 라이브 스크린샷의 피클 `오류` 배지는 GitHub Pages 에 `api/refresh` 백엔드가 없어 생기는 기존 `sync-fail` 신호(직전 라운드와 동일, 이번 변경과 무관).

## 6. 증거 (`qa/evidence/`)

- 결과 JSON: `v93-group1-test-results.json`(로컬) · `v93-group1-live-check.json`(라이브), 위 5종 테스트의 `*-test-results.json` / `*-live-check.json` 갱신.
- 그룹1 핵심 스크린샷(라이브): `v93-group1-live-desktop-page-seated.png` · `v93-group1-live-mobile-page-seated.png` ·
  `v93-group1-live-{desktop|mobile}-{pickle,gpt,gemini,claude}-sit.png` (착석 클로즈업) ·
  `v93-group1-live-{desktop}-{gpt,gemini,claude}-sit-f0..f3.png` (타이핑 4프레임 스틸) · `v93-group1-live-desktop.png`(착석 8) · `-canvas.png`;
  로컬 대응본은 같은 이름의 `v93-group1-local-…`.
- 기존 테스트 증거 갱신: `chair-layer-*`(ai-desks-2x·meeting-zoom·extras-pantry 등) · `pickle-stroll-*` · `pickle-sit-typing-*` · `hud-footer-*` · `v93-pickle-*`.

## 7. 다음 라운드(2그룹) 준비 상태

- 같은 스레드·같은 프롬프트 순서(`work/v90/actors-v93/<id>/prompts/`)로 **윤찌(boss)·은진(wife)·그록(grok)·뮤즈(muse)** 를 한 명씩 생성하면 된다.
  차이점: 이 4명은 "원본 외형 그대로"가 아니라 **치이카와풍 3D 통일(그룹1과 같은 말랑한 광택 질감)** 로 새로 뽑는다.
- 정규화는 `work/v90/actors-v93/normalize_v93.py` 그대로(idle 206px · walk 4방향 · sit은 머리 폭=idle) → `assets/v9/actors/<id>/` 교체 → `actors.json` 그룹2 항목 갱신 → `actorsVersion v9-actors-011` →
  테스트 버전 문자열·`EXPECT_FILES`(그룹2 18파일 추가로 106→124, 옛 `walk.png` 4개 삭제 시 124−0=124, 실제 삭제분 확인) 갱신 → `build_cache_manifest.py` → `sw.js` BUILD → 커밋·푸시 → 라이브 테스트.
- 그룹2 적용 후 `run_chair_layer_test.py` 의 `OTHER_ACTORS` 와 `run_v93_pickle_test.py` 의 others 검사는 전원 v93(4방향·4프레임 sit) 기준으로 다시 정리한다.
  스툴 좌면 보정(23.4)은 이미 되어 있어 탕비실 스툴에서도 v93 sit 이 그대로 통과한다.

# MY AI OFFICE v9.0 — 피클 `sit` 타이핑 4프레임 교체 + 착석 크기 일치 (2026-12-20 4차)

사용자 실기기 확인 뒤 요청(12:37):

> "착석 모션에서는 테블릿 지우고 타이핑하는 모션으로 전처럼 했으면 좋겠어 그리고 착석 시 케릭터가 작아지는 현상이있는데 그 부분 지피티랑 이야기해서 수정해줘"

ChatGPT 스레드(`에셋 제작 규격 합의`, https://chatgpt.com/c/6b268ce9-af98-83ec-9d01-0c2586ec3f95)와 협의해
v93 피클의 `sit` 에셋을 **태블릿 없는 타이핑 4프레임 시트**로 새로 받아 적용하고,
**앉으면 작아 보이던 원인(스프라이트 머리 폭 114px = IDLE 155px의 74%)** 을 실측으로 고쳤다.
(`archive/v8.4`, `archive/v9.1` 브랜치·태그는 건드리지 않음 · `rebuild/v9.0` 과 `main` 만 갱신)

---

## 1. 원인 실측

### 1-1. 스프라이트 실측 (256×256 셀 기준 · 알파 > 10)

| 스프라이트 | 알파 bbox | 실루엣 | 최대 행 폭(머리) | 머리 / IDLE |
|---|---|---|---|---|
| `pickle/idle.png` | (49,40)–(206,245) | 158×206 | **155** | 100% |
| `pickle/walk_sw.png` f0 | (56,40)–(198,245) | 143×206 | 143 | 92% |
| **`pickle/sit.png` 이전(v1)** | (70,26)–(185,191) | 116×166 | **114** | **74%** |
| `pickle/sit.png` 새(v2) | (50,23)–(204,249) | **155×227** | **155** | **100%** |
| 다른 7명 `sit.png` | 150~166 × 159~175 | | 147~166 | 96~100% |
| 구 v9.1 `pickle/sit.png`(구 디자인) | (53,7)–(202,189) | 150×183 | 138 | (구 idle 156 → 88%) |
| v8.4 `chars/pickle-work45.webp` f0(옛 타이핑) | (56,39)–(198,242) | 143×204 | 143 | (서기 기준 100%) |

**진단**
- ① **sit.png 자체가 작게 정규화됨**: v93 `sit` 원본을 `normalize_actor.py` 로 **높이 166px** 기준으로 맞추면서
  가로·머리 폭이 함께 줄었다(158→116, 머리 155→**114** = IDLE의 74%). 다른 7명의 `sit` 은 머리 폭이 `idle` 과 같은
  147~166px인데 피클만 114px이라 같은 책상 옆에서 혼자 작아 보였다.
- ② **anchor [128,130] 의 가림**: `drawRect.y = contact.y − anchor.y×0.39` — 190→130 하향으로 스프라이트가 23.4px 아래로
  내려가 몸통 아래가 책상 뒤로 더 들어갔다(머리 위쪽 246.5 → 268.0). 작은 스프라이트 + 더 낮은 위치가 겹쳐 축소가 더 커 보였다.
- ③ **엔진**: `engine/renderer.js` 는 `walk` 만 다중 프레임(`floor(walkTime×fps)%frames`)을 지원하고
  `sit` 은 `frame: 0` 고정이었다 → 옛 v8.4 `work45`(45° 착석 타이핑 4프레임) 같은 타이핑 **모션**이 불가능했다.

### 1-2. 옛 타이핑 모션 확인
- `archive/v8.4:chars/pickle-work45.webp` = 1024×256(4프레임). 앉아서 양손을 앞(무릎 앞 보이지 않는 키보드)으로 뻗어
  번갈아 타이핑하는 치비 피클 (같은 v93 계열 디자인, 4프레임 높이 204→201→196→192 의 미세한 상하 움직임).
- v8.4 시대의 45° "타이핑 스프라이트" 스레드에서 만든 8인 시트와 같은 규칙(4프레임, 번갈아 손 움직임).
- 이번 요청의 "전처럼" = 이 4프레임 타이핑 모션(태블릿 없음)으로 해석.

---

## 2. ChatGPT(지피티) 협의 — 새 SIT 타이핑 4프레임 시트

12:39 스레드에 **첨부 2장**과 함께 재요청 보냄:
- `size_gap_idle_vs_sit.png` — 같은 256 셀에 나란히 놓은 현재 IDLE(158×206, 머리 155) vs 현재 SIT(116×166, 머리 114 = 74%) 실측 비교
- `pose_ref_v84_work45_f0.png` — 옛 v8.4 타이핑 자세 1프레임(자세 참고용)

전달 요구사항:
- **머리 폭을 IDLE과 같은 약 150~155px** 로 키울 것 · 실루엣 가로 150~158 × 세로 180~190 · 아래 기준선 y≈190 · 중심 x=128
- **태블릿 완전히 제거**, 양손을 앞(왼쪽 아래 = 보이지 않는 책상 키보드)으로 뻗어 번갈아 타이핑 · 사원증·새싹 귀·얼굴·질감은 IDLE 그대로
- 가로 1줄 4칸(각 256×256, 전체 1024×256 비율) **투명 배경 PNG**, 칸마다 크기·기준선 동일, 의자·책상·그림자·글자 금지

지피티 결과(오후 12:40 생성·다운로드):
- `downloads/귀여운 새싹 마스코트 타이핑 스프라이트.png` (1,343,974 bytes)
- 2172×724 · RGBA 투명 배경(알파 47% 투명) · 4프레임(열 runs `68–491 / 611–1034 / 1155–1577 / 1698–2121`, 간격 120~121)
- 각 프레임 423×619 (상단 y=49·하단 y=667 모두 동일), 머리 423px, 태블릿 없음 · 두 손 앞으로 · 사원증 보임

---

## 3. 정규화 · 에셋 반영

`work/v90/actors-v93/pickle/raw/sit_typing_gpt_v2.png` (원본) → `normalize_v2.py` (공통 배율 0.3667 = 227/619, 프리멀티플라이드 LANCZOS):
- `work/v90/actors-v93/pickle/normalized/sit_typing_v2.png` → `assets/v9/actors/pickle/sit.png` (**1024×256 · 4프레임**)

| 항목 | 값 |
|---|---|
| 셀 | 256×256 × 4프레임 (1024×256) |
| 프레임 bbox (4칸 모두 동일) | (50,23)–(204,249) |
| 실루엣 | **155×227** |
| 머리(최대 행) 폭 | **155** (= IDLE 155, 비율 **1.00**) |
| 아래 기준선 | y=250 (셀 하단 여백 6px) |
| 프레임 내용 | 같은 자세에서 두 손 번갈아 살짝 올라갔다 내려오는 타이핑 + 미세한 머리 끄덕임 |

### `data/v9/actors.json` — pickle `poses.sit.SW`

| 필드 | 이전(v1) | 새(v2) |
|---|---|---|
| `src` | `assets/v9/actors/pickle/sit.png` | 동일 (파일을 4프레임 시트로 교체) |
| `frames` / `fps` | 1 / 0 | **4 / 5** |
| `anchor` | [128, 130] | **[128, 190]** (다른 7명과 동일) |
| `headAnchor` | [128, 28] | **[128, 25]** (= bbox top+2) |
| `actorsVersion` | v9-actors-008 | **v9-actors-009** |

- 나머지 7명 `sit` anchor [128,190]·에셋 불변. 피클 `idle`·`walk` 4방향 불변.
- `v93.bbox.sit` → [50,23,204,249], `v93.sitTypingV2`(출처·정규화·배율) 기록 추가.

### 앵커 [128,190] 근거 (ai_desk_1:seat_1 · contact 308.53 · logical px)

| 요소 | 이전(v1, anchor 130) | 새(v2, anchor 190) |
|---|---|---|
| 스프라이트 상단 | 267.97 | **243.40** (다른 7명 246.5 수준 · contact −65.1px) |
| 스프라이트 하단 | 332.71 | **331.93** (= contact +23.4 · chair-seat 330~347 안) |
| 좌석 바닥선 (`screenGround.y`) | 338.32 | 338.32 (하단이 그 위 → 발 노출 0) |
| `sitSinkPx` (좌석 안으로 들어간 몫) | 24.18 | **23.40** |

→ 새 스프라이트 하단을 이전에 사용자가 승인한 v1 하단(332.71)과 같은 자리에 두어(anchor 190), 책상 위로
얼굴·사원증·양손이 올라오고 아랫부분만 chair-seat/책상 뒤로 들어가게 했다. 머리 폭은 IDLE과 같은 155px(화면 60.5px)로
다른 AI 캐릭터(147~166px→57~65px)와 나란히 놓아도 축소가 사라진다.
`126~194` 후보를 로컬 합성(`work/v90/tmp/typing-fix/vsheet.png`·`ai_desks_preview.py`)으로 비교해 선택.

---

## 4. 엔진 — `sit` 다중 프레임 지원 (`engine/renderer.js`)

```js
// (2026-12-20) sit 다중 프레임: 피클 타이핑 4프레임처럼 frames>1·fps>0 이면
//   state.clock 기준으로 프레임을 순환한다 (frozen 이면 clock 이 멈춰 정지).
const sitFrame = (pose.frames > 1 && pose.fps > 0)
  ? (Math.floor((state.clock || 0) * pose.fps) % pose.frames)
  : 0;
...
const fb = this.getFrameBounds(pose.src, sitFrame);
...
units.push({ ..., poseId: 'sit', pose, frame: sitFrame, ... });
```

- `_tick()` 이 `state.clock` 을 누적하고 매 rAF 마다 `renderer.draw(state)` 하므로 자동으로 5fps 순환 (프레임당 0.2초, 4프레임 주기 0.8초).
- `frozen`(테스트 스텝·스틸 컷) 이면 `state.clock` 이 멈춰 정지. `state.clock` 이 없는 호출은 0 → frame 0.
- 다른 7명 `sit` 은 `frames: 1` 이라 항상 frame 0 (기존 동작 그대로). `sitSinkPx` 는 `getFrameBounds(src, 0)` 기준 — 4칸 bbox 가 같아 값 동일.
- `app/office.js`·`engine/seat.js` 는 수정 없음 (drawUnit 이 `u.frame` 을 이미 사용).

---

## 5. 서비스워커 · 캐시 빌드

- `tools/build_cache_manifest.py` → `data/v9/cache-manifest.json` **build `e57e2d8b45` · 97 files** (파일 추가·삭제 없음)
- `sw.js` `const BUILD = 'e57e2d8b45'` (매니페스트 build 와 일치)

## 6. 검증 스크립트 갱신 + 신규 추가

- `tools/run_v93_pickle_test.py` — actorsVersion `v9-actors-009`, sit.png 1024×256, sit unit `frames==4`·`fps==5`·`0≤frame<4`
- `tools/run_pickle_sit_stroll_test.py` · `tools/run_hud_footer_test.py` — anchor `[128,190]` · `sitSinkPx 23.4` · `v9-actors-009`
- **`tools/run_pickle_sit_typing_test.py` (신규)** — 피클 sit 타이핑 4프레임 전용
  - 정적: actorsVersion·8인 anchor 190·pickle sit frames4/fps5/anchor/headAnchor·sit.png 1024×256·4칸 bbox 동일·
    머리 폭 == idle 155px(=1.00)·BUILD==manifest·renderer `sitFrame` 지원
  - 실시간: 8인 착석 · seatChecks(pickle) pass(부양 0·발 노출 0·orderOK·sitSinkPx 23.4) · 8인 모두 pass ·
    frame 0~3 고정 스틸(`poseAtFrame`) · **비-frozen 실시간 2.4초 관찰**(frame == floor(clock×5)%4, 0→1→2→3 순환, 불일치 0) ·
    콘솔·페이지 오류·요청 실패·HTTP 4xx/5xx 0

## 7. 검증 결과

| 항목 | 로컬 | 라이브 (GitHub Pages) |
|---|---|---|
| `run_v93_pickle_test.py` | **28 / 28** (`ok: true`) | **34 / 34** (`ok: true`) |
| `run_pickle_sit_stroll_test.py` | **37 / 37** (`ok: true`) | **40 / 40** (`ok: true`) |
| `run_hud_footer_test.py` | **44 / 44** (`ok: true`) | **47 / 47** (`ok: true`) |
| **`run_pickle_sit_typing_test.py`** | **30 / 30** (`ok: true`) | **30 / 30** (`ok: true`) |
| 정적 | actorsVersion `v9-actors-009` · 8인 anchor `[128,190]` · pickle sit 4프레임/5fps/headAnchor 25 · BUILD==manifest `e57e2d8b45` · 97 files | 라이브 `sw.js`/매니페스트 `e57e2d8b45` · `actors.json` `v9-actors-009` · sit 4프레임·anchor `[128,190]` |
| 사이트 실측 | sit.png 1024×256 · 4칸 bbox `(50,23)-(204,249)` 동일 · 실루엣 155×227 · **머리 폭 155 = IDLE 155 (1.00)** | sit.png HTTP 200 · 212,086 bytes |
| 좌석 검사 8인 | 8/8 pass · 피클 `sitSinkPx 23.4` · 부양 0 · 발 노출 0 · orderOK · cycles 0 · 중복 0 | 동일 (데스크톱 1280×1000 · 모바일 390×844 DPR2) |
| **타이핑 모션 실시간** | 프레임 0→1→2→3 순환 · 2.41초에 13회 변경 · `frame == floor(clock×5)%4` 불일치 0 · 관찰 후 seatChecks pass | 동일 (데스크톱·모바일 둘 다 `[0,1,2,3]` 반복·불일치 0) |
| 걷기 4방향·산책·HUD | 기존 검증 전부 통과 (회귀 없음) | 동일 |
| 오류 | 콘솔 0 · 페이지 오류 0 · 요청 실패 0 · HTTP 4xx/5xx 0 | 동일 (데스크톱·모바일) |

결과 JSON: `qa/evidence/pickle-sit-typing-test-results.json` · `pickle-sit-typing-live-check.json`
(같은 실행에서 `v93-pickle-*`, `pickle-stroll-*`, `hud-footer-*` JSON·스크린샷도 새 빌드로 갱신)

### 스크린샷 (`qa/evidence/`, `{mode}` = local | live)

- `pickle-sit-typing-{mode}-{desktop|mobile}-pickle-sit.png` — 피클 sit 클로즈업(3배) · 태블릿 없음 · 양손 책상 타이핑 · 머리 크기 정상
- `pickle-sit-typing-{mode}-{desktop|mobile}-pickle-sit-f0..f3.png` — 프레임 0~3 고정 스틸(손 위치 변화 확인)
- `pickle-sit-typing-{mode}-{desktop|mobile}-ai-desks-2x.png` — AI 6인(GPT·제미나이·클로드·그록·뮤즈 + 피클) 착석 비교(2배)
- `pickle-sit-typing-{mode}-{desktop|mobile}-page-seated.png` · `-canvas-seated.png` — 전체 화면 · 캔버스 1200×800 원본
- 기존 `hud-footer-*`, `pickle-stroll-*`, `v93-pickle-*` 스크린샷도 새 피클 sit 로 갱신

## 8. 배포 · 라이브 확인

- 커밋 `bcc9e4f fix(v9.0): 피클 sit 타이핑 4프레임 시트(태블릿 제거·머리 폭 IDLE 일치 155px·anchor 190, fps 5) + sit 다중 프레임 렌더 지원 + 캐시 빌드 e57e2d8b45`
- 푸시: `origin/rebuild/v9.0` · `origin/main` 동일 커밋 · `archive/v8.4` · `archive/v9.1` 무변경
- GitHub Pages(`https://yoonzzi-hi.github.io/my-ai-office/`): 라이브 `sw.js` BUILD **`e57e2d8b45`** == `cache-manifest.json` (97 files) ·
  `data/v9/actors.json` `actorsVersion` **`v9-actors-009`** · pickle sit `frames 4` · `anchor [128,190]`
- 라이브 검증: `run_pickle_sit_typing_test.py --live` **30 / 30** · `run_v93_pickle_test.py --live` **34 / 34** ·
  `run_hud_footer_test.py --live` **47 / 47** · `run_pickle_sit_stroll_test.py --live` **40 / 40**
- 라이브 스크린샷에서 피클 상태 배지가 `오류`로 보이는 것은 이번 에셋 변경과 무관한 기존 동작 —
  GitHub Pages 정적 호스팅에는 `api/refresh`(업무대장 백엔드)가 없어 새 브라우저 컨텍스트에서 `sync-fail` 신호가 가는 것(이전 라운드 라이브 증거와 동일).

### 실기기(안드로이드) 확인 대기

자동 라이브 검증(데스크톱 1280×1000 · 모바일 390×844 DPR2)은 모두 통과했지만, 최종 판정은 사용자 실기기 캡처 기준이므로
**실기기에서 피클의 타이핑 모션과 착석 크기가 확인되기 전까지는 '수정 배포 및 실기기 검증 대기'** 상태로 둔다.

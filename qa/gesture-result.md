# [MY AI OFFICE v9.0 — 무대 터치 줌 · 드래그 팬 · 두 번 탭 리셋 구현·검증]

- 작성일(KST): 2026-12-17
- 담당: 피클 (구현 + headless 검증 + 배포)
- 브랜치/커밋: `rebuild/v9.0` → `main` (fast-forward)
- 배포 경로: GitHub Pages `https://yoonzzi-hi.github.io/my-ai-office/`
- 캐시명: `my-ai-office-pwa-v9-0539a53039` (`data/v9/cache-manifest.json` 51파일 · `sw.js` BUILD 동기화)
- 검증 환경: headless Chromium(Playwright, Linux, software GL) · desktop 1280×1000 DPR1 · mobile 390×844 DPR2(`is_mobile`, `has_touch`, CDP 실제 터치)
- 실행 스크립트: `tools/run_gesture_test.py` (신규) · 원본 `qa/gesture-test-results.json`
- 실기기: **검증 대기** (Android 실기기 핀치 감도·관성·발열은 D6에서 확인)

---

## 0. 판정 요약

**구현·자동검증 GO.** 한 손가락 팬 · 두 손가락 핀치(1.0~2.4배) · 두 번 탭 리셋 · `+/-` 버튼 연동 · pan 클램핑 · 탭 충돌 방지가 데스크톱·모바일 양쪽에서 통과했고, 확대·이동 후에도 캐릭터 탭이 정확히 맞았다. 기존 UI 기능(B안 탭·시트·상세·수다·몰입모드)과 8인 착석·이탈 16/16 회귀도 그대로다. 콘솔·페이지 오류 0건.

| 항목 | 결과 |
|---|---|
| 한 손가락 드래그 팬 (zoom>1, 모바일 크롭 상태 포함) | **완료** (최대 이동 189px, 무대 밖 여백 0) |
| 두 손가락 핀치 1.0~2.4배 · 중심점 고정 | **완료** (1 → 2.4 → 1, 양쪽 covers true) |
| 두 번 탭 리셋 (zoom 1 · pan 0 · 중앙 정렬) | **완료** (양쪽 통과, 모바일은 크롭 중앙 복귀) |
| `+ / -` 버튼이 같은 zoom·pan 상태 공유 | **완료** (버튼 3회 → 1.6배, 드래그 pan이 그대로 유지) |
| pan 클램핑 — 빈 여백(검정·베이지 띠) 0 | **완료** (경계까지 끌어도 `covers=true`) |
| 드래그/핀치 뒤 캐릭터 탭 오선택 방지 (6px 임계값) | **완료** (캐릭터를 60px 끌어도 상세 시트 0회) |
| 확대·이동 후 `pointerToLogical` → `hitTest` 정확도 | **완료** (2.4배에서도 탭한 캐릭터가 선택됨) |
| CSS `touch-action` (무대 none / 드로어 스크롤 유지) | **완료** (stage·canvas = `none`, 페이지 세로 스크롤 0) |
| 기존 기능 회귀 (8인 착석·이탈 2사이클, 격자 왕복) | **완료** (16/16, 오차 0) |
| 실기기 핀치 감도·관성·발열 | **검증 대기 (D6)** |

---

## 1. 구현

### 1.1 변환 모델 (`app/office.js`)
`#office-inner` 하나에 `translate3d(pan) scale(zoom)`을 적용한다. `transform-origin`은 캔버스 중앙(50% 50%)이므로 translate는 스케일이 적용된 뒤의 화면 px이고, 팬은 무대 좌표에서 그대로 더하고 빼면 된다.

- 상태: `zoom`(1~2.4) · `pan{x,y}` · `_userMoved`
- `setZoom(z, anchor)`: 앵커(핀치 중심점·버튼은 무대 중앙) 아래의 그림이 제자리에 남도록 `pan' = a − c − k(a − c − pan)` 로 보정
- `panBy(dx, dy)` / `resetView()` / `zoomState()`(검증·디버그용 상태 노출)
- `layout()` 끝에서 `applyStage()` 호출 — 회전·몰입모드·창 크기 변경 시 한계를 다시 계산

### 1.2 pan 클램핑 (빈 여백 0)
확대된 그림은 `c ± w·z/2` 를 차지하므로 허용 범위를

```
xMin = stage.right − c.x − w·z/2 ,  xMax = stage.left − c.x + w·z/2
yMin = stage.bottom − c.y − h·z/2 ,  yMax = stage.top − c.y + h·z/2
```

로 두고 매 이동마다 자른다. 그림이 무대보다 작은 축(데스크톱 레터박스)은 범위가 뒤집히므로 0(중앙)으로 고정한다. 모바일 세로처럼 캔버스가 무대 높이와 같은 경우 남아 있던 8px 여백도 이 클램프가 없앤다(초기 pan `y=-7.9px`).

### 1.3 제스처 (`_bindStageGestures`)
- **pointer 이벤트**로 통일(마우스·터치·펜). 무대에 `setPointerCapture`를 걸어 손가락이 무대를 벗어나도 이어서 따라간다.
- 한 손가락: 시작점에서 **6px** 이상 움직이면 팬, 그 전에는 탭 후보. 드래그 중에는 `.is-gesture` 클래스로 CSS 전환을 끈다.
- 두 손가락: `d/d0` 비율로 줌, 시작 중심점 아래의 그림을 현재 중심점으로 끌어온다(핀치 중심 보정). 한 손가락이 먼저 떨어지면 남은 손가락으로 팬 계속.
- **두 번 탭**: 340ms·32px 이내 두 번째 탭이면 `resetView()`. 확대·이동 상태에서는 첫 탭 선택을 270ms 미뤄 두 번째 탭을 기다리고(그래야 상세 시트가 먼저 열리지 않는다), 확대 전에는 지연 없이 즉시 선택한다(기존 체감 유지).
- 탭 선택은 `pointerup` 좌표로 `pointerToLogical(ev, canvas)` → `renderer.hitTest`. `getBoundingClientRect()`가 변환을 반영하므로 2.4배·팬 상태에서도 캐릭터 좌표가 맞는다.
- 기존 `click` 리스너는 제거(드래그 뒤 click이 상세 시트를 여는 충돌 원인).

### 1.4 CSS (`index.html`)
- `.office-stage`: `touch-action:none; overscroll-behavior:contain` + 텍스트 선택·콜아웃 차단
- `#office-canvas`: `touch-action:manipulation` → `none`
- `.office-inner.is-gesture{transition:none}` (핀치 중 손가락 지연 제거)
- 드로어(`.drawer`) 스크롤은 손대지 않아 그대로 동작

### 1.5 `+ / -` 버튼
`this.zoom`을 직접 만지던 코드를 `setZoom()`/`resetView()`로 바꿔 제스처와 같은 상태를 쓴다. 1.0에서 `-`를 누르면 중앙 정렬로 리셋, 상한 2.4.

---

## 2. 검증 결과 (`qa/gesture-test-results.json`)

| 검사 | desktop 1280×1000 | mobile 390×844 DPR2 |
|---|---|---|
| 부팅 8인 렌더·착석 | 8 / 8 | 8 / 8 |
| 초기 zoom / pan / covers | 1 / (0, 0) / true | 1 / (0, −7.9) / true |
| `+` 3회 → zoom | 1.6 (pan 0) | 1.6 (pan 0, −12.6) |
| 확대 후 캐릭터 탭 | pickle 선택 ✅ | pickle 선택 ✅ |
| 드래그 팬 이동량 | 95.25px | 189.0px |
| 경계까지 끌기 (클램프) | pan (−34, −146.24) = 한계, covers true | pan (−235.4, −115.8) = 한계, covers true |
| 캐릭터 위에서 드래그 → 선택 | 없음 ✅ | 없음 ✅ |
| 두 번 탭 리셋 | zoom 1 · pan (0,0) · covers true ✅ | zoom 1 · pan (0,−7.9) · covers true ✅ |
| 핀치 | — (터치 컨텍스트 아님) | 1 → **2.4** → 1, 양쪽 covers true ✅ |
| 핀치 후 캐릭터 탭 | — | claude 선택 ✅ |
| 8인 착석·이탈 2사이클 | 16/16 | 16/16 |
| 콘솔 / 페이지 / 요청 오류 | 0 / 0 / 0 | 0 / 0 / 0 |
| `touch-action` (stage / canvas) | none / none | none / none |
| 문서 가로 넘침 / 세로 스크롤 | 0 / 0 | 0 / 0 |

증거(스크린샷): `qa/evidence/gesture-{desktop,mobile}-00~09*.png` — 초기 · 버튼 확대 · 확대 상태 캐릭터 탭 · 팬 · 경계 클램프 · 리셋 · 핀치 아웃/인 · 1.4배 전체 화면 · 최종.

## 3. 회귀

- `tools/run_ui_b_test.py` 재실행: 타이포 4단계(11/13/14/18)·Pretendard 1종, 글자 넘침 0, 탭 4종·시트·필터·담당·상세 시트·피클 카드·수다·몰입모드 모두 통과, 8인 착석 16/16, 오류 0. (스크린샷 `qa/evidence/ui-b-*` 갱신됨)
- `tools/run_d5_test.py`는 **UI 회귀 구간에서 중단**된다 — 원인은 이번 변경이 아니라 B안 UI 개편(`f6503aa`)으로 선택자 이름이 바뀐 탓이다(`.seg[data-seg=…]` → `.segbar[data-seg=…]`, `button[data-v]` → 실제 DOM과 불일치). 엔진·좌석·격자 검증은 `run_gesture_test.py`의 `seatRegression`(16/16, 격자 왕복 324/324, 오차 0)으로 대체 확인했다. D5 하네스 갱신은 별도 작업으로 남긴다.

## 4. 남은 것 / 다음 단계

1. **Android 실기기 확인** — 핀치 감도(2.4배 상한이 충분한지), 더블탭 인식 시간, 팬 관성(현재 없음), 몰입모드 가로에서의 팬 범위. headless 수치로는 대체할 수 없다.
2. **관성 스크롤(플링)** 미구현 — 필요하면 다음 라운드에서 `panBy`에 속도 감쇠를 붙이면 된다.
3. **D5 하네스 선택자 갱신**(`.segbar`) — 다음 D5 재검증 때 함께 고친다.
4. D5에서 남긴 P2·결정 3건(선택 표시·모바일 pill·배지 폴백)은 그대로 대기.

---

# [후속 수정] 2026-12-17 밤 — 모바일 상하(세로) 드래그 팬

- 실기기 피드백: `"드래그 좌우 줌인 줌아웃 모두 가능해, 드래그 상하는 안되는데 그부분도 추가해둬"`
- 대상: `app/office.js` · `index.html` · `tools/run_gesture_test.py`
- 판정: **완료** — 모바일 390×844 zoom=1 에서 세로 이동 **0.2px → 116.2px**, 보이는 창 빈 여백 0, 콘솔 오류 0

## 5. 원인 (실측)

모바일(390×844) B안 레이아웃에서 무대와 그림, 덮는 띠의 실측값:

| 요소 | 값 |
|---|---|
| 무대 `#office-stage` | 390 × **358.8** px (상단 0, `#panel-dash` 46%) |
| 그림 `#office-inner` | **538 × 359** px (`layout()` tall 분기: 세로를 꽉 채우고 좌우 74px 크롭) |
| 상단 유리 HUD (`#topbar`) | 화면 0 ~ **98** px 를 덮음 (hudbar 40 + 리소스 칩 34 + 여백) |
| 업무 보드 드로어 (`.drawer`) | **340.8** px 부터 (`margin-top:-18px` 로 무대 아래 18px까지 덮음) |
| → 실제로 보이는 창 | 98 ~ 340.8 px = **242.8px** |

종전 `_panLimits()` 는 **무대 사각형 전체**를 덮는 한계만 계산했다.
그림 높이(359) ≈ 무대 높이(358.8) 이므로 세로 한계는 `yMin −8.1 / yMax −7.9` → **이동 가능 폭 0.2px**. 좌우는 538 ≫ 390 이라 ±74px 가 남아 정상 동작했다. 즉 이벤트가 아니라 **클램프 계산이 원인**이었고, 동시에 HUD 가 덮는 98px(무대의 27%)는 처음부터 끝까지 볼 방법이 없었다.

CSS·이벤트 쪽은 문제가 없었다 — `stage`/`canvas` 모두 `touch-action:none`, `overscroll-behavior:contain`, 문서 스크롤 0(390×844, docH=vh)로 세로 스와이프가 브라우저 스크롤·당겨서 새로고침에 먹히지 않는다. 다만 체인 방지를 위해 `html,body{overscroll-behavior-y:none}` 을 추가했다.

## 6. 수정

1. **`_visibleRect()` (신규)** — 무대에서 HUD 가 덮는 위쪽 띠와 드로어가 덮는 아래쪽 띠를 뺀, 사용자가 실제로 보는 창을 계산한다(몰입모드·가로 화면처럼 창이 40px 미만이면 무대 전체로 폴백).
2. **`_panLimits(z, base)`** — `base` 가 아니면 위 가시 창을 기준으로 한계를 잡는다. 즉 그림 끝이 **HUD 아래(=98px)** 까지, **드로어 경계(=340.8px)** 까지 움직일 수 있다. `base=true` 는 무대 전체를 덮는 종전 한계(처음 자리 계산용).
3. **`homeView()` (신규) / `resetView()`** — 처음 자리는 `base` 한계로 잡아 그림이 무대를 빈틈없이 덮게 앉힌다(모바일 pan.y −7.9 유지). 창 크기가 바뀌어도 사용자가 옮긴 상태면 그 자리를 유지하고 한계 안으로만 당긴다.
4. **여백 메움 띠 `#office-bleed-top/.bot`** — 그림이 HUD·드로어 뒤로 비켜난 만큼 그 자리를 **캔버스 가장자리 줄의 평균색**(`_sampleStageFill()`, 144,150,164)으로 채운다. 폭은 그림 폭과 같게 맞추고, 같은 시간대 틴트(`--tod-tint`)를 덮어 밤·비에서도 이어져 보인다. 그림 자체는 한 번도 비지 않으므로 **보이는 창의 빈 여백은 0**.
5. 탭 판정(6px 임계값)·두 번 탭 리셋·핀치·`+/-` 버튼은 종전 로직 그대로 위 상태를 공유한다.

## 7. 검증 (`tools/run_gesture_test.py` 확장 → `qa/gesture-test-results.json`)

| 검사 | desktop 1280×1000 | mobile 390×844 DPR2 |
|---|---|---|
| 가시 창 (`visible`) | 98 ~ 468.7 = 370.7px | 98 ~ 340.8 = **242.8px** |
| 세로 한계 (전 → 후) | yMin −0.14 · yMax 0.14 → **−18.14 · +98.14** | yMin −8.1 · yMax −7.9 → **−26.1 · +90.1** |
| zoom=1 아래로 드래그 | 98.14px 이동, 그림 위끝 98 = 가시 창 위끝 | **98.0px 이동**, 그림 위끝 98 |
| zoom=1 위로 드래그 | 18.14px 이동 (드로어 경계까지) | 18.2px 이동 |
| 빈 여백 (가시 창 15점 elementFromPoint) | 전부 캔버스 ✅ | 전부 캔버스 ✅ |
| 메움 띠 실제 픽셀 (스크린샷) | (79,81,90)·(78,79,88)·(79,79,89) 베이지 아님 ✅ | (78,79,89)·(77,79,88)·(77,79,88) ✅ |
| 세로로 옮긴 뒤 캐릭터 탭 | pickle 선택 ✅ | pickle 선택 ✅ |
| 두 번 탭 리셋 | zoom1 · pan(0,0) · covers ✅ | zoom1 · pan(0,−7.9) · 메움 띠 0 ✅ |
| zoom=2 세로 드래그 | 117 / −117px, 가시 창 유지 ✅ | 117 / −117px, 가시 창 유지 ✅ |
| 세로 드래그가 탭으로 새지 않음 | 선택 없음 ✅ | 선택 없음 ✅ |
| 8인 착석·이탈 2사이클 · 오류 | 16/16 · 0/0/0 | 16/16 · 0/0/0 |

화면 크기별 세로 이동 폭(zoom=1, 드래그 끝까지): 390×844 **116.2px**, 412×915 115.5px, 360×640 91px, 844×390(가로) 116px, 1280×1000 116.3px.

증거: `qa/evidence/gesture-{desktop,mobile}-10-vdrag-down.png` · `-11-vdrag-up.png` · `-12-zoom2-vdrag.png`.

## 7-1. 라이브(GitHub Pages) 확인 — 빌드 `087bbaf921`

`tools/live_gesture_check.py` 확장 실행 (`qa/gesture-live-results.json`). 새 빌드가 실제로 내려오고(`build match: True`), 라이브에서도 같은 수치가 나왔다.

| | desktop 1280×1000 | mobile 390×844 DPR2 (CDP 실제 터치) |
|---|---|---|
| build | 087bbaf921 ✅ | 087bbaf921 ✅ |
| 세로 한계 | −18.14 ~ +98.14 | −26.1 ~ +90.1 |
| 아래로 드래그 | pan.y 0 → 98.14 (그림 위끝 98) | pan.y −7.9 → **90.1** (그림 위끝 98) |
| 위로 드래그 | 98.14 → −18.14 | 90.1 → **−26.1** (총 116px) |
| 보이는 창 덮임 | true | true |
| 콘솔·페이지·요청 오류 | 0 / 0 / 0 | 0 / 0 / 0 |

라이브 스크린샷: `qa/evidence/gesture-live-{desktop,mobile}-06-vdrag-down.png`, `-07-vdrag-up.png`.

### 배포
- 커밋 `9ca6c18` (`rebuild/v9.0` · `main` 동일) — `archive/v8.4`(`420b263`)·태그 `v8.4` 무변경
- 캐시: `my-ai-office-pwa-v9-087bbaf921` (`data/v9/cache-manifest.json` 51파일 ↔ `sw.js` BUILD 동기화)

## 8. 남은 한계

- 위로(↑) 이동 폭이 18px 로 짧다 — 그림 아래끝이 이미 드로어 경계에 붙어 있어 더 내려갈 곳이 없다. 아래로(↓)는 HUD 가 가리던 98px 를 그대로 쓴다. 한 번 내려간 뒤에는 위아래 116px 가 모두 움직인다.
- 메움 띠는 캔버스 가장자리 **평균색**이라 단색이다. 벽이 거의 단색이라 눈에 띄지 않지만, 창문·가구가 가장자리에 걸친 화면에서는 색 차이가 날 수 있다.
- 실기기 손맛(관성·감도)은 여전히 D6 안드로이드 실기기 확인 몫이다.

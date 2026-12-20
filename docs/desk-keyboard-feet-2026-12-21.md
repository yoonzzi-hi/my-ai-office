# 책상 키보드 위치·모니터 가림 + 착석 캐릭터 발 가림 수정 (2026-12-21)

사용자 실기기 스크린샷 2장(2026-12-21 07:17, `attachments/2026-12-21/60031-*.jpg`, `60029-*.jpg`)에서 확인된 두 그래픽 오류.

- ① "먼저 책상 위 키보드는 들어갔는데 위치가 이상해. 키보드가 모니터 뒷쪽으로 가려져서 들어가야 하는데 전혀 이상한 곳에 위치하고 있어"
- ② "윤찌, 은진, 지피티, 그록은 책상 위로 발이 보여. 우리 처음 테스트할 때 의자 > 캐릭터 > 책상 순으로 보이도록 조절을 다 했는데 자꾸 이런 문제가 생기네 수정해줘"

카탈로그 `v9-catalog-011` · 캐시 빌드 (배포 후 `data/v9/cache-manifest.json` 의 build) · 127 files · `sw.js` BUILD 동일.

## ① 키보드가 엉뚱한 곳(책상 앞-오른쪽 모서리)에 붙음 → 모니터 뒤로 들어가게

### 근본 원인
- `tools/apply_desk_keyboard.py`(초기판, 2026-12-20)가 `keyboardMountPx` 를 "책상 파츠 PNG 좌상단 기준 키보드 상판 중심"으로 정의해 놓고,
  좌표 계산에서 `anchorPx` [16,9] 를 **한 번 더** 더했다 (`drect + mount + 16/9`).
  → 키보드 중심이 `mount + (16,9)` = AI `(62,52)` / CEO `(120,55)·(116,57)` — 책상 앞-오른쪽 모서리(공책·컵 위)로 밀렸다.
  (`make_room_v92.py` 안에 들어간 같은 생성 블록도 같은 식이었다.)
- desk 파츠는 **상판 + 모니터가 합성된 한 장**이라, 키보드를 desk 다음에 그리는 한 모니터 위로 덮여 보일 수밖에 없었다.

### 수정
1. **위치** — `keyboardMountPx` 를 "키보드 상판 중심" 그대로 사용(anchorPx 재가산 제거). 새 좌표는
   모니터 오른쪽 실루엣 + 8px(키보드 왼쪽 7px 가량이 모니터 뒤로 들어감), 세로는 상판 뒤쪽 경계선(back edge) 바로 아래
   — 캐릭터 손 바로 앞, 모니터 바로 뒤 자리. (책상 파츠 px 기준)

   | 책상 | keyboardMountPx | 비고 |
   |---|---|---|
   | desk-ai-1 | 54,31 | |
   | desk-ai-2 | 54,31 | |
   | desk-ai-3 | 54,30 | |
   | desk-ai-4 | 52,30 | |
   | desk-ai-5 | 53,35 | 화분 있는 책상 |
   | desk-ai-6 | 55,32 | |
   | desk-ceo-1 | 79,43 | |
   | desk-ceo-2 | 90,43 | |
   | 공통 | keyboard: `assets/v9/furniture/keyboard-sw.png` 32×20, anchor 16,9, role keyboard, localOrder 31 | |

2. **가림 레이어** — `tools/repair_desk_top.py` 가 desk.png 에서 모니터 픽셀(어두운 실루엣 성분, 3×3 팽창으로 AA 포함)만 떼어
   `assets/v9/furniture/desk-*/monitor.png` (desk 와 같은 크기·anchorPx·local) 로 저장. 카탈로그에 `monitor` 파츠
   (role `monitor`, localOrder 33)를 추가하고 8개 책상 order 를

   `chair-back → chair-seat → actor:seat_1 → desk → keyboard → monitor`

   로 변경 → 키보드는 책상 위에 놓이되 모니터가 그 위를 덮는다 (실측: 키보드 픽셀의 22~39% 가 monitor 뒤로 가려짐,
   책상별 78~133px / 343~357px).

3. `keyboard`·`monitor` 의 depth-DAG `bounds` 는 desk 와 같은 상자로 둔다 (소형 bounds 였을 때 서 있는 배우와의
   교차 AABB 간선이 좌석 그룹 체인과 사이클 17건을 만들었다 — 벽 스캔 1013 타일 재검사 0건).

## ② 착석 캐릭터 발·하체가 책상 상판 위로 보임 → 상판 복원 + 착석 보정

### 근본 원인
- draw 순서는 정상이었다 (실측: chair-back → chair-seat → actor → desk → keyboard → monitor, 사이클 0).
- **chair_poly 절단**: `tools/make_room_v92.py` 가 원화에서 의자를 `desk.png` 에서 잘라낼 때 쓴 chair_poly 마스크가
  의자 뒤·오른쪽에 있던 **책상 상판 뒤쪽 모서리까지 같이 투명하게 비웠다**. desk 파츠는 actor 뒤에 그려지지만
  그 구멍 자리에는 알파가 없어 actor 하체·발이 그대로 드러났다 (픽셀 실측: desk 가 가린 actor 픽셀 ~150–340px 뿐).
- **내부 구멍**: desk-ai-5 상판 위 화분(노란 초록)이 바닥색 삭제 마스크(green)에 잘못 빠져 133px 구멍이 났고,
  그 구멍으로도 발이 보였다 (desk-ceo-1 69px, desk-ceo-2 164px 등 기존 내부 구멍도 같은 방식으로 정리).
- **경계선 기울기**: 상판 back edge 선이 오른쪽으로 내려가(AI 6석), 기존 좌석 높이에서는 오른쪽 발끝이
  경계선 위로 몇 px 튀어나왔다 (chair → actor → desk 순서여도 상판이 덮지 못하는 영역).

### 수정
1. `tools/repair_desk_top.py` (신규)
   - 8개 책상 `desk.png` 의 chair_poly 구멍 중 **상판 back edge 선 아래**를 4× 슈퍼샘플 마스크로 메운다.
     색은 주변 "나무 상판" 픽셀만 골라 거리 가우시안 가중 평균, 새 알파 = 슈퍼샘플 커버리지, 경계 AA 조각은 불투명으로 봉합.
   - 내부 구멍(바깥과 이어지지 않은 투명 픽셀)은 room-base 원화 픽셀(1:1 정렬 크롭)로 그대로 채운다.
   - 모니터 픽셀을 `monitor.png` 로 분리.
   - 결과 기록: `docs/desk-top-repair.json` (책상별 back edge 앵커·filledPx·healedHolePx·monitor bbox)

   | 책상 | filledPx(상판 복원) | healedHolePx | monitor bbox |
   |---|---|---|---|
   | desk-ai-1 | 356 | 0 | 19,9–46,38 |
   | desk-ai-2 | 350 | 2 | 18,8–46,39 |
   | desk-ai-3 | 385 | 0 | 19,7–46,37 |
   | desk-ai-4 | 316 | 8 | 16,11–44,42 |
   | desk-ai-5 | 207 | 133 | 17,13–45,44 |
   | desk-ai-6 | 329 | 5 | 18,12–47,43 |
   | desk-ceo-1 | 1197 | 69 | 42,21–71,55 |
   | desk-ceo-2 | 742 | 164 | 53,20–91,54 |

2. **좌석 착석 pxOffset** (`apply_desk_keyboard.py` `SEAT_FIT_PX`, `make_room_v92.py` 동기)
   — 상판 복원만으로는 right-side 발끝이 back edge 선 위로 3–8px 보여서, 8개 책상 착석 접점을 아래/왼쪽으로 보정해
   **발·다리 픽셀 노출 0** 을 만족했다.

   | 책상 | pxOffset(x,y) |
   |---|---|
   | desk-ai-1 | -1, 15 |
   | desk-ai-2 | -2, 14 |
   | desk-ai-3 | -6, 13 |
   | desk-ai-4 | -6, 15 |
   | desk-ai-5 | -1, 14 |
   | desk-ai-6 | -4, 15 |
   | desk-ceo-1 | 0, 0 |
   | desk-ceo-2 | 0, 11 |

3. 부수 정리 (`engine/renderer.js`)
   - 말풍선 배치가 다른 HUD 상자뿐 아니라 **캐릭터 실루엣**도 피하도록 가로 ±12~48px·세로 9px 단위 후보를 시도.
     (은진이 11px 내려앉으면서 걷는 피클의 말풍선이 은진 하체를 덮던 것 해소)
   - `isCompactHud()` 경계 600 → 620 (홈 카메라 fit 후 390px 폰 캔버스 폭이 598~601 로 오가며 점↔알약 표시가 뒤집히지 않게).

## 바뀐 파일
- 에셋: `assets/v9/furniture/desk-*/desk.png` (8개 복원), `assets/v9/furniture/desk-*/monitor.png` (신규 8개)
- 데이터: `data/v9/furniture-catalog.json` (`v9-catalog-011`: 8개 책상 order 6단계·monitor 파츠·keyboardMountPx·slot.pxOffset·seatFitNote), `data/v9/cache-manifest.json` (127 files)
- 코드: `engine/renderer.js` (말풍선 회피·컴팩트 HUD 경계)
- 도구: `tools/repair_desk_top.py`(신규) · `tools/apply_desk_keyboard.py` · `tools/make_room_v92.py`
- 테스트: `tools/run_device_video_fix_test.py` (60 checks: static_deskMonitor·static_deskTopRepair·static_seatFit·deskFootHidden8·keyboardBehindMonitor8 추가, DESK_ORDER 6단계) · `tools/run_chair_layer_test.py` (32) · `tools/run_hud_footer_test.py` (44) · `tools/run_pickle_sit_typing_test.py` (30) · `tools/run_pickle_sit_stroll_test.py` (37) — 만료된 매니페스트 파일 수 119→127, catalog 010→011 갱신
- 산출: `docs/desk-top-repair.json`, 이 문서, `qa/evidence/*`

## 검증 (로컬 · 라이브)
- 8개 책상 착석 상태 실측: `seatChecks.pass` 8/8, `footExposurePx` 0, `chairCoverPx` 0, `orderOK` true.
- 발 영역(sit 소스 y≥215) 노출 픽셀: 8개 책상 모두 **0** (`deskFootHidden8`).
- 렌더 순서: chair-back < chair-seat < actor < desk < keyboard < monitor (8/8).
- 키보드→모니터 가림: 8/8 (78~133px, 22~39%).
- 걷는 배우 포함 벽 스캔 1013 타일: 위반 0 · 사이클 0.
- 로컬 테스트: device_video_fix 60/60 · chair_layer 32/32 · hud_footer 44/44 · pickle_sit_typing 30/30 · pickle_sit_stroll 37/37.
- 라이브(`https://yoonzzi-hi.github.io/my-ai-office/`): 빌드·매니페스트·카탈로그 011 서빙 확인, `--live` 테스트 통과, 클로즈업 스크린샷 `qa/evidence/desk-fix-live-*.png`.
- **실기기 확인 전** — 상태: 수정 배포 및 실기기 검증 대기.

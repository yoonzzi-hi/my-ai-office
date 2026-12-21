# 착석 캐릭터 '손 노출' 수정 (2026-12-21) — 제미나이·클로드 안 → 지피티 최종 승인 → 구현·배포

사용자(윤찌 님) 실기기 캡처 2장(`attachments/2026-12-21/60033-*.jpg`, `60035-*.jpg`)에서
"발은 책상 아래로 가려지되, 타이핑하는 손은 책상/키보드 위에 보여야 한다"는 지적을 받아 진행한 수정.

- 기준 빌드: `0edba0b594` (catalog `v9-catalog-011`, actors `v9-actors-013`) → 이번 빌드 **`ecf97bc899`** (actors `v9-actors-014`, manifest 135 files)
- 협업 스레드
  - 제미나이: https://gemini.google.com/app/2ad83e22b119b18d → 원문 `work/v90/tmp/hands-gemini-response.md`
  - 클로드: https://claude.ai/chat/f18dfb1d-5190-3a8e-9be9-406054e0b8f8 → 원문 `work/v90/tmp/hands-claude-response.md`
  - 지피티(1차 승인): https://chatgpt.com/c/6b268ce9-af98-83ec-9d01-0c2586ec3f95 → `work/v90/tmp/hands-gpt-final-approval.md`
  - 지피티(2차 판정·실측 미달 재질의): 같은 스레드 → `work/v90/tmp/hands-gpt-round2-ruling.md`

## 1. 협업 결론

| 단계 | 내용 |
|---|---|
| 제미나이 안 | 손 전용 오버레이(`sit_hands.png`) + order `…keyboard → hands → monitor`, localOrder 32 |
| 클로드 안 | 같은 (a)안 + 배우 파생 유닛 `actor-hands:seat_1`(kind `actorHands`), DAG 제외 후 monitor 바로 앞 후삽입, `tools/hand_masks.json`+`tools/make_sit_hands.py`, feet 폴리곤 검사 |
| 지피티 1차 승인 | (a)안 채택 · 클로드의 배우 파생 유닛 방식 · 카탈로그 hands 파츠 없음 · DAG 제외 후 삽입 · Feather 1.0px · 추가 그림자 없음 · 키보드/좌석/anchor/scale 전부 유지 · 윤찌 키보드·좌석 이동 없음 |
| 지피티 2차 판정 | **A안**(정상 가림을 제외한 노출 가능 영역 기준) 채택. 기존 노출률 70/50, 모니터 가림 30% 기준은 **진단 지표로 전환**, 새 합격 기준은 **복원율 = Σmin(V,E)/ΣE : 전체 ≥95% · 좌우 각 ≥90%**. 클로드 f1(0.672/0.328)은 정상 모니터 가림(복원율 1.0)으로 분류. **클로드·제미나이·그록 손 마스크 8배 재검수 → 비손 픽셀 제외 정밀 수정** 지시 |

## 2. 구현

- **에셋**: `assets/v9/actors/<id>/sit_hands.png` 8장 신규(1024×256 RGBA, 256×256×4프레임). 원본 `sit.png` 8장 불변.
  - 생성: `tools/make_sit_hands.py` (마스크 = 원본 알파 × 손 폴리곤, 안쪽 1.0px Feather, 발 폴리곤(+1px 여유) 알파 0, 그 외 부위 알파 0, RGB 원본 그대로)
  - 마스크 데이터: `tools/hand_masks.json` (8명×4프레임, 프레임별 leftHand/rightHand/feet 폴리곤 — 256셀 로컬 좌표). 프레임별 알파 무게중심 이동으로 보정.
  - 리포트: `docs/sit-hands-report.json` (feetIntersectionPx 전 프레임 0, allOk true)
- **데이터**: `data/v9/actors.json` actorsVersion `v9-actors-014` — 각 sit SW에 `"hands": "assets/v9/actors/<id>/sit_hands.png"`, `"handsCenterPx"`, `"handsNote"` 추가. 앵커·scale·좌석·키보드 좌표는 변경 없음.
- **로더**: `engine/loader.js` — pose.hands를 이미지 src에 포함, validateWorld에서 손 시트 크기(1024×256)·알파 검증.
- **렌더러**: `engine/renderer.js`
  - 착석 완료(`actor.mode === 'seated'`) 배우마다 손 유닛 1개 생성: `id 'actor:<id>:hands'`, `kind 'actorHands'`, `role 'actor-hands'`, `slot 'actor-hands:seat_1'`, `localOrder 32`, `groupId/actorId/frame/drawRect` = 착석 배우와 동일, `hitTest:false`, depth-DAG 미등록.
  - 정렬 후 같은 seat group의 `monitor` 바로 앞에 삽입. 최종 순서 `chair-back → chair-seat → actor:seat_1 → desk → keyboard → actor-hands:seat_1 → monitor`. (`orderDag`=기존 DAG 6토큰, `order`=최종 7토큰)
  - `drawActorHands()`: 오프스크린 버퍼에서 `sit_hands` 알파에 `desk ∪ keyboard` 합집합 알파 마스크를 `destination-in` → 가려진 손 영역만 복원. monitor는 뒤에 그려 계속 덮음. 메인 캔버스에 직접 destination-in 없음.
  - `orderOK`·좌석 점유·히트테스트·이름표 등에서 actorHands는 배우 계열로 분류하되 중복 배우로 세지 않음.

## 3. 1차 실측 → 지피티 2차 판정 → 3명 마스크 정밀 보정

1차 구현 직후 8명×4프레임(32프레임) 실측에서 클로드 f1 0.672<0.70, 모니터 가림 0.328>0.30, 제미나이/클로드/그록 왼손 0.12~0.49<0.50 이 나왔고,
원인은 왼손(앞발)이 **모니터 실루엣 뒤**에 겹치는 정상 가림이었다. 지피티는 "손 복원 실패가 아니라 모니터의 정상 가림"이라며 A안(노출 가능 영역 대비 복원율)으로 기준을 재정의하고,
첨부 8배 확대에서 손이 **잘린 조각처럼** 보인 3명(클로드·제미나이·그록)의 손 마스크를 정밀 수정하라고 지시했다.

2차 정밀 보정 내역 (프레임0 기준, 256셀 좌표 · 타원 cx,cy,rx,ry):
- **제미나이**: 왼손 (75,198,18,15) ← (77,203,19,20) / 오른손 (131,208,21,14) ← (134,219,27,27). 오른손이 앞발(하이라이트) 윤곽에 맞게 축소되어 보라 스카프·다리 픽셀이 마스크에서 빠짐. 보라·노란 복장 색 잔여 55px은 마스크에서 제거.
- **클로드**: 왼손 (71,205,17,17) ← (71,204,18,18) / 오른손 (132,221,20,16) ← (143,222,27,24). 흰 칼라·팔·주황 넥타이 경계 잔여 51px 제거.
- **그록**: 왼손 (74,195,18,15) ← (75,204,20,21) / 오른손 (135,197,19,16) ← (137,213,23,25) — 기존 오른손 타원이 앞발보다 16px 아래(벨트·다리)까지 덮고 있었음. 어두운 갈색 벨트 잔여 46px 제거. -> 오른손이 화분 위가 아니라 화분 위쪽 앞발 자리에 자연스럽게 표시.
- 발 폴리곤: 제미나이 FL(88,233,22,19) FR(131,236,26,15) / 클로드 FL(90,238,27,14) FR(140,245,27,10) / 그록 FL(88,232,26,20) FR(130,236,25,15). 발 폴리곤 경계 AA(+1px 여유)까지 손 알파 0 처리 → 손·발 마스크 교집합 0.
- 나머지 5명(pickle·gpt·muse·boss·wife)은 1차 마스크 유지.

## 4. 최종 실측 (`qa/evidence/device-video-fix-results.json`, 빌드 `ecf97bc899`, 1200×800 월드 px)

합격 기준(지피티 2차): 복원율 = Σmin(V,E)/ΣE — E=H×(1−M), H=sit_hands 알파, M=손 유닛 뒤 유닛(모니터 등) 가림. 전체 ≥95%, 좌우 각 ≥90%.

| 책상 | 배우 | 복원율 f0~f3 | 복원율(왼손) | 복원율(오른손) | 발노출 px | 진단: 전체 노출률 | 진단: 왼손 | 진단: 모니터 가림 |
|---|---|---|---|---|---|---|---|---|
| ai_desk_1 | 피클 | 0.993, 0.995, 0.993, 0.995 | 1, 1, 1, 1 | 0.991~0.994 | 0 | 0.894~0.891 | 0.76~0.78 | 0.10~0.11 |
| ai_desk_2 | GPT | 0.999, 0.999, 0.998, 0.999 | 0.999~1 | 1 | 0 | 0.952~0.975 | 0.89~0.94 | 0.03~0.05 |
| ai_desk_3 | 제미나이 | 0.996, 0.998, 0.996, 0.999 | 1 | 0.999~1 | 0 | 0.747~0.715 | 0.40~0.47 | 0.25~0.29 |
| ai_desk_4 | 클로드 | 0.995, 0.993, 0.997, 0.996 | 1 | 0.996~1 | 0 | 0.639~0.616 | 0.12~0.28 | 0.36~0.38 |
| ai_desk_5 | 그록 | 0.997, 0.997, 0.997, 0.998 | 0.999~1 | 1 | 0 | 0.67~0.707 | 0.26~0.32 | 0.29~0.33 |
| ai_desk_6 | 뮤즈 | 1.000, 0.999, 1.000, 0.999 | 1 | 1 | 0 | 0.989~0.986 | 0.98~0.99 | 0.01 |
| ceo_desk_1 | 윤찌 | 0.999 | 1 | 1 | 0 | 1.0 | 1.0 | 0 |
| ceo_desk_2 | 은진 | 1.000, 0.998, 0.998, 1.000 | 1 | 1 | 0 | 0.882~0.916 | 0.75~0.81 | 0.08~0.12 |

- 전 32프레임 복원율 최저 0.993(피클) — 기준 95% 이상 충족. 좌우 개별 최저 0.9913 — 기준 90% 이상 충족.
- `feetExposurePx = 0` (8석×4프레임 전부, feet 폴리곤 기준) · 손·발 마스크 교집합 0px
- `hands.frame === actor.frame` 및 `drawRect` 차이 0 (32/32) · 최종 순서 7토큰 8/8 · DAG 순서 6토큰 8/8 · orderOK=true · DAG cycle 0
- settling 중 손 유닛 0개 · 착석 완료 시 배우당 1개(총 8개)
- 키보드→모니터 가림 22~39% 유지 · 모니터가 마지막에 손을 덮는 순서 유지
- 진단 지표(구 기준)는 클로드 전체 0.616~0.64 / 모니터 가림 0.36~0.38 로 구 기준 70/30 을 넘지만, 지피티 2차 판정대로 정상 모니터 가림이며 복원율은 0.993~0.999. `visualReviewRequired`(노출 가능 영역 ≤8px 또는 왼손 ≤8px) 프레임 0건.

## 5. 검증 결과

| 테스트 | 결과 |
|---|---|
| `tools/run_device_video_fix_test.py` (local) | **73/73 통과** — handsOrderFinal8, handsOrderDagCore8, handsUnitSpec8, hands32Frames, handsFrameDrawSame32, handsFeetExposure0, handsFeetInter0, handsRestore95, handsRestoreLR90, handsSettling0, handsSeated1 포함 |
| `tools/run_chair_layer_test.py` | 32/32 통과 |
| `tools/run_hud_footer_test.py` | 44/44 통과 |
| `tools/run_pickle_sit_typing_test.py` | 30/30 통과 |
| `tools/run_pickle_sit_stroll_test.py` | 37/37 통과 |
| `tools/run_v93_group2_test.py` | 28/28 통과 |
| `tools/run_v93_pickle_test.py` | 32/32 통과 |
| `tools/run_v93_group1_test.py` | 27/29 — 실패 2건은 `desktop_walk4dirReal`·`mobile_walk4dirReal` 의 투어 재착석 검사(제미나이가 피클 좌석 `ai_desk_1`에 앉았을 때 `footExposurePx=23`). **이번 손 수정과 무관한 기존 상태** — 변경 전 HEAD(`cfe4bd0`, 빌드 0edba0b594)로 같은 조건을 재현해도 23px로 동일했음(좌석별 `SEAT_FIT_PX`가 배우별이 아니라서 생기는 기존 문제, 커밋된 증거는 더 이전 빌드 b0bd09a723 것). |

증거 이미지(로컬): `qa/evidence/device-video-fix-local-desktop-canvas-seated.png`, `device-video-fix-local-desktop-ai-desks-2x.png`, `device-video-fix-local-desktop-ceo-desks-3x.png` 등.
클로즈업 비교(작업 폴더 `work/v90/tmp/hands_review/`): `after_<actor>_8x.png`, `after_8desks_3x_sheet.png`, `cmp_<actor>_sit_vs_hands.png`.

## 6. 별도 기록 (지피티 부가 의견 — 수정하지 않음)

윤찌 실기기 캡처(`60033`)에서 머리카락을 가로지르는 가느다란 갈색 선이 보인다. 기존 가구 cutout 잔여 픽셀 가능성이 있으나 원인 확인 전 임의로 수정하지 말라는 지피티 의견에 따라 **이번 검증에서는 기록만** 하고 변경하지 않았다.

## 7. 상태

**수정 배포 및 실기기 검증 대기** — 라이브 반영·`--live` 검증까지 완료했고, 윤찌 님 실기기 확인이 남았다.

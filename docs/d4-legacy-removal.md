# [MY AI OFFICE v9.0] D4 레거시 제거 대조표

**작성:** 2026-12-17 · 브랜치 `rebuild/v9.0`
**기준:** `work/v90/legacy-inventory.csv` (D1) 전 행 · `api-contract.md` 보존 목록
**검증 명령:** `python3 tools/run_d4_test.py` → `qa/evidence/d4-test-results.json`

각 행의 "처리"는 실제 파일 상태다. **삭제** = `rebuild/v9.0` 트리에서 코드·파일이 없음.
**다리** = 업무 UI가 그래픽을 부르는 단일 경계(`OfficeView`)만 남김. **유지** = 계약·기능 보존.

| # | D1 인벤토리 항목 | 처리 | D4 결과 · 근거 |
|---|---|---|---|
| 1 | `EMO_SPEC` 감정 사양 상수 | 삭제 | index.html 재작성(그래픽 스크립트 미포함). `grep EMO_SPEC index.html` → 0건 |
| 2 | `EMO_CHARS` | 삭제 | `data/v9/actors.json` 8인 표준 ID로 대체 |
| 3 | 감정 레지스트리 등록 루프 | 삭제 | `engine/loader.js` pose descriptor만 로드 |
| 4 | `CV_EMO`·`CV_SLOTS`·`CV_FRAME_META`·`cvIsEmotion` | 삭제 | 감정 프레임 개념 없음. 상태는 `state.ui.statuses` |
| 5 | `CV_SLOT_OF` 모션→슬롯 맵 | 삭제 | pose id는 `idle / walk / sit` 3종 |
| 6 | 감정 상태 매니저(`triggerEmotion` 등) | 삭제 | 호출부까지 제거. 스텁 불필요(빈 함수 0) |
| 7 | 감정 자동 트리거(`offEmoSignal` 계열) | 다리 | `offEmoSignal(kind,data)` → `OfficeView.signal()` → 배지/말풍선만 |
| 8 | 감정 캐릭터 동적 등록 | 삭제 | 8인 고정 |
| 9 | 윤찌·은진 감정 준비(V76) | 삭제 | 해당 없음 |
| 10 | 감정 테스트 버튼 | 삭제 | 모션 테스트 패널과 함께 제거 |
| 11 | 감정 호출부(5654·8543·10473 등) | 삭제 | 업무 이벤트 → `offEmoTaskDiff` → 완료 배지·말풍선 |
| 12 | `EMO_REGISTRY` 레거시 모션 레지스트리 | 삭제 | `assets/v9/actors/*` 3시트 |
| 13 | `OFF_MOTIONS` 18종 | 삭제 | pose 3종 |
| 14 | `AI_SET`·`HUMAN_SET`·`OFF_FRAMES` | 삭제 | `data/v9/actors.json` poses |
| 15 | `OFF_ATLAS`(v4 8×3·8×6) | 삭제 | 액터 3파일 규약 |
| 16 | `CV_SEATS` 18좌석 dx/dy/depth/flip | 삭제 | `data/v9/furniture-catalog.json` slots 8개(대표실 2 · AI사무실 6) |
| 17 | `CV_SEAT_CAL` 캐릭터별 2차 보정 | 삭제 | 카탈로그 1회 측정값만. 캐릭터별 dx 재도입 없음 |
| 18 | `CV_MASKS` 54 폴리곤 | 삭제 | 가림은 파츠 `bounds` + `engine/depth-dag.js` DAG로 대체 |
| 19 | 마스크 소비 렌더 경로(`cvBuildMasks` 등) | 삭제 | `engine/renderer.js` L0~L6 |
| 20 | `V78_DESK`·`V78_DESK_TOPS` 상수 | 삭제 | 없음 |
| 21 | `v78BuildDeskMasks` 계열 | 삭제 | 없음 |
| 22 | DOM 오클루더 `OFF_OCC` 8개 | 삭제 | 파츠 bounds |
| 23 | `masks.png` | 삭제 | 파일 삭제(원본은 `archive/v8.4`) |
| 24 | `bg-am/pm/night/rain/snow.jpg` 5장 | 삭제 | `assets/v9/room-base.png` + `environments.json` 색보정 프리셋 |
| 25 | 배경 전환 코드(`BG_SRC`) | 삭제 | `OfficeView.applyPreset()` |
| 26 | 생활 시뮬레이션 모션(offWander 등) | 삭제 | 8인은 배정 좌석 중심으로 idle/walk/sit |
| 27 | 커플 연출 | 삭제 | Phase 3 선택 과제 |
| 28 | 피클 업무 시퀀스(offSeqStart 등) | 삭제 | 업무 흐름 자체는 `state`·GAS 계약 그대로. 연출만 제거 |
| 29 | 수다모드 이동 연출 | 삭제 | 수다모드 = `OfficeView.setChatMode()` 잡담 말풍선 |
| 30 | AI 협업 이동 연출 | 삭제 | Phase 2 이후 |
| 31 | 모션 테스트 패널(`mtest`) | 삭제 | 마크업·CSS·JS 모두 제거 |
| 32 | 개발자 모드·프레임 검증 | 삭제 | `lab/phase1.html`(개발 전용)로 이동 |
| 33 | `window.__cv` 검증 API | 삭제 | `window.__V9__` · `window.MYAIOFFICE_V9` |
| 34 | 좌석 캘리브레이션 UI | 삭제 | 카탈로그 1회 측정 |
| 35 | 배지 렌더(감정 결합) | 수정 | 캔버스 HUD: 이름+상태 배지 한 줄 pill + 말풍선(겹침 회피) |
| 36 | `sw.js` 캐시 키 `my-ai-office-pwa-v6` | 교체 | `my-ai-office-pwa-v9-<build>` (실측 캐시 키 1개) |
| 37 | `sw.js` 프리캐시 24개(레거시) | 교체 | `data/v9/cache-manifest.json` (50파일, all-or-nothing) |
| 38 | `sw.js` 전체 캐시 삭제 로직 | 교체 | `my-ai-office-pwa-v9-` 접두사만 정리 |
| 39 | `chars/` 58파일 | 삭제 | 파일 삭제. 새 시트는 `assets/v9/actors/<id>/` 내부 완결 |
| 40 | `v4/` 8파일 | 삭제 | `assets/v9/actors/<id>/idle.png`가 초상/명단 썸네일 |
| 41 | 이동 노드 106 / 링크 118 | 삭제 | `engine/navigation.js` 0.5타일 격자 A* + 문자열 당기기 |
| 42 | `OFF_SEATS` 18좌석 노드 | 삭제 | 카탈로그 slots(8) + `engine/seat.js` 예약 상태머신 |
| 43 | `gas-adapter.js` | 유지 | **파일 변경 0**(diff 없음). 계약대로 `fetch('api/refresh'|'api/pipe')` 경로 유지 |
| 44 | 업무 UI·데이터(현황판·KPI·필터·목록·로드맵) | 유지 | v8.4 스크립트 블록 그대로 이식(1866~3144행) |
| 45 | 업무 완료 상태 정규화(`roadStatusKey`) | 유지 | 감정 id `completed`와 분리 유지 |
| 46 | 수다모드 토글 | 유지 | `#chat-toggle` → `setChatMode`, `office_chat_mode` 보존 |
| 47 | 날씨·시간대 | 유지 | `#tod-bar` 5종 + 자동(시간대·캐시된 날씨) → engine 프리셋 |
| 48 | 현재 상태 복사 | 유지 | 재구현 `v76CopyStateText()` — 6건 주입 검증에서 업무 제목 포함 확인 |
| 49 | 활동 기록·알림 보관함(V76) | 미구현 | 연출 이벤트에 묶여 있어 이번 단계에서 제외. 업무 상태·알림은 현황판/배지로 확인 |
| 50 | 말풍선·버튼 충돌 처리 | 수정 | 캔버스 말풍선: 최대 4개, 박스 겹침 시 위로 최대 45px 이동 |
| 51 | 몰입모드·상세 패널 | 유지 | `⤢` 몰입모드(전체화면) + `#office-detail` 상세 패널(업무 포함) |
| 52 | 모션 ON/OFF·속도 | 유지 | `office_motion` · `office_speed` 키 그대로 |
| 53 | `manifest.json`·아이콘 | 유지 | 변경 없음 |

## 파일 삭제 내역 (`rebuild/v9.0`)

- `chars/` 58개 (아틀라스 8 · work45 8 · coffee 6 · 감정 36)
- `v4/` 8개 (idle 썸네일)
- `bg-am.jpg` `bg-pm.jpg` `bg-night.jpg` `bg-rain.jpg` `bg-snow.jpg`
- `masks.png`

원본은 `archive/v8.4` / 태그 `v8.4` / `backups/v8.4-full/`에 그대로 있다(이번 작업에서 수정·이동 없음).

## 남은 레거시 참조 확인

```
grep -n "EMO_SPEC|EMO_CHARS|CV_MASKS|CV_SEATS|CV_SEAT_CAL|work45|chars/|bg-*.jpg|v4/|masks.png" index.html app/office.js engine/*.js sw.js data/v9/*.json
→ 0건
```

런타임 요청 검증: `qa/evidence/d4-test-results.json` → `legacyRequests: []` (데스크톱 46요청·모바일 46요청 전부 v9 파일).

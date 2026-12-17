# [MY AI OFFICE v9.0] D1 업무 API 계약 기록 (변경 금지 대상)

**출처:** `gas-adapter.js` 1,110줄 전체 정독 + `index.html` 2877·2916·10202의 호출부
**원칙:** v9에서 **URL·메서드·payload·응답 스키마·상태 문자열을 바꾸지 않습니다.** 새 엔진은 `services/work-api.js` 래퍼를 통해서만 접근합니다.

## 1. 전송 경로

| 항목 | 값 | 위치 |
|---|---|---|
| 웹앱 주소 | `https://script.google.com/macros/s/…/exec` (`configure({webAppUrl})`로 주입, localStorage `gasAdapter.config.v1`에 저장) | gas-adapter 43–60, 1026–1058 |
| 읽기 | `GET {webAppUrl}?action=refresh&_={timestamp}` | 175–181, 394 |
| 파이프라인 | `GET {webAppUrl}?action=pipe&_={timestamp}` | 421 |
| 쓰기 | `POST {webAppUrl}` body `{action:"create_task"|"update_task", …}` | 673–711 |
| fetch 가로채기 | `fetch("api/refresh")` / `fetch("api/pipe")` → GAS로 치환 (정적 호스팅 404 방지 로직은 index.html 13–34) | 487–520 |
| 타임아웃/재시도 | timeoutMs 15000 · retries 1 · retryDelayMs 700 · throttleMs 3000 | 43–57 |

## 2. 업무 필드 (Code.gs와 동일 순서 — 화이트리스트)

```
id, registeredAt, field, title, detail, ai, status, approval,
resultLink, note, priority, dueDate, reviewNote, doneAt, error, mode, aiResults, aiSummary
```

기본값: `field=사무업무, ai=피클, status=대기, approval=대기, priority=보통, mode=비용 절약`

## 3. 상태 문자열 (실측)

| 값 | 쓰임 | 출처 |
|---|---|---|
| `대기` | 등록 기본 상태 | TASK_DEFAULTS 73–77 |
| `진행중` | 진행 상태 | index.html 2093 |
| `검토필요` / `완료` / `승인` | 업무 상태 | index.html 문자열 집계(완료 17회) |
| `완료` | 완료 처리 시 `doneAt` 자동 기록 | gas-adapter 690–692 |
| `done/완료/complete/completed` | **읽기 정규화**(roadStatusKey) — 표시용 매핑일 뿐 저장값 아님 | index.html 2089–2094 |

> **주의:** 기획안에 적힌 "상태값 `completed`"는 **감정 식별자**(`EMO_SPEC.emotion = "completed"`)이며 업무 상태 저장값이 아닙니다. 삭제 대상은 감정 id뿐이고, 업무 상태 `완료`·`done` 정규화는 **유지**합니다.

## 4. 응답 스키마 (`action=refresh`)

```
{ ok, tasks[], pipeline[], count, pipelineCount, stale, source, dataKind,
  isLive, syncedAt, fetchedAt, ageSeconds, staleAfter, error, errorKind,
  throttled, refreshing }
```

`pipe`: `{ ok, pipeline[], pipeFetchedAt, source, pipeAge }`
실패 시 마지막 성공 저장본(`gasAdapter.tasks.v1`)을 `source:"cache"`로 돌려주고 조회 시각·오프라인 여부를 표시합니다.

## 5. 공개 API (gas-adapter 1085–1108)

`configure` · `ensureConfigured` · `openSetup` · `refresh` · `pipe` · `health` · `hydrate` · `hydratePipe` · `hydrateThenRefresh` · `createTask` · `updateTask` · `buildInstruction` · `copyInstruction` · `openChat` · `openPasteModal` · `openBridge` · `isGasRequest` · `isWrapped` · `restoreFetch` · `clearCache` · `forgetConfig`

## 6. localStorage 키 (보존)

| 키 | 내용 |
|---|---|
| `gasAdapter.config.v1` / `gasAdapter.tasks.v1` / `gasAdapter.pipe.v1` | 어댑터 설정·마지막 성공본 |
| `office_last_good_v1` | 마지막 정상 업무 데이터 |
| `pending_action` | 미확정 쓰기(재전송 금지 대상) |
| `new_task_draft` | 주문서 초안 |
| `recent_submissions` | 중복 등록 방지 |
| `office_chat_mode` / `office_motion` / `office_speed` / `office_tod` / `office_weather_v1` | 사용자 설정 |
| `office_pk_seen_v75` / `office_anniv_v75` / `office_event_fired_v75` | 피클 알림·기념일·이벤트 상태 |

## 7. v9 경계 규칙 (기획안 §1.2)

- 엔진(`engine/`)은 업무 API를 직접 호출하지 않습니다. 업무 store도 Canvas 함수를 호출하지 않습니다.
- `seatChanged` 같은 화면 이벤트는 **절대 GAS 완료/취소를 발생시키지 않습니다.**
- 조회 실패는 마지막 성공 데이터 + 조회 시각/오프라인 표시, 쓰기는 서버 확인 전 "미확정"으로 표시하고 자동 재전송하지 않습니다.

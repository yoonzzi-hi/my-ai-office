# MY AI OFFICE v9.2b — 대표실 책상 내벽 관통 수정 (2026-12-22)

2026-12-22 08:53 안드로이드 실기기 캡처에서 확인된 **대표실 은진·윤찌 책상(`ceo_desk_1`·`ceo_desk_2`)이
대각선 내벽(대표실/회의실 사이 흰 벽) 상단·앞면을 뚫고 나오는 문제**를 수정했다.
`archive/v8.4` · `archive/v9.0`(태그 `v9.0`) · `archive/v9.1` · AI 책상 6석 · 8명의 `sit.png`/`sit_paws.png` 는
변경하지 않았다.

## 1. 원인

- v9.1 표준 대표실 책상 세트(1.15×)의 실측 발자국은 인스턴스 기준 `dx −0.79~+1.64, dy +0.51~+1.49`.
  수정 전 배치(`ceo_desk_1` 2.42,3.45 · `ceo_desk_2` 2.08,7.52)는 책상 오른쪽 끝이 대표실 마루 경계
  (`x = 3.281`, 화면 `y = 579 − 0.5x`)를 각각 0.82·0.47타일 넘었다.
- v9.2에서 `room-shell.png` 마루 패치가 실측 폴리곤 안쪽으로 복원되자, 책상 앞다리·앞판·그림자가
  내벽 상단(흰 면)·앞면(베이지 벽)·걸레받이 위로 드러났다.
- 수정 전 실제 렌더 실측(4프레임 동일): **윤찌 869px / 최대 23.7px(수선 방향) 침범, 은진 366px / 13.4px 침범**.

## 2. 수정 내용

### 2-1. 두 책상 세트 배치 이동 — `data/v9/map.json`

| 인스턴스 | 담당 | 이전 (x, y) | 이후 (x, y) | 이동 |
|---|---|---|---|---|
| `ceo_desk_1` | 윤찌(boss) | 2.42, 3.45 | **1.35, 4.10** | Δ(−1.07, +0.65) — 마루 안쪽 위·왼쪽 |
| `ceo_desk_2` | 은진(wife) | 2.08, 7.52 | **1.35, 8.30** | Δ(−0.73, +0.78) — 마루 안쪽 왼쪽(창문 앞 → 창문 아래쪽 벽 앞) |

- 책상 세트 전체(의자·책상·모니터·키보드·착석 앵커 `contact`·`sit.png`/`sit_paws.png`·deskContactAO·paws 그림자·이름 배지 기준점)는
  모두 인스턴스 좌표에서 파생되므로 함께 이동한다. `entryLocal`·`pxOffset`·`topSurfaceQuad`·`walkable` 폴리곤은 그대로.
- 배치 후 실측(화면 logical px, 4프레임):
  - 윤찌: 내벽 여유 **7.16px**(수선 방향) · 책장 경계 여유 **21.4px**(가구) · 창문 마스크 겹침 **0px** · 내벽 침범 **0px**
  - 은진: 내벽 여유 **7.16px** · 창문 마스크 겹침 **0px**(가구) · 복도 벽 여유 **49.7px** · 내벽 침범 **0px**
  - 두 세트 알파 마스크 겹침 **0px** (최근접 거리 37.7px)
  - 좌석 바닥 그림자(타원 rx34·ry13)도 내벽까지 여유 74.4px.
  - 참고: 캐릭터 머리카락은 앉은 자세에서 뒤쪽 책장(윤찌, ~766px)·창문 하단 모서리(은진, ~1,081px) 화면에 겹치는데,
    이는 방 안 캐릭터가 뒤 배경(벽·창문·책장)을 가리는 정상적인 전경 가림이다(가구 겹침은 0px).
- 크기(1.15×)는 그대로 유지했다 — 순수 이동만으로 내벽 침범 0px + 여유 7px 확보.

### 2-2. 동선(경로탐색) 동기화 — `data/v9/furniture-catalog.json`, `data/v9/map.json`

- 두 책상의 `colliders` 는 v9.0 시절 값(`−1.44,0.27,2.25,1.64` / `−0.92,0.37,2.40,1.73`)을 그대로 물려받아
  표준 세트(1.15×) 실측 발자국보다 커서, 마루 안쪽으로 옮기면 대표실 폭 전체를 막아 **창가 통로(내비 셀 x=0.25)가 끊겼다**.
  (이동만 하고 충돌박스를 두었을 때: 대표실 문→좌석 entry 경로 `null`, 산책 `no_path`, sit/leave 테스트 `exitFail 2`.)
- 그래서 두 `desk-std-ceo-1/2` 의 충돌박스를 실측 발자국 기준으로 재정의했다(두 def 동일):
  `core (−0.55, 0.55, 1.85, 0.95)` + 의자 `(−0.34, −0.34, 0.68, 0.68)`.
  — 좌측 창가 통로 셀(x=0.25)이 열리고, 오른쪽은 실제 발자국 오른쪽 끝(+1.64)까지 막힌다.
- `spawns` 동기화:
  - boss (0.25, 3.75) → **(0.25, 3.25)** — 새 entry(0.18, 3.90)·충돌박스와 같은 셀이 되지 않도록.
  - wife (0.25, 8.75) → **(2.75, 8.25)** — 책상 앞 오른쪽(기립 시 모니터·책상에 가리지 않는 자리).
- 버전 표기: `mapVersion v9.2-map-001`, `catalogVersion v9.2-catalog-001`, `docs/room-geometry.json` 의 CEO 좌석 좌표 갱신.
- `data/v9/cache-manifest.json` · `sw.js` BUILD **`934d2e58b3`** (112 files, `tools/build_cache_manifest.py`).

## 3. 검증 (로컬)

- 검증 스크립트: `work/v90/proto91/v9_1/verify_v92b.py [local|live]`, 비교 이미지 `make_compare_v92b.py`
- 결과: `qa/v92-ceo-wall-verify-local.json` — **ALL PASS**
  - boot validation ok · `manifest.build == sw.js BUILD == 934d2e58b3` · 콘솔/페이지/네트워크 오류 0
  - 대표실 두 책상 4프레임(F0~F3, 5fps): 레이어 순서 OK · 착석 anchor 잔차 0 ·
    **내벽 영역(대각선 벽 상단/앞면) 침범 0px** · 내벽 여유 7.16px ·
    가구의 창문 마스크/책장 영역 겹침 0px · 두 세트 마스크 겹침 0px · 좌석 바닥 그림자 내벽 여유 74.4px
  - 착석·기립: `runSitLeaveTest` 8명 전원 pass(floating 0 · footExposure 0 · orderOK · atSpawn true)
  - 걷기: 윤찌·은진 단체석 산책 왕복 성공(제자리 복귀 seated) · 대표실 문↔entry 경로 2/3 · entry↔spawn 경로 1/3
  - 회의(단체석) 왕복 6/6 복귀 · 모바일(390×844 dpr2)·데스크톱(1320×1000) 착석 8명
- 증거 이미지: `downloads/v92-ceo-wall-fix-2026-12-22/`
  - `compare-1-ceo-desk-wall.png` (수정 전 v9.2 vs 수정 후 v9.2b, 대표실 3배 확대)
  - `local-desktop-page-seated.png` · `local-mobile-page-seated.png` · `local-desktop-canvas-frame0/2.png`
  - `local-ceo_desk_1/2-f0/f2-layer.png` · `-furnlayer.png` (세트 레이어 알파)

## 4. 라이브 Pages 검증 (2026-12-22 09:42 · BUILD `934d2e58b3`)

- 배포: `main`·`rebuild/v9.0` → `231ed09` 푸시, GitHub Pages 빌드 `built`(commit `231ed09…`) 확인.
- 결과: `qa/v92-ceo-wall-verify-live.json` — **ALL PASS** (`https://yoonzzi-hi.github.io/my-ai-office/`)
  - `manifest.build == sw.js BUILD == 934d2e58b3` · `mapVersion v9.2-map-001` · `catalogVersion v9.2-catalog-001` · boot 검증 ok · 콘솔/페이지/네트워크 오류 0
  - 대표실 두 책상 4프레임: 내벽 침범 **0px** · 내벽 여유 **7.16px** · 가구 창문/책장 겹침 **0px** · 세트 간 겹침 **0px** · 착석 anchor 잔차 0 · 레이어 순서 OK
  - `runSitLeaveTest` 8/8 pass(기립 시 `atSpawn` true) · 윤찌·은진 산책 왕복 성공 · 경로탐색(문↔entry 2/3, entry↔spawn 1/3) · 회의 6/6 왕복 · 모바일/데스크톱 착석 8명
- 증거 이미지(라이브): `live-desktop-page-seated.png` · `live-mobile-page-seated.png` · `live-desktop-canvas-frame0/2.png` · `live-*.png` 일체

## 5. 최종 상태

- **수정 배포 완료 · 실기기(안드로이드) 검증 대기** — 로컬·라이브 자동 검증은 ALL PASS, 사용자 실기기 확인은 다음 단계.

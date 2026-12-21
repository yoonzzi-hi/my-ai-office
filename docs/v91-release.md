# MY AI OFFICE v9.1 — 8인 v6 착석 모션·8석 표준 책상 통합 (2026-12-21)

`proto-v91-v6`(피클 시제품, 사용자 승인) 방식을 **나머지 7명 캐릭터(gpt·gemini·claude·grok·muse·boss·wife)** 과
**전체 8석(AI 6석 + 대표실 2석)** 에 적용해 운영 본앱에 **v9.1** 로 배포했다.
`archive/v9.0`(v9.0 태그 `e12d86e` 계열)·`archive/v8.4` 는 변경하지 않았다.

## 1. 에셋

### 1-1. 캐릭터 착석 시트 (`assets/v9/actors/*/sit.png`, `sit_paws.png`)
- **`sit.png`** (1024×256, 4프레임, 5fps) — v5 스타일의 살아 있는 전체 몸통 모션.
  기존 v9.3 `sit.png` F0/F1 원화를 시드로 고개 갸웃·끄덕임·몸통 스쿼시·좌우 기울임·눈/입/눈썹 표정·앞발 교대를
  연속 변형장(warp)만으로 합성(신규 AI 생성 없음 → 비율·실루엣 유지). 피클은 승인본(`work/v90/proto91/v5/out/sit.png`) 그대로.
  생성 스크립트: `work/v90/proto91/v9_1/make_sit_v91.py` (캐릭터별 랜드마크 `CFG`).
- **`sit_paws.png`** (1024×256, 4프레임) — `sit.png` 4프레임과 1:1 동기화된 **책상 위 양손(앞발)+소매 레이어**.
  `sit.png` 프레임 픽셀을 그대로 마스킹(RGB 동일·alpha 부분집합)하고, 프레임별 앞발 타원 + 소매 폴리곤 ∩
  책상 뒤 모서리선 아래만 남긴다. 앞발 아래 밑단 조각·직선 절단면 0px.
  생성 스크립트: `work/v90/proto91/v9_1/make_paws_v91.py` (캐릭터별 `PAWS`/`SLEEVES`, 좌석별 `LINE_CELL` — AI 156.6 / 대표실 154.5).
  피클은 승인본(`work/v90/proto91/v6/out_v7/sit_paws.png`) 그대로.
- 구 `sit_hands.png`(v9.0 손 복원 레이어)는 제거.

### 1-2. 표준 책상 세트 (`assets/v9/furniture/desk-std-ai/`, `desk-std-ceo/`)
- **AI 6석**: `proto-v91-v6` 표준 세트를 1x 논리 px 로 정규화 — 의자 42×58, 책상 93×74, 키보드 38×20, 모니터 31×33.
  모니터는 v6(695,296)에서 **(−3,−3) 더 왼쪽·위(692,293)** 로 옮겨 8명 모두 왼손이 모니터에 가리지 않게 했다(받침대는 상판 안).
  좌석 `contact` 는 v6 확정값(ai_desk_1: 754.0, 328.4 · anchor [128,235] · scale 0.39).
- **대표실 2석**: 같은 세트를 T(뒷모서리) 기준 **1.15배** 확대 + 월넛 톤 그레이딩(의자·모니터는 원톤 유지) → 의자 48×67, 책상 107×85,
  키보드 44×23, 모니터 36×38. 뒷모서리 방향(기울기 0.5)이 같아 양손 마스크 규격을 공유한다.
- 생성 스크립트: `work/v90/proto91/v9_1/make_std_desks_v91.py`, `make_std_desk_defs_v91.py`.

### 1-3. 빈 배경 `assets/v9/room-shell.png`
- `room-base.png` 에서 옛 8개 데스크(6 AI + 2 대표실)의 파츠 + 주변 바닥 그림자/테두리만 지우고 같은 재질의 잔차 텍스처로 채웠다
  (카펫 = AI 방, 원목 = 대표실 · 방 내부 폴리곤 제한으로 벽·가구 침범 0). 변경 픽셀은 채움 마스크 밖 0px.
  생성 스크립트: `work/v90/proto91/v9_1/make_room_shell_v91.py`.
- 구 `room-base.png`, 옛 `desk-ai-*`/`desk-ceo-*`/`keyboard-sw.png` 는 v9.1 트리에서 제거(archive 에 보존).

## 2. 본앱 데이터·렌더러
- `data/v9/actors.json` (`v9.1-actors-001`) — 8명 sit.SW: `anchor [128,235]`, `headAnchor`(말풍선), `paws {src, cell 256, frames 4, fps 5, anchor, sameRect}`.
- `data/v9/map.json` (`v9.1-map-001`) — `room.src = assets/v9/room-shell.png`, 8개 데스크 defId → `desk-std-ai-1..6` / `desk-std-ceo-1..2`.
- `data/v9/furniture-catalog.json` (`v9.1-catalog-001`) — 표준 세트 def 8개(인스턴스별로 기존 `entryLocal`·`colliders` 를 그대로 물려받아 길찾기 동일).
  각 variant 에 `topSurfaceQuad`(desk drawRect 좌상단 기준 오프셋 L,T,R,B) · `effects.deskContactAO` · `effects.pawsContactShadow`.
- `engine/renderer.js` — `sit_paws`/`pawsContactShadow`/`deskContactAO` 정식 지원. 좌석 그룹 고정 순서:
  `chair-back → chair-seat → actor → desk → desk-contact-ao → keyboard → paws-shadow → actor-paws → monitor`.
  `actor-paws` 는 착석 완료(`mode==='seated'`)·책상 보유 좌석에서만 생성되고 `actor` 와 같은 drawRect·frame 을 쓴다.
  회의석(단체 테이블)에는 paws 유닛이 생기지 않는다.
- `engine/loader.js` — `pose.paws` 검증·로딩, `hasAlpha` 를 실제 투명 픽셀 유무로 판정(1x 스프라이트가 가장자리에 닿아도 통과).
- `sw.js` BUILD `38029efa15` · `data/v9/cache-manifest.json` 112개 파일 (`tools/build_cache_manifest.py`).

## 3. 검증 (2026-12-21)
- 정적: `qa/v91-asset-check.json` — 8명 4프레임 `sit_paws` RGB 최대 차이 0 · alpha ⊆ sit · 프레임간 모션 변화 존재.
- 브라우저(Playwright, 라이브·로컬): `qa/v91-verify-live.json` · `qa/v91-verify-local.json`
  - 8명 전원 4프레임: 레이어 순서·`anchor` 잔차 0·paws 프레임 동기화, **좌/우 앞발 100% 가시(모니터 가림 0)**,
    `desk_front` 침범 0px, 책상 아래 삐져나온 조각 0px, 밑단 0px, 모니터 코어 침범 0px, 프레임간 몸·표정/앞발 변화 확인.
  - 회귀: 자율 산책, `··· → 🚶 산책·모션 확인` 버튼(4방향 SW·SE·NW·NE), 회의석 6석 착석·복귀(paws 유닛 0),
    HUD 겹침 0·말풍선, 밤 창문 마스크 틴트(유리 밖 0px), 업무 보드 접기/펼치기, 데스크톱 1320×1000·모바일 390×844, 콘솔/페이지/네트워크 오류 0.
- 산출물: `downloads/v91-all-actors-2026-12-21/` — 8명 착석 클로즈업 비교 시트(`*-all-actors-closeup-sheet.png`),
  데스크톱/모바일 라이브 스크린샷(`live-desktop-*`, `live-mobile-*`), 캔버스 프레임·회의·밤·보드 접힘 스크린샷.

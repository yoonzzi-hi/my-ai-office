// MY AI OFFICE v9.0 — app/office.js
// OfficeView: the single boundary between the work UI (업무대장 · 지시 · 수다 ·
// 상태복사 · 날씨) and the v9 engine (projection → navigation → seat → depth DAG
// → renderer). The engine never calls the work API; the work store never calls
// canvas. Everything the work side needs is the OfficeView contract:
//
//   setTasks(tasks) · signal(kind,data) · say(actorId,text,ms)
//   goSeat(id) · leaveSeat(id) · sitAll() · standAll() · select(id)
//   setPreset(id) · setChatMode(on) · setMotion(on,speed) · summary()
//
// No legacy sprite, mask, emotion or background file is referenced here.

import { loadWorld } from '../engine/loader.js';
import { SeatController } from '../engine/seat.js';
import { NavigationGrid } from '../engine/navigation.js';
import { Renderer } from '../engine/renderer.js';
import { pointerToLogical, checkRoundTrip, toScreen } from '../engine/projection.js';

const BADGE = {
  working: { key: 'working', label: '작업중', color: '#3B7DD8' },
  review: { key: 'review', label: '검토', color: '#6C63D8' },
  approve: { key: 'approve', label: '승인대기', color: '#8B5CF6' },
  waiting: { key: 'waiting', label: '대기', color: '#8B93A3' },
  done: { key: 'done', label: '완료', color: '#2F9E5B' },
  cancelled: { key: 'cancelled', label: '취소', color: '#8A8F98' },
  error: { key: 'error', label: '오류', color: '#E5484D' },
  unknown: { key: 'unknown', label: '확인 대기', color: '#E8A33D' },
};

const STATUS_MAP = {
  '진행중': BADGE.working, '진행': BADGE.working, '작업중': BADGE.working,
  '대기': BADGE.waiting, '미지정': BADGE.waiting, '대기중': BADGE.waiting,
  '검토필요': BADGE.review, '검토': BADGE.review, '승인대기': BADGE.approve, '보안확인필요': BADGE.review,
  '완료': BADGE.done, 'done': BADGE.done, '완료됨': BADGE.done,
  '취소': BADGE.cancelled, '반려': BADGE.cancelled,
  '오류': BADGE.error, '실패': BADGE.error,
  'working': BADGE.working, 'in_progress': BADGE.working, 'review': BADGE.review,
  'approve': BADGE.approve, 'waiting': BADGE.waiting, 'pending': BADGE.waiting,
  'cancelled': BADGE.cancelled, 'canceled': BADGE.cancelled, 'error': BADGE.error, 'failed': BADGE.error,
  '확인 대기': BADGE.unknown, '확인대기': BADGE.unknown, 'unknown': BADGE.unknown,
};

/** 하나의 폴백 규칙 (setTasks · setStatus 공통)
 *  - 빈 값("" / null / undefined / 공백) → 회색 '대기'
 *  - 아는 상태(한글·영문 별칭) → 그 배지
 *  - 그 밖의 오타·미인식 문자열 → 주황 '확인 대기' */
export function resolveBadge(raw) {
  if (raw && typeof raw === 'object') return BADGE[raw.key] || raw;
  const key = String(raw == null ? '' : raw).trim();
  if (!key) return BADGE.waiting;
  return STATUS_MAP[key] || STATUS_MAP[key.toLowerCase()] || BADGE.unknown;
}

const AI_NAME_TO_ID = { '피클': 'pickle', '제미나이': 'gemini', 'GPT': 'gpt', '클로드': 'claude', '그록': 'grok', '뮤즈': 'muse' };
const ID_TO_AI_NAME = { pickle: '피클', gemini: '제미나이', gpt: 'GPT', claude: '클로드', grok: '그록', muse: '뮤즈' };

const CHATTER = {
  boss: ['오늘도 잘 부탁해요 🙂', '다들 수고 많아요', '커피 한 잔 할까요?'],
  wife: ['사무실 분위기 좋네요 🌸', '다들 고생 많으세요', '차 한 잔 하고 올게요'],
  pickle: ['업무는 제가 정리할게요 🥒', '진행 상황 확인했어요', '필요한 자료 있으면 말해 주세요'],
  gpt: ['문장 다듬는 중이에요 🧠', '초안 두 개로 비교해 볼까요?', '좋은 표현이 떠올랐어요'],
  gemini: ['자료 조사해서 정리할게요 ✨', '표로 비교해 두었어요', '근거 링크도 함께 볼게요'],
  claude: ['빠진 곳이 없는지 보고 있어요 📐', '구조를 다시 잡아볼게요', '긴 문서도 끝까지 읽어요'],
  grok: ['새 소식 빠르게 훑어볼게요 ⚡', '관련 자료 찾아 정리할게요', '핵심만 짚어 둘게요'],
  muse: ['다음 영상 구상해 볼게요 🎵', '아이디어 메모 중이에요', '기획안 정리해 둘게요'],
};

// 자율 산책 지점 — 탕비실 · 중앙 복도 · 정원 · 단체석 앞 · AI 사무실 통로.
// 8명 책상 입구에서 모두 nav 경로가 있는 자리(2026-12-20 실측)만 쓴다.
const STROLL_SPOTS = [
  { id: 'pantry', label: '탕비실', x: 3.25, y: 14.25, wait: 4.5 },
  { id: 'corridor', label: '중앙 복도', x: 6.75, y: 12.75, wait: 3.5 },
  { id: 'garden', label: '정원', x: 13.75, y: 13.25, wait: 5.0 },
  { id: 'collab', label: '단체석', x: 6.25, y: 6.25, wait: 3.5 },
  { id: 'hall', label: '통로', x: 9.25, y: 11.25, wait: 3.0 },
];
const STROLL_LINES = {
  pantry: ['커피 한 잔 하고 올게요 ☕', '탕비실 잠깐 다녀올게요', '물 한 잔 마시고 올게요 💧'],
  corridor: ['복도 바람 쐬고 올게요', '잠깐 걸어서 풀고 올게요', '창가 쪽 한 바퀴 돌고 올게요'],
  garden: ['정원 꽃 구경하고 올게요 🌸', '바람 쐬고 올게요 🍃', '정원 한 바퀴 걷고 올게요'],
  collab: ['단체석 쪽 보고 올게요', '테이블 정리됐는지 보고 올게요', '잠깐 일어나 걸어볼게요'],
  hall: ['통로 한 바퀴 돌고 올게요', '몸 좀 풀고 올게요', '잠깐 걸어다닐게요'],
};
// '산책·모션 확인' 한 바퀴 동선 — SW·SE·NW·NE 네 방향 걷기가 모두 나오게 실측한 경로
// (피클 책상 입구 6.75,2.75 → 뒤쪽 NE → 오른쪽 SE → 문 밖 정원 → 복도 → 제자리)
const MOTION_TOUR = [
  { x: 6.25, y: 1.25, wait: 0.0 },
  { x: 9.75, y: 1.25, wait: 0.4 },
  { x: 11.25, y: 2.25, wait: 0.0 },
  { x: 13.75, y: 13.25, wait: 0.8 },
  { x: 15.75, y: 11.25, wait: 0.6 },
  { x: 11.25, y: 12.25, wait: 0.0 },
  { x: 8.25, y: 12.25, wait: 0.4 },
  { x: 6.25, y: 9.75, wait: 0.0 },
  { x: 6.25, y: 5.25, wait: 0.6 },
];

const $ = (id) => document.getElementById(id);

export class OfficeView {
  constructor(opts = {}) {
    this.base = opts.base || './';
    this.world = null;
    this.seatCtl = null;
    this.renderer = null;
    this.nav = null;
    this.ready = false;
    this.chatMode = false;
    this.motion = true;
    this.speed = 1;
    this.selected = null;
    this.selectHandlers = [];
    this.chatterAt = 0;
    this.autoSeatAt = [];
    // 자율 산책 순환 · '산책·모션 확인' 투어 (2026-12-20)
    this.roamNextAt = 0;          // 다음 자율 산책 시각(state.clock)
    this.roamCursor = 0;          // 번갈아 고르기 위한 커서
    this._spotCursor = 0;         // 산책 지점 순환 커서
    this._tour = null;            // { actorId, at } — 모션 확인 투어 진행 중
    this.state = {
      preset: 'am',
      clock: 0,
      actors: null,
      ui: { statuses: {}, bubbles: {}, selected: null },
      debug: { grid: false, anchors: false, bounds: false, seat: false, probe: null },
    };
    this.lastT = 0;
    this.fps = 0;
    this.fpsSamples = [];
    this.frozen = false;
    this.paused = false;
    this._bindFns = [];
    // 무대 보기 상태 — 한 손가락 팬 · 두 손가락 핀치 · 두 번 탭 리셋이 공유한다
    this.ZOOM_MIN = 1;
    this.ZOOM_MAX = 2.4;
    this.zoom = 1;
    this.pan = { x: 0, y: 0 };
    this._ptrs = new Map();      // pointerId → {x, y}
    this._gesture = null;        // {kind:'tap'|'pinch', ...}
    this._tapTimer = null;
    this._lastTap = null;
    this._userMoved = false;     // 사용자가 직접 확대·이동했는지(탭 지연 판단)
    // (2026-12-20 3사 취합안) 기본 카메라 모드 — home(윤찌·은진+AI 6) · ceo · ai · full(정원 포함) · manual(자유)
    this.camMode = 'home';
    this._fitScale = 1;          // home fit: CSS px / 캔버스 px
    this._contentCache = {};     // 모드별 콘텐츠 범위(기본 좌석 고정 — 매 프레임 재계산 금지)
    this._fillTicks = 0;         // 부팅 직후 몇 프레임은 여백 색을 다시 잡는다(그림이 늦게 완성되는 경우)
  }

  // ------------------------------------------------------------------ boot
  async boot() {
    this.world = await loadWorld(this.base);
    this.nav = new NavigationGrid(this.world.map, this.world.catalog, { radius: 0.3, extra: 0.14 });
    this.seatCtl = new SeatController(this.world, { nav: this.nav, speed: 2.3 });
    this.state.actors = this.seatCtl.actors;
    const canvas = $('office-canvas');
    this.canvas = canvas;
    this.renderer = new Renderer(this.world, canvas);
    this.renderer.setSeats(this.seatCtl.seats);
    // default badge: 대기 for the AI staff, none for the two humans
    for (const a of this.world.actors.actors) {
      if (ID_TO_AI_NAME[a.id]) this.state.ui.statuses[a.id] = BADGE.waiting;
    }
    this.applyPreset(localStorage.getItem('office_tod') || 'am', true);
    this.renderer.draw(this.state);
    this._sampleStageFill();      // 무대 여백을 메울 그림 가장자리 색
    this.ready = true;
    const loading = $('office-loading');
    if (loading) loading.hidden = true;
    this.renderRoster();
    this._bindUI();
    this.layout();
    this._autoSeat();
    requestAnimationFrame((t) => this._frame(t));
    window.__V9__.ready = true;
    // 업무 UI는 이 이벤트를 받고 저장본 업무·수다모드를 한 번 더 밀어 넣는다
    // (start()는 엔진보다 먼저 돌기 때문에 첫 setTasks/setChatMode는 버려진다)
    try { window.dispatchEvent(new CustomEvent('v9:ready')); } catch (e) {}
  }

  // Stage fitting (2026-12-20 3사 취합안): 기본 카메라는 cover-fit 이 아니라
  //   콘텐츠(기본 좌석 8명의 착석 스프라이트 + 책상 파츠)가 안전 영역(HUD 아래 ~
  //   업무 보드 위, 좌우 12px 여백) 안에 모두 들어오도록 맞춘다. 그래서 모바일
  //   보드 접힘/펼침 어느 상태에서도 윤찌·은진과 AI 6명이 잘리지 않는다.
  //   카메라 모드: home(8명) · ceo(윤찌·은진) · ai(AI 6명) · full(정원 포함 전체) · manual(자유 확대·이동)
  layout() {
    const stage = $('office-stage');
    const inner = $('office-inner');
    if (!stage || !inner) return;
    const r = stage.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) return;
    const office = $('office');
    const drawer = document.querySelector('.drawer');
    const imm = !!(office && (office.classList.contains('is-imm') || document.fullscreenElement));
    const boardMin = !imm && !!(drawer && drawer.classList.contains('is-min'));
    // 보드를 내리거나 올리면 사용자가 확대해 둔 상태여도 기본 시야(home)로 다시 맞춘다
    const modeChanged = this._lastBoardMin !== undefined && this._lastBoardMin !== boardMin;
    this._lastBoardMin = boardMin;
    if (modeChanged) { this.camMode = 'home'; this.zoom = this.ZOOM_MIN; this._userMoved = false; }
    const sr = this._safeRect(r, imm);
    const margin = 12;
    const fitMode = this.camMode === 'manual' ? 'home' : this.camMode;
    const content = this._cameraContent(fitMode);
    const s = Math.max(0.05, Math.min((sr.w - margin * 2) / content.width, (sr.h - margin * 2) / content.height));
    const w = Math.round(1200 * s), h = Math.round(800 * s);
    inner.style.width = w + 'px';
    inner.style.height = h + 'px';
    inner.style.top = '0px';
    this._fitScale = s;
    if (this.camMode !== 'manual') {
      this.zoom = this.ZOOM_MIN;
      this._userMoved = false;
      // 무대 중심(flex 중앙) 기준 translate: 콘텐츠 중심을 안전 영역 중심에 앉힌다
      const gx0 = r.left + r.width / 2, gy0 = r.top + r.height / 2;
      let px = sr.cx - gx0 - (content.cx - 600) * s;
      let py = sr.cy - gy0 - (content.cy - 400) * s;
      // 콘텐츠가 안전 영역(+margin) 밖으로 나가지 않게 클램프
      const x0 = sr.left + margin - gx0 - (content.left - 600) * s;
      const x1 = sr.right - margin - gx0 - (content.right - 600) * s;
      const y0 = sr.top + margin - gy0 - (content.top - 400) * s;
      const y1 = sr.bottom - margin - gy0 - (content.bottom - 400) * s;
      px = x0 > x1 ? (x0 + x1) / 2 : Math.min(x1, Math.max(x0, px));
      py = y0 > y1 ? (y0 + y1) / 2 : Math.min(y1, Math.max(y0, py));
      this.pan.x = Number.isFinite(px) ? px : 0;
      this.pan.y = Number.isFinite(py) ? py : 0;
    }
    this.applyStage();
  }

  /** 안전 영역 — 상단 HUD(실측) 아래 ~ 업무 보드(실측) 위, 무대 좌우 끝. 몰입모드는 무대 전체. */
  _safeRect(r, imm) {
    let top = r.top, bottom = r.bottom;
    const left = r.left, right = r.right;
    if (!imm) {
      const tb = $('topbar');
      if (tb) {
        const t = tb.getBoundingClientRect();
        if (t.height > 1) top = Math.min(bottom, Math.max(top, t.bottom));
      }
      const dr = document.querySelector('.drawer');
      if (dr) {
        const d = dr.getBoundingClientRect();
        if (d.height > 1) bottom = Math.max(top, Math.min(bottom, d.top));
      }
      if (!(bottom - top > 40)) { top = r.top; bottom = r.bottom; }
    }
    const w = right - left, h = bottom - top;
    return { left, right, top, bottom, w, h, cx: (left + right) / 2, cy: (top + bottom) / 2 };
  }

  /** 카메라 모드별 콘텐츠 범위(캔버스 1200×800 px). 기본 좌석은 고정이라 한 번만 잰다. */
  _cameraContent(mode) {
    const HOME8 = ['boss', 'wife', 'pickle', 'gpt', 'gemini', 'claude', 'grok', 'muse'];
    const AI6 = ['pickle', 'gpt', 'gemini', 'claude', 'grok', 'muse'];
    const key = mode === 'ceo' ? 'ceo' : mode === 'ai' ? 'ai' : mode === 'full' ? 'full' : 'home';
    if (this._contentCache[key]) return this._contentCache[key];
    let rect;
    if (key === 'full') {
      rect = { left: 0, top: 0, right: 1200, bottom: 800, width: 1200, height: 800, cx: 600, cy: 400 };
    } else {
      const ids = key === 'ceo' ? ['boss', 'wife'] : key === 'ai' ? AI6 : HOME8;
      rect = this._seatedContentRect(ids, HOME8);
    }
    this._contentCache[key] = rect;
    return rect;
  }

  /** 배우들의 기본(좌석 배정) 착석 스프라이트 + 책상·의자 파츠 화면 범위의 합집합 */
  _seatedContentRect(ids, homeIds) {
    const proj = this.world.map.projection;
    let minX = 1e9, minY = 1e9, maxX = -1e9, maxY = -1e9;
    const grow = (x0, y0, x1, y1) => {
      if (x0 < minX) minX = x0;
      if (y0 < minY) minY = y0;
      if (x1 > maxX) maxX = x1;
      if (y1 > maxY) maxY = y1;
    };
    const seen = new Set();
    for (const aid of ids) {
      const seatId = this.world.map.assignments[aid];
      const seat = this.seatCtl.seats.get(seatId);
      const def = this.world.actors.actors.find(a => a.id === aid);
      if (!seat || !def) continue;
      const dirs = def.poses.sit || {};
      const pose = dirs[seat.facing] || dirs.SW || Object.values(dirs)[0] || def.poses.idle.SW;
      const sc = def.scale || 0.39;
      const drx = seat.contact.x - pose.anchor[0] * sc;
      const dry = seat.contact.y - pose.anchor[1] * sc;
      let bx0 = 0, by0 = 0, bx1 = 256, by1 = 256;
      try {
        const fb = this.renderer.getFrameBounds(pose.src, 0);
        if (fb && fb.maxX >= fb.minX) {
          bx0 = Math.max(0, fb.minX - 2); by0 = Math.max(0, fb.minY - 2);
          bx1 = Math.min(256, fb.maxX + 3); by1 = Math.min(256, fb.maxY + 3);
        }
      } catch (e) {}
      grow(drx + bx0 * sc, dry + by0 * sc, drx + bx1 * sc, dry + by1 * sc);
      const instId = seat.furnitureId;
      if (!seen.has(instId)) {
        seen.add(instId);
        const inst = (this.world.map.furniture || []).find(f => f.id === instId);
        const fdef = inst && this.world.catalog.defs.find(d => d.id === inst.defId);
        const variant = fdef && fdef.variants[inst.facing];
        for (const part of (variant ? variant.parts : [])) {
          if (part.role !== 'desk' && part.role !== 'chair') continue;
          const a = toScreen({ x: inst.x + part.local.x, y: inst.y + part.local.y, z: part.local.z }, proj);
          const x = a.x - part.anchorPx.x, y = a.y - part.anchorPx.y;
          // chair 파츠는 같은 셀이 겹쳐 있어도 무방 — union 이라 중복은 무해
          grow(x, y, x + part.size.w, y + part.size.h);
        }
      }
    }
    if (!Number.isFinite(minX)) return { left: 320, top: 170, right: 1060, bottom: 500, width: 740, height: 330, cx: 690, cy: 335 };
    const left = Math.floor(minX), top = Math.floor(minY), right = Math.ceil(maxX), bottom = Math.ceil(maxY);
    return { left, top, right, bottom, width: right - left, height: bottom - top,
             cx: (left + right) / 2, cy: (top + bottom) / 2 };
  }

  /** 카메라 모드 전환(공개 API — 테스트·UI 공용) */
  setCamera(mode) {
    if (!['home', 'ceo', 'ai', 'full', 'manual'].includes(mode)) return this.zoomState();
    if (mode === 'manual') {
      this.camMode = 'manual';
      this._userMoved = true;
    } else {
      this.camMode = mode;
      this.zoom = this.ZOOM_MIN;
      this._userMoved = false;
    }
    this.layout();
    return this.zoomState();
  }

  // ------------------------------------------------ 무대 보기: 줌 · 팬 (D6)
  // #office-stage 는 창, #office-inner(1200×800 캔버스)는 그 안의 그림이다.
  // transform = translate3d(pan) scale(zoom) — translate 는 스케일이 적용된 뒤의
  // 화면 px 이므로, 팬은 무대 좌표에서 그대로 더하고 빼면 된다.
  _stageGeom() {
    const stage = $('office-stage');
    const inner = $('office-inner');
    if (!stage || !inner) return null;
    const r = stage.getBoundingClientRect();
    const w = inner.offsetWidth, h = inner.offsetHeight;
    if (r.width < 2 || r.height < 2 || w < 2 || h < 2) return null;
    const dy = parseFloat(inner.style.top || '0') || 0;
    // 변환이 걸리기 전의 캔버스 위치(무대 flex 중앙 + layout()의 dy)
    const left0 = r.left + (r.width - w) / 2;
    const top0 = r.top + (r.height - h) / 2 + dy;
    return { r, w, h, left0, top0, cx: left0 + w / 2, cy: top0 + h / 2 };
  }

  /** 사용자가 실제로 볼 수 있는 무대 영역 — 위는 유리 HUD, 아래는 업무 보드 드로어가
   *  덮고 있는 띠를 뺀다. 모바일(390×844)에서는 0~98px 가 HUD, 340.8~358.8px 가 드로어라
   *  무대 358.8px 중 보이는 창은 98~340.8px(약 243px)뿐이다. */
  _visibleRect() {
    const g = this._stageGeom();
    if (!g) return null;
    const r = g.r;
    let top = r.top, bottom = r.bottom;
    // 몰입모드(전체화면)에서는 HUD·보드가 무대 뒤로 숨으므로 무대 전체가 보이는 창이다
    const office = $('office');
    if (office && (office.classList.contains('is-imm') || document.fullscreenElement)) {
      return { left: r.left, right: r.right, top, bottom, w: r.width, h: r.height };
    }
    const tb = $('topbar');
    if (tb) {
      const t = tb.getBoundingClientRect();
      if (t.height > 1) top = Math.min(bottom, Math.max(top, t.bottom));
    }
    const dr = document.querySelector('.drawer');
    if (dr) {
      const d = dr.getBoundingClientRect();
      if (d.height > 1) bottom = Math.max(top, Math.min(bottom, d.top));
    }
    // 몰입모드 등으로 가시 창이 거의 남지 않으면 무대 전체를 기준으로 돌아간다
    if (!(bottom - top > 40)) { top = r.top; bottom = r.bottom; }
    return { left: r.left, right: r.right, top, bottom, w: r.width, h: bottom - top };
  }

  /** 팬 허용 범위 — 어떤 값이든 빈 여백이 보이지 않는 구간.
   *  transform-origin 이 캔버스 중앙이므로, 확대된 그림은 `c ± w·z/2` 를 차지한다.
   *  base=true 는 무대 사각형 전체를 덮는 한계(처음 자리) — 그 밖에는 HUD·드로어가
   *  덮은 띠까지 쓸 수 있어, zoom=1 에서도 위쪽(대표실·천장)과 아래쪽을 훑어볼 수 있다. */
  _panLimits(z, base) {
    const g = this._stageGeom();
    if (!g) return null;
    const hw = g.w * z / 2, hh = g.h * z / 2;
    let v = null;
    if (!base) v = this._visibleRect();
    if (!v) v = { left: g.r.left, right: g.r.right, top: g.r.top, bottom: g.r.bottom };
    return {
      xMin: v.right - g.cx - hw,   // 오른쪽 끝이 보이는 오른쪽에 닿는 위치
      xMax: v.left - g.cx + hw,    // 왼쪽 끝이 보이는 왼쪽에 닿는 위치
      yMin: v.bottom - g.cy - hh,  // 아래 끝이 보이는 아래(드로어 경계)에 닿는 위치
      yMax: v.top - g.cy + hh,     // 위 끝이 보이는 위(HUD 아래)에 닿는 위치
      base: !!base,
    };
  }

  clampPan(base) {
    const lim = this._panLimits(this.zoom, base);
    if (!lim) return;
    // 그림이 무대보다 작으면(데스크톱 레터박스) 이동할 곳이 없다 → 중앙
    this.pan.x = lim.xMin > lim.xMax ? 0 : Math.min(lim.xMax, Math.max(lim.xMin, this.pan.x));
    this.pan.y = lim.yMin > lim.yMax ? 0 : Math.min(lim.yMax, Math.max(lim.yMin, this.pan.y));
    if (!Number.isFinite(this.pan.x)) this.pan.x = 0;
    if (!Number.isFinite(this.pan.y)) this.pan.y = 0;
  }

  applyStage() {
    const inner = $('office-inner');
    if (!inner) return;
    // 콘텐츠 fit 모드(home·ceo·ai·full)는 layout()이 계산한 팬을 그대로 쓴다(덮기 클램프 금지)
    if (this.camMode === 'manual') this.clampPan();
    inner.style.transform = 'translate3d(' + this.pan.x.toFixed(2) + 'px, ' + this.pan.y.toFixed(2) + 'px, 0) scale(' + this.zoom + ')';
    this._syncBleed();
  }

  /** 그림이 무대 위/아래로 비켜난 만큼 그 자리를 그림 가장자리 색으로 메운다.
   *  HUD·드로어 뒤로 숨는 띠라 눈에 띄지 않고, 보이는 창은 언제나 그림이 덮는다.
   *  띠의 좌우 폭은 그림과 같게 맞춘다(데스크톱 레터박스에서도 이음매가 생기지 않게). */
  _syncBleed() {
    const g = this._stageGeom();
    if (!g) return;
    const inner = $('office-inner');
    const hh = g.h * this.zoom / 2;
    const top = g.cy - hh + this.pan.y;      // 그림 위쪽 끝(화면 좌표)
    const bot = g.cy + hh + this.pan.y;      // 그림 아래쪽 끝
    const gapTop = Math.max(0, Math.min(g.r.height, top - g.r.top));
    const gapBot = Math.max(0, Math.min(g.r.height, g.r.bottom - bot));
    const ir = inner ? inner.getBoundingClientRect() : null;
    const left = ir ? Math.max(0, ir.left - g.r.left) : 0;
    const right = ir ? Math.max(0, g.r.right - ir.right) : 0;
    const et = $('office-bleed-top'), eb = $('office-bleed-bot');
    for (const el of [et, eb]) {
      if (!el) continue;
      el.style.left = left.toFixed(1) + 'px';
      el.style.right = right.toFixed(1) + 'px';
    }
    if (et) { et.style.height = gapTop.toFixed(1) + 'px'; et.hidden = gapTop < 0.5; }
    if (eb) { eb.style.height = gapBot.toFixed(1) + 'px'; eb.hidden = gapBot < 0.5; }
    this._gap = { top: +gapTop.toFixed(2), bottom: +gapBot.toFixed(2), left: +left.toFixed(1), right: +right.toFixed(1) };
  }

  /** 무대 여백을 메울 색 — 캔버스 가장자리 줄의 평균색(밤·비 틴트는 CSS 가 같은 방식으로 덮는다) */
  _sampleStageFill() {
    const c = this.canvas;
    if (!c || !c.width) return;
    try {
      // 화면 캔버스에서 바로 getImageData를 뜨면 캔버스가 소프트웨어 경로로 내려갈 수 있어
      // 8×2 임시 캔버스로 축소해 읽는다(가장자리 평균색은 그대로)
      const s = this._fillCanvas || (this._fillCanvas = document.createElement('canvas'));
      s.width = 8; s.height = 4;
      const sx = s.getContext('2d', { willReadFrequently: true });
      const avg = (d) => {
        let r = 0, g2 = 0, b = 0, n = 0;
        for (let i = 0; i < d.length; i += 4) { r += d[i]; g2 += d[i + 1]; b += d[i + 2]; n++; }
        return n ? 'rgb(' + Math.round(r / n) + ',' + Math.round(g2 / n) + ',' + Math.round(b / n) + ')' : null;
      };
      sx.clearRect(0, 0, 8, 4);
      sx.drawImage(c, 0, 0, c.width, 2, 0, 0, 8, 2);
      const top = avg(sx.getImageData(0, 0, 8, 2).data);
      sx.clearRect(0, 0, 8, 4);
      sx.drawImage(c, 0, Math.max(0, c.height - 2), c.width, 2, 0, 2, 8, 2);
      const bot = avg(sx.getImageData(0, 2, 8, 2).data);
      const rs = document.documentElement.style;
      if (top) rs.setProperty('--stage-fill-top', top);
      if (bot) rs.setProperty('--stage-fill-bot', bot);
    } catch (e) { /* 캔버스를 읽을 수 없으면 CSS 기본색을 쓴다 */ }
  }

  /** 핀치 중심점(anchor, 화면 좌표) 아래의 그림이 제자리에 남도록 확대·축소 */
  setZoom(z, anchor) {
    const g = this._stageGeom();
    const nz = Math.max(this.ZOOM_MIN, Math.min(this.ZOOM_MAX, Number(z) || this.ZOOM_MIN));
    if (!g) { this.zoom = nz; this.applyStage(); return this.zoom; }
    const a = anchor || { x: g.cx, y: g.cy };
    const k = nz / this.zoom;
    this.pan.x = a.x - g.cx - k * (a.x - g.cx - this.pan.x);
    this.pan.y = a.y - g.cy - k * (a.y - g.cy - this.pan.y);
    this.zoom = nz;
    this._userMoved = this._userMoved || nz > this.ZOOM_MIN + 1e-6;
    if (nz > this.ZOOM_MIN + 1e-6) this.camMode = 'manual';
    this.applyStage();
    return this.zoom;
  }

  panBy(dx, dy) {
    const before = { x: this.pan.x, y: this.pan.y };
    this.pan.x += dx;
    this.pan.y += dy;
    if (Math.abs(dx) + Math.abs(dy) > 0.25) { this.camMode = 'manual'; this._userMoved = true; }
    this.applyStage();
    return { zoom: this.zoom, pan: { ...this.pan } };
  }

  /** 제스처 중에는 pointermove마다 레이아웃을 읽지 않도록 다음 프레임에 한 번만 반영한다 */
  scheduleStage() {
    if (this._stageRaf) return;
    this._stageRaf = requestAnimationFrame(() => {
      this._stageRaf = 0;
      this.applyStage();
    });
  }

  /** '자동' 배경을 고른 상태를 새로고침 뒤에도 유지한다(이전에는 이전 수동값이 남았다) */
  setAutoTod() {
    this.autoTod = true;
    try { localStorage.setItem('office_tod', 'auto'); } catch (e) {}
    this.autoApply();
    return this.state.preset;
  }

  /** 두 번 탭 / 축소 버튼의 종착점 — 기본 카메라(home)로 되돌린다 */
  resetView() {
    this.zoom = this.ZOOM_MIN;
    this._userMoved = false;
    this.camMode = 'home';
    return this.homeView();
  }

  /** 처음 자리 — 콘텐츠 fit(home)으로 다시 앉힌다. */
  homeView() {
    this.camMode = 'home';
    this.zoom = this.ZOOM_MIN;
    this._userMoved = false;
    this.layout();
    return this.zoomState();
  }

  zoomState() {
    const g = this._stageGeom();
    const lim = this._panLimits(this.zoom);
    const v = this._visibleRect();
    let covers = null, visibleCovered = null;
    if (g) {
      const ir = $('office-inner').getBoundingClientRect();
      const e = 0.6;   // 서브픽셀 반올림 여유
      // 축마다: 그림이 무대보다 크면 빈틈없이 덮여야 하고,
      //          작으면(콘텐츠 fit·레터박스) 디자인대로 중앙에 있어야 한다
      const axisOk = (a0, a1, s0, s1) => {
        if (a1 - a0 >= (s1 - s0) - e) return a0 <= s0 + e && a1 >= s1 - e;
        return Math.abs((a0 + a1) / 2 - (s0 + s1) / 2) <= 1.2;
      };
      covers = axisOk(ir.left, ir.right, g.r.left, g.r.right) && axisOk(ir.top, ir.bottom, g.r.top, g.r.bottom);
      // '눈에 보이는 창' 기준 — 상하 드래그로 HUD·드로어 띠까지 쓰더라도 여기는 항상 덮인다
      if (v) visibleCovered = axisOk(ir.left, ir.right, g.r.left, g.r.right) && axisOk(ir.top, ir.bottom, v.top, v.bottom);
    }
    const sr = this._safeRect(g ? g.r : { top: 0, bottom: 0, left: 0, right: 0 }, false);
    return {
      zoom: +this.zoom.toFixed(3),
      pan: { x: +this.pan.x.toFixed(2), y: +this.pan.y.toFixed(2) },
      min: this.ZOOM_MIN, max: this.ZOOM_MAX,
      moved: this._userMoved,
      mode: this.camMode,
      fitScale: +(+this._fitScale || 0).toFixed(4),
      safe: g ? { left: +sr.left.toFixed(1), top: +sr.top.toFixed(1), right: +sr.right.toFixed(1), bottom: +sr.bottom.toFixed(1) } : null,
      content: (() => { try { const c = this._cameraContent(this.camMode === 'manual' ? 'home' : this.camMode);
        return { left: c.left, top: c.top, right: c.right, bottom: c.bottom }; } catch (e) { return null; } })(),
      covers,
      visibleCovered,
      visible: v ? { top: +v.top.toFixed(1), bottom: +v.bottom.toFixed(1), h: +v.h.toFixed(1) } : null,
      gap: this._gap || null,
      stage: g ? { w: +g.r.width.toFixed(1), h: +g.r.height.toFixed(1), innerW: g.w, innerH: g.h } : null,
      limits: lim ? { xMin: +lim.xMin.toFixed(2), xMax: +lim.xMax.toFixed(2),
                      yMin: +lim.yMin.toFixed(2), yMax: +lim.yMax.toFixed(2) } : null,
      baseLimits: (() => { const b = this._panLimits(this.zoom, true);
        return b ? { yMin: +b.yMin.toFixed(2), yMax: +b.yMax.toFixed(2) } : null; })(),
    };
  }

  _autoSeat() {
    // staggered entrance: each actor walks from the spawn to their own desk
    const actors = this.world.actors.actors;
    actors.forEach((a, i) => {
      this.autoSeatAt.push({ id: a.id, at: 0.35 + i * 0.42, done: false });
    });
  }

  _frame(t) {
    if (!this.lastT) this.lastT = t;
    const raw = (t - this.lastT) / 1000;
    this.lastT = t;
    if (!this.paused) {
      const dt = Math.min(0.05, raw);
      if (!this.frozen) {
        this.state.clock += dt;
        this._tick(dt);
      }
      this._expireBubbles();
      this.renderer.draw(this.state);
      // 그림이 늦게 완성되는 경우가 있어 부팅 직후 몇 번 여백 샘을 다시 뜬다
      if (this._fillTicks < 96) {
        this._fillTicks++;
        if (this._fillTicks % 16 === 1) this._sampleStageFill();
      }
      // 백그라운드 복귀·긴 정지 뒤의 첫 프레임은 fps 표본에서 뺀다(평균이 0에 붙는 것 방지)
      if (raw > 0 && raw < 0.25) {
        this.fpsSamples.push(1 / raw);
        if (this.fpsSamples.length > 90) this.fpsSamples.shift();
        this.fps = this.fpsSamples.reduce((s, v) => s + v, 0) / this.fpsSamples.length;
      }
    }
    requestAnimationFrame((tt) => this._frame(tt));
  }

  _tick(dt) {
    const sc = this.speed;
    this.seatCtl.speed = 2.3 * (this.motion ? sc : sc * 0.0001);
    this.seatCtl.update(this.motion ? dt : 0.0000001);
    // P2-C: 회의/협업 모드 — AI 6인이 6인 타원형 단체 테이블 좌석으로 모였다가 돌아간다
    const meet = this.world.map.meeting;
    if (this.meetingOn && meet && meet.assignments) {
      for (const [aid, seatId] of Object.entries(meet.assignments)) {
        const a = this.seatCtl.getActor(aid);
        if (!a) continue;
        if (a.mode === 'idle' && !a.seatId) this.seatCtl.requestSit(aid, seatId);
        else if ((a.mode === 'seated' || a.mode === 'settling') && a.seatId !== seatId) this.seatCtl.requestLeave(aid);
      }
      this._returningFromMeeting = true;
    } else if (this._returningFromMeeting && meet && meet.assignments) {
      let pending = false;
      for (const [aid, ownSeat] of Object.entries(this.world.map.assignments || {})) {
        if (!meet.assignments[aid]) continue;
        const a = this.seatCtl.getActor(aid);
        if (!a) continue;
        if (a.mode === 'seated' && a.seatId === ownSeat) continue;
        pending = true;
        if (a.mode === 'idle' && !a.seatId) this.seatCtl.requestSit(aid, ownSeat);
        else if ((a.mode === 'seated' || a.mode === 'settling') && a.seatId && a.seatId !== ownSeat) this.seatCtl.requestLeave(aid);
      }
      if (!pending) this._returningFromMeeting = false;
    }
    for (const q of this.autoSeatAt) {
      if (q.done) continue;
      if (this.meetingOn && this.world.map.meeting && this.world.map.meeting.assignments[q.id]) { q.done = true; continue; }
      if (this.state.clock >= q.at) {
        q.done = true;
        const seatId = this.world.map.assignments[q.id];
        if (seatId && this.seatCtl.getActor(q.id).mode === 'idle') this.seatCtl.requestSit(q.id, seatId);
      }
    }
    this._tickRoam();
    if (this.chatMode && this.state.clock > this.chatterAt) {
      this.chatterAt = this.state.clock + 7 + Math.random() * 7;
      const pool = Object.values(this.seatCtl.actors).filter(a => a.mode === 'seated');
      if (pool.length) {
        const a = pool[Math.floor(Math.random() * pool.length)];
        const lines = CHATTER[a.id] || CHATTER.pickle;
        this.say(a.id, lines[Math.floor(Math.random() * lines.length)], 3200);
      }
    }
    // keep the roster status dots in sync
    if (!this._rosterAt || this.state.clock - this._rosterAt > 2) {
      this._rosterAt = this.state.clock;
      this.renderRoster();
    }
  }

  /** 자율 순환 — 12~20초마다 한 명씩 일어나 탕비실·복도·정원·단체석으로
   *  산책했다가 잠시 머문 뒤 자기 자리로 돌아와 앉는다.
   *  회의 모드 · 업무 배정(작업중) · 수동 선택 중에는 시작하지 않고,
   *  테스트/스틸 컷(frozen)·모션 OFF 에서도 멈춘다. */
  _tickRoam() {
    if (!this.ready || this.frozen || !this.motion) return;
    if (!this.autoSeatAt.length || !this.autoSeatAt.every(q => q.done)) return;
    const clk = this.state.clock;
    if (this._tour) {
      const ta = this.seatCtl.getActor(this._tour.actorId);
      if (!ta || ta.mode !== 'strolling') this._tour = null;
      return;
    }
    if (this.meetingOn || this._returningFromMeeting) {
      if (this.roamNextAt < clk + 4) this.roamNextAt = clk + 4;
      return;
    }
    if (!this.roamNextAt) this.roamNextAt = clk + 8 + Math.random() * 4;
    if (clk < this.roamNextAt) return;
    this.roamNextAt = clk + 12 + Math.random() * 8;     // 12~20초 간격
    const id = this._pickRoamer(false);
    if (!id) return;
    const spot = this._nextStrollSpot();
    if (!spot) return;
    const res = this.seatCtl.requestStroll(id, [spot]);
    if (!res.ok) return;
    const lines = STROLL_LINES[spot.id] || [];
    if (lines.length) this.say(id, lines[Math.floor(Math.random() * lines.length)], 2400);
  }

  /** 산책 나갈 수 있는 배우 한 명 — 자기 자리에 앉아 있고, 작업중·검토·승인대기가 아니며,
   *  (자율 순환에서는) 사용자가 선택해 둔 배우를 피한다. */
  _pickRoamer(allowSelected) {
    const list = this.world.actors.actors;
    for (let k = 0; k < list.length; k++) {
      const i = (this.roamCursor + k) % list.length;
      const def = list[i];
      const a = this.seatCtl.getActor(def.id);
      if (!a || a.mode !== 'seated' || !a.seatId) continue;
      if (!allowSelected && this.selected === def.id) continue;
      const st = this.state.ui.statuses[def.id];
      if (st && (st.key === 'working' || st.key === 'review' || st.key === 'approve')) continue;
      this.roamCursor = (i + 1) % list.length;
      return def.id;
    }
    return null;
  }

  /** 다음 산책 지점 — 지점을 차례로 돌며 다른 산책자가 서 있는 곳은 건너뛴다 */
  _nextStrollSpot() {
    const n = STROLL_SPOTS.length;
    for (let k = 0; k < n; k++) {
      const sp = STROLL_SPOTS[(this._spotCursor + k) % n];
      const busy = Object.values(this.seatCtl.actors).some(a =>
        a.mode === 'strolling' && a.x != null && Math.hypot(a.x - sp.x, a.y - sp.y) < 1.5);
      if (busy) continue;
      this._spotCursor = (this._spotCursor + k + 1) % n;
      return sp;
    }
    return null;
  }

  /** 업무가 배정되거나 회의가 시작되면 산책 중인 배우를 곧바로 제자리로 돌린다 */
  _recallStroller(actorId) {
    const a = this.seatCtl && this.seatCtl.getActor(actorId);
    if (a && a.mode === 'strolling') this.seatCtl.cancelStroll(actorId);
  }

  /** '산책·모션 확인' — 상단 ... 메뉴(또는 캐릭터 상세 카드)의 버튼.
   *  기다리지 않고 바로 한 명이 일어나 SW·SE·NW·NE 4방향 걷기가 모두 나오는
   *  한 바퀴 동선(MOTION_TOUR)을 걷고 제자리로 돌아와 앉는다. 기본은 피클. */
  motionTour(actorId) {
    if (!this.ready || !this.seatCtl) return { ok: false, reason: 'not_ready' };
    if (!this.motion) this.setMotion(true, this.speed);   // 모션 OFF면 켜서 보여 준다
    let id = actorId || null;
    if (!id) {
      const pick = this.seatCtl.getActor('pickle');
      if (pick && pick.mode === 'seated') id = 'pickle';
      else id = this._pickRoamer(true);
    }
    if (!id) return { ok: false, reason: 'no_actor' };
    const a = this.seatCtl.getActor(id);
    if (!a) return { ok: false, reason: 'unknown_actor' };
    if (a.mode === 'strolling') return { ok: false, reason: 'already_strolling', actorId: id };
    if (a.mode !== 'seated') return { ok: false, reason: 'not_seated', actorId: id, mode: a.mode };
    const res = this.seatCtl.requestStroll(id, MOTION_TOUR);
    if (!res.ok) return res;
    this._tour = { actorId: id, at: this.state.clock };
    this.roamNextAt = this.state.clock + 26;
    if (window.toast) window.toast('산책 시작 — 네 방향 걷기를 보여 드려요');
    this.say(id, '한 바퀴 걷고 올게요! 🚶', 2600);
    return { ok: true, actorId: id, stops: MOTION_TOUR.length, pathLen: res.pathLen };
  }

  _expireBubbles() {
    const now = Date.now();
    for (const [id, b] of Object.entries(this.state.ui.bubbles)) {
      if (b.until && now > b.until) delete this.state.ui.bubbles[id];
    }
  }

  // ------------------------------------------------------------- contract
  setTasks(tasks) {
    const list = Array.isArray(tasks) ? tasks : [];
    const per = {};
    for (const t of list) {
      const id = AI_NAME_TO_ID[t.ai] || null;
      if (!id) continue;
      const st = resolveBadge(t.status);
      const rank = { working: 5, review: 4, approve: 4, error: 6, unknown: 3, waiting: 2, done: 1, cancelled: 0 }[st.key] ?? 0;
      const cur = per[id];
      if (!cur || rank > cur.rank) per[id] = { st, rank, title: t.title };
    }
    for (const a of this.world ? this.world.actors.actors : []) {
      if (!ID_TO_AI_NAME[a.id]) continue;
      if (list.length === 0) { this.state.ui.statuses[a.id] = BADGE.waiting; continue; }
      this.state.ui.statuses[a.id] = per[a.id] ? per[a.id].st : { key: 'idle', label: '업무 없음', color: '#B9C0CC' };
    }
    this._tasks = list;
    // 업무가 들어오면 산책 중이던 담당자는 자리로 돌아간다
    for (const id of Object.keys(ID_TO_AI_NAME)) {
      const st = this.state.ui.statuses[id];
      if (st && (st.key === 'working' || st.key === 'review' || st.key === 'approve')) this._recallStroller(id);
    }
    // 회의/협업 상태: 검토·승인대기 업무가 3인 이상에게 몰리면 단체 테이블로 모인다
    if (list.length) {
      const rev = Object.keys(ID_TO_AI_NAME).filter(id => {
        const st = this.state.ui.statuses[id];
        return st && (st.key === 'review' || st.key === 'approve');
      }).length;
      this.setMeeting(rev >= 3);
    }
    this.renderRoster();
    this.drawDetail();
  }

  setStatus(actorId, status) {
    const st = resolveBadge(status);
    this.state.ui.statuses[actorId] = st;
    if (st && (st.key === 'working' || st.key === 'review' || st.key === 'approve')) this._recallStroller(actorId);
    this.renderRoster();
  }

  signal(kind, data = {}) {
    switch (kind) {
      case 'sync-fail':
        this.setStatus('pickle', BADGE.error);
        this.say('pickle', '업무대장 연결을 다시 확인할게요', 3600);
        break;
      case 'sync-ok':
        this.setStatus('pickle', BADGE.working);
        this.say('pickle', '업무대장 연결됐어요', 2600);
        break;
      case 'focused':
        if (data.actorId) this.setStatus(data.actorId, BADGE.working);
        break;
      case 'meeting':
        this.setMeeting(data.on !== false);
        break;
      case 'order': {
        this.say('pickle', '새 업무 지시를 접수했어요 🥒', 3600);
        const id = AI_NAME_TO_ID[data.ai] || 'pickle';
        this.setStatus(id, BADGE.working);
        if (id !== 'pickle') this.say(id, '맡은 업무 시작할게요', 3000);
        break;
      }
      default:
        break;
    }
  }

  taskDiff(prev, next) {
    if (!prev || !next) return;
    const keyOf = (s) => {
      const t = String(s || '');
      if (/완료|done|complete/.test(t)) return 'done';
      if (/진행|working/.test(t)) return 'run';
      if (/검토|review/.test(t)) return 'review';
      return 'wait';
    };
    // the work store passes a {id: statusKey} map; a task array is accepted too
    const before = Array.isArray(prev) ? new Map(prev.map(t => [t.id, keyOf(t.status)])) : new Map(Object.entries(prev));
    for (const t of next) {
      const was = before.get(t.id);
      if (was !== undefined && was !== 'done' && keyOf(t.status) === 'done') {
        const id = AI_NAME_TO_ID[t.ai];
        if (id) {
          this.setStatus(id, BADGE.done);
          this.say(id, '완료했어요 🎉', 4200);
        }
      }
    }
  }

  say(actorId, text, ms = 3000) {
    if (!text) return;
    const live = Object.keys(this.state.ui.bubbles).length;
    if (live >= 4 && !this.state.ui.bubbles[actorId]) return;
    this.state.ui.bubbles[actorId] = { text: String(text).slice(0, 80), until: Date.now() + ms };
  }

  goSeat(actorId) {
    const a = this.seatCtl.getActor(actorId);
    if (a && a.mode === 'strolling') { this.seatCtl.cancelStroll(actorId); return { ok: true, returning: true }; }
    const seatId = this.world.map.assignments[actorId];
    if (!seatId) return { ok: false, reason: 'no_assignment' };
    return this.seatCtl.requestSit(actorId, seatId);
  }

  /** 회의/협업 상태: AI 6인을 6인 타원형 단체 테이블(graph.map.meeting)로 모은다/돌려보낸다 */
  setMeeting(on) {
    const next = !!on;
    if (next && this.world && this.world.map.meeting && this.world.map.meeting.assignments) {
      // 회의 시작 — 산책 중인 참석자는 곧바로 돌아와 단체석으로 향한다
      for (const aid of Object.keys(this.world.map.meeting.assignments)) this._recallStroller(aid);
    }
    if (!next && this.meetingOn) this._returningFromMeeting = true;
    this.meetingOn = next;
    return this.meetingOn;
  }
  isMeeting() { return !!this.meetingOn; }

  leaveSeat(actorId) {
    const a = this.seatCtl.getActor(actorId);
    if (a && a.mode === 'strolling') { this.seatCtl.cancelStroll(actorId); return { ok: true, returning: true }; }
    return this.seatCtl.requestLeave(actorId);
  }

  sitAll() {
    const out = {};
    for (const a of this.world.actors.actors) {
      const seatId = this.world.map.assignments[a.id];
      if (!seatId) continue;
      const cur = this.seatCtl.getActor(a.id);
      if (cur && cur.mode === 'strolling') { this.seatCtl.cancelStroll(a.id); out[a.id] = { ok: true, returning: true }; continue; }
      out[a.id] = this.seatCtl.requestSit(a.id, seatId);
    }
    return out;
  }

  standAll() {
    const out = {};
    for (const a of this.world.actors.actors) {
      const cur = this.seatCtl.getActor(a.id);
      if (cur && cur.mode === 'strolling') { this.seatCtl.cancelStroll(a.id); out[a.id] = { ok: true, returning: true }; continue; }
      out[a.id] = this.seatCtl.requestLeave(a.id);
    }
    return out;
  }

  select(actorId) {
    this.selected = this.selected === actorId ? null : actorId;
    this.state.ui.selected = this.selected;
    this.renderRoster();
    // 피클은 총괄 카드가 상세를 대신한다 — 카드를 먼저 띄운 뒤 상세를 그려야 겹치지 않는다
    if (this.selected === 'pickle' && window.MYAIOFFICE_V9 && window.MYAIOFFICE_V9.picklePop) {
      try { window.MYAIOFFICE_V9.picklePop(); } catch (e) {}
    }
    this.drawDetail();
    for (const cb of this.selectHandlers) { try { cb(this.selected); } catch (e) {} }
    if (this.selected) {
      const def = this.world.actors.actors.find(a => a.id === this.selected);
      const st = this.state.ui.statuses[this.selected];
      this.say(this.selected, st && st.key !== 'idle' ? st.label + ' 상태예요' : '부르셨어요?', 2200);
      const def2 = this._detailText(def);
      return def2;
    }
    return null;
  }

  onSelect(cb) { this.selectHandlers.push(cb); }

  summary() {
    const c = { work: 0, waiting: 0, rest: 0, done: 0 };
    for (const id of Object.keys(ID_TO_AI_NAME)) {
      const st = this.state.ui.statuses[id];
      if (!st) continue;
      if (st.key === 'working' || st.key === 'review' || st.key === 'approve') c.work++;
      else if (st.key === 'done') c.done++;
      else if (st.key === 'waiting' || st.key === 'idle') c.waiting++;
      else c.rest++;
    }
    return c;
  }

  setPreset(id, persist = true) {
    this.applyPreset(id, false);
    if (persist) { try { localStorage.setItem('office_tod', id); } catch (e) {} }
    return id;
  }

  applyPreset(id, silent) {
    const valid = (this.world.environments.presets || []).some(p => p.id === id);
    this.state.preset = valid ? id : 'am';
    document.querySelectorAll('#tod-bar button[data-tod], #tod-seg button[data-tod]').forEach(b => {
      b.setAttribute('aria-checked', b.dataset.tod === this.state.preset ? 'true' : 'false');
    });
    const inner = $('office-inner');
    if (inner) inner.setAttribute('data-tod', this.state.preset);
    // 여백 메움 띠도 같은 틴트를 받아야 밤·비에서도 그림과 이어져 보인다
    document.querySelectorAll('.office-bleed').forEach(el => el.setAttribute('data-tod', this.state.preset));
    if (!silent && this.renderer) { this.renderer.draw(this.state); this._sampleStageFill(); }
  }

  getPreset() { return this.state.preset; }

  setChatMode(on) {
    this.chatMode = !!on;
    const btn = $('chat-toggle');
    const label = $('chat-state');
    if (btn) btn.setAttribute('aria-pressed', this.chatMode ? 'true' : 'false');
    if (label) label.textContent = this.chatMode ? 'ON' : 'OFF';
    try { localStorage.setItem('office_chat_mode', this.chatMode ? '1' : '0'); } catch (e) {}
    if (this.chatMode) {
      this.chatterAt = this.state.clock + 0.8;
      this.say('pickle', '수다모드 켰어요. 다들 이야기해요 🥒', 3000);
    } else {
      this.state.ui.bubbles = {};
    }
    return this.chatMode;
  }

  setMotion(on, speed) {
    if (on !== undefined) this.motion = !!on;
    if (speed) this.speed = Number(speed) || 1;
    try {
      localStorage.setItem('office_motion', this.motion ? '1' : '0');
      localStorage.setItem('office_speed', String(this.speed));
    } catch (e) {}
    const btn = $('motion-toggle');
    if (btn) {
      btn.setAttribute('aria-pressed', this.motion ? 'true' : 'false');
      btn.textContent = this.motion ? '🎞️ 모션 ON' : '⏸ 모션 OFF';
    }
    document.querySelectorAll('#speed-seg button[data-speed]').forEach(b => {
      b.setAttribute('aria-checked', Number(b.dataset.speed) === this.speed ? 'true' : 'false');
    });
  }

  // -------------------------------------------------------------- UI glue
  _bindUI() {
    const canvas = this.canvas;
    canvas.style.pointerEvents = 'auto';
    // 캐릭터 탭은 click 이 아니라 포인터 제스처가 판정한다 — 드래그·핀치 뒤에
    // click 이 따라오면 상세 시트가 잘못 열리기 때문이다(_onStageTap).
    canvas.addEventListener('pointermove', (ev) => {
      if (ev.pointerType !== 'mouse' || this._gesture) return;
      const p = pointerToLogical(ev, canvas);
      canvas.style.cursor = this.renderer.hitTest(this.state, p) ? 'pointer' : 'default';
    });
    this._bindStageGestures();

    const chat = $('chat-toggle');
    if (chat) chat.addEventListener('click', () => {
      this.setChatMode(!this.chatMode);
      if (window.toast) window.toast(this.chatMode ? '수다모드 ON — 캐릭터들이 이야기해요' : '수다모드 OFF');
    });

    // 상단 ... 메뉴(더보기 시트)의 '산책·모션 확인' 버튼
    const strollBtn = $('stroll-btn');
    if (strollBtn) strollBtn.addEventListener('click', () => {
      const r = this.motionTour();
      if (!r || !r.ok) {
        if (window.toast) window.toast(r && r.reason === 'already_strolling' ? '이미 산책 중이에요 — 곧 돌아옵니다' : '지금은 자리에 앉은 캐릭터가 없어 산책을 시작할 수 없어요');
        return;
      }
      // 시트가 사무실을 가리지 않게 닫아 두고 걷는 모습을 보여 준다
      const close = $('sheet-close');
      if (close && close.click) close.click();
    });

    const bar = $('tod-bar');
    if (bar) bar.addEventListener('click', (ev) => {
      const b = ev.target.closest('button[data-tod]');
      if (!b) return;
      const v = b.dataset.tod;
      if (v === 'auto') { this.setAutoTod(); if (window.toast) window.toast('배경이 현재 날씨·시간대를 따라가요'); }
      else { this.autoTod = false; this.setPreset(v); if (window.toast) window.toast('배경을 ' + ({ am: '오전', pm: '오후', night: '밤', rain: '비', snow: '눈' }[v]) + '(으)로 고정했어요'); }
    });

    const m = $('motion-toggle');
    if (m) m.addEventListener('click', () => { this.setMotion(!this.motion, this.speed); if (window.toast) window.toast(this.motion ? '모션 ON' : '모션 OFF — 정지 화면'); });
    const seg = $('speed-seg');
    if (seg) seg.addEventListener('click', (ev) => {
      const b = ev.target.closest('button[data-speed]');
      if (!b) return;
      this.setMotion(true, Number(b.dataset.speed));
      if (window.toast) window.toast('모션 속도 ' + b.dataset.speed + 'x');
    });

    // zoom / immersive — 버튼도 제스처와 같은 zoom·pan 상태를 쓴다
    document.querySelectorAll('.zoomctl button[data-z]').forEach(btn => {
      btn.addEventListener('click', () => {
        const z = btn.dataset.z;
        if (z === 'fs') { this.toggleImmersive(); return; }
        const inner = $('office-inner');
        if (inner) inner.classList.remove('is-gesture');   // 버튼은 부드럽게
        const next = z === 'in' ? Math.min(this.ZOOM_MAX, this.zoom + 0.2)
                                : Math.max(this.ZOOM_MIN, this.zoom - 0.2);
        if (next <= this.ZOOM_MIN + 1e-6) this.resetView();
        else this.setZoom(next);
      });
    });
    const exit = $('imm-exit-btn');
    if (exit) exit.addEventListener('click', () => this.toggleImmersive(false));

    let layoutTimer = null;
    const relayout = () => {
      clearTimeout(layoutTimer);
      layoutTimer = setTimeout(() => this.layout(), 90);
    };
    window.addEventListener('resize', relayout);
    window.addEventListener('orientationchange', relayout);
    document.addEventListener('fullscreenchange', relayout);
    // 업무 보드 내리기/올리기처럼 창 크기와 무관하게 무대 상자가 바뀔 때도 다시 맞춘다
    if (window.ResizeObserver) {
      const st = $('office-stage');
      if (st) {
        this._stageRO = new ResizeObserver(() => {
          if (this._layoutRaf) return;
          this._layoutRaf = requestAnimationFrame(() => { this._layoutRaf = 0; this.layout(); });
        });
        this._stageRO.observe(st);
      }
    }

    document.addEventListener('visibilitychange', () => {
      this.paused = document.hidden;
      this.lastT = 0;
    });

    // saved prefs
    try {
      const mo = localStorage.getItem('office_motion');
      const sp = Number(localStorage.getItem('office_speed') || '1');
      this.motion = mo === null ? true : mo === '1';
      if ([0.5, 1, 1.5].includes(sp)) this.speed = sp;
    } catch (e) {}
    this.setMotion(this.motion, this.speed);
    if (localStorage.getItem('office_tod') && localStorage.getItem('office_tod') !== 'auto') {
      this.applyPreset(localStorage.getItem('office_tod'), true);
    } else {
      this.autoTod = true;
    }
  }

  // -------------------------------------------------- 무대 제스처 (D6)
  //  한 손가락 드래그 → 팬 · 두 손가락 핀치(1.0~2.4배, 중심점 고정) → 줌
  //  두 번 탭 → zoom 1·pan 0 리셋 · 임계값(6px) 이상 움직이면 탭이 아니라 팬
  _bindStageGestures() {
    const stage = $('office-stage');
    const inner = $('office-inner');
    if (!stage || !inner || stage.__gestureBound) return;
    stage.__gestureBound = true;
    const DRAG_PX = 6;          // 이보다 적게 움직이면 탭
    const TAP_MS = 1200;        // 이보다 오래 누르고 있으면 탭 아님(느린 탭은 살린다)
    const DBL_MS = 340;         // 두 번 탭 간격
    const DBL_PX = 32;          // 두 번 탭 위치 허용 오차

    const freeze = (on) => inner.classList.toggle('is-gesture', !!on);
    const two = () => { const it = [...this._ptrs.values()]; return it.length >= 2 ? [it[0], it[1]] : null; };

    const beginPinch = () => {
      const g = this._stageGeom();
      const p = two();
      if (!g || !p) return;
      this._gesture = {
        kind: 'pinch',
        z0: this.zoom,
        pan0: { x: this.pan.x, y: this.pan.y },
        d0: Math.max(1, Math.hypot(p[0].x - p[1].x, p[0].y - p[1].y)),
        mid0: { x: (p[0].x + p[1].x) / 2, y: (p[0].y + p[1].y) / 2 },
        c: { x: g.cx, y: g.cy },
      };
      freeze(true);
    };

    stage.addEventListener('pointerdown', (ev) => {
      if (ev.pointerType === 'mouse' && ev.button !== 0) return;
      // pointerup을 놓친 유령 포인터가 남아 있으면 다음 한 손가락 터치가 핀치로 읽힌다
      if (ev.isPrimary) this._ptrs.clear();
      this._ptrs.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
      try { stage.setPointerCapture(ev.pointerId); } catch (e) {}
      if (this._tapTimer) { clearTimeout(this._tapTimer); this._tapTimer = null; }
      if (this._ptrs.size === 1) {
        this._gesture = { kind: 'tap', id: ev.pointerId, x0: ev.clientX, y0: ev.clientY,
                          lx: ev.clientX, ly: ev.clientY, moved: false, t0: performance.now() };
      } else if (this._ptrs.size === 2) {
        beginPinch();
      }
    });

    stage.addEventListener('pointermove', (ev) => {
      const p = this._ptrs.get(ev.pointerId);
      if (!p) return;
      p.x = ev.clientX;
      p.y = ev.clientY;
      const g = this._gesture;
      if (!g) return;
      if (g.kind === 'pinch') {
        const pp = two();
        if (!pp) return;
        const d = Math.max(1, Math.hypot(pp[0].x - pp[1].x, pp[0].y - pp[1].y));
        const mid = { x: (pp[0].x + pp[1].x) / 2, y: (pp[0].y + pp[1].y) / 2 };
        const z = Math.max(this.ZOOM_MIN, Math.min(this.ZOOM_MAX, g.z0 * (d / g.d0)));
        // 처음 핀치 중심점 아래에 있던 그림이 현재 중심점으로 따라오게 한다
        const relX = (g.mid0.x - g.c.x - g.pan0.x) / g.z0;
        const relY = (g.mid0.y - g.c.y - g.pan0.y) / g.z0;
        this.zoom = z;
        this.pan.x = mid.x - g.c.x - z * relX;
        this.pan.y = mid.y - g.c.y - z * relY;
        this.camMode = 'manual';
        this._userMoved = true;
        this.scheduleStage();
        if (ev.cancelable) ev.preventDefault();
        return;
      }
      if (g.kind === 'tap') {
        if (!g.moved) {
          if (Math.hypot(ev.clientX - g.x0, ev.clientY - g.y0) < DRAG_PX) return;
          g.moved = true;
          g.lx = ev.clientX;
          g.ly = ev.clientY;
          freeze(true);
        }
        const mx = ev.clientX - g.lx, my = ev.clientY - g.ly;
        g.lx = ev.clientX;
        g.ly = ev.clientY;
        this.pan.x += mx;
        this.pan.y += my;
        this.camMode = 'manual';
        this._userMoved = true;
        this.scheduleStage();
        if (ev.cancelable) ev.preventDefault();
      }
    });

    const endPointer = (ev) => {
      this._ptrs.delete(ev.pointerId);
      const g = this._gesture;
      if (!g) return;
      if (g.kind === 'pinch') {
        if (this._ptrs.size === 1) {
          // 한 손가락이 남으면 그 지점부터 팬을 이어간다(탭으로 오인하지 않는다)
          const left = [...this._ptrs.values()][0];
          this._gesture = { kind: 'tap', id: ev.pointerId, x0: left.x, y0: left.y,
                            lx: left.x, ly: left.y, moved: true, t0: performance.now() };
        } else {
          this._gesture = null;
          freeze(false);
        }
        return;
      }
      this._gesture = null;
      freeze(false);
      this.applyStage();          // 제스처 중 미뤄 둔 변환을 확정한다
      if (!g.moved && performance.now() - g.t0 < TAP_MS) this._onStageTap(ev, DBL_MS, DBL_PX);
    };
    stage.addEventListener('pointerup', endPointer);
    stage.addEventListener('pointercancel', (ev) => {
      // 취소된 포인터는 탭이 아니다 — 남은 손가락으로 팬을 이어가고 변환은 확정한다
      if (this._gesture) this._gesture.moved = true;
      endPointer(ev);
    });
  }

  /** 탭 판정: 두 번 탭이면 확대·이동 리셋, 한 번 탭이면 캐릭터 선택
   *  확대·이동된 상태에서는 270ms 기다려 두 번째 탭을 확인한다(첫 탭이 곧바로
   *  상세 시트를 열어버리면 두 번 탭이 그 위에 겹치기 때문). */
  _onStageTap(ev, dblMs = 340, dblPx = 32) {
    const now = performance.now();
    const zoomed = this.zoom > this.ZOOM_MIN + 1e-6 || this._userMoved || this.camMode === 'manual';
    const last = this._lastTap;
    const isDouble = !!(last && now - last.t < dblMs &&
                        Math.hypot(ev.clientX - last.x, ev.clientY - last.y) < dblPx);
    if (isDouble) {
      this._lastTap = null;
      if (this._tapTimer) { clearTimeout(this._tapTimer); this._tapTimer = null; }
      if (zoomed) {
        this.resetView();
        if (window.toast) window.toast('화면을 원래대로 돌렸어요');
      }
      // 확대 전 두 번 탭은 선택을 유지한다(두 번째 탭이 select를 다시 불러 해제되던 문제)
      return;
    } else {
      this._lastTap = { t: now, x: ev.clientX, y: ev.clientY };
    }
    const fire = () => { this._tapTimer = null; this._tapSelect(ev); };
    if (zoomed) this._tapTimer = setTimeout(fire, 270);
    else fire();
  }

  _tapSelect(ev) {
    if (!this.renderer) return;
    const p = pointerToLogical(ev, this.canvas);
    const id = this.renderer.hitTest(this.state, p);
    if (id) this.select(id);
    else if (this.selected) this.select(this.selected);
  }

  toggleImmersive(on) {
    const office = $('office');
    const active = on === undefined ? !office.classList.contains('is-imm') : on;
    office.classList.toggle('is-imm', active);
    const ex = $('imm-exit');
    if (ex) ex.hidden = !active;
    if (!document.fullscreenElement && active) {
      if (office.requestFullscreen) office.requestFullscreen().catch(() => {});
    } else if (document.fullscreenElement && !active) {
      document.exitFullscreen().catch(() => {});
    }
    setTimeout(() => this.layout(), 80);
  }

  autoApply() {
    if (!this.autoTod) return;
    const k = new Date(Date.now() + (9 * 60 + new Date().getTimezoneOffset()) * 60000);
    const h = k.getHours();
    let id = h >= 6 && h < 11 ? 'am' : h >= 11 && h < 18 ? 'pm' : 'night';
    try {
      const w = JSON.parse(localStorage.getItem('office_weather_v1') || 'null');
      if (w && typeof w.code === 'number') {
        if ((w.code >= 51 && w.code <= 67) || (w.code >= 80 && w.code <= 82) || (w.code >= 95 && w.code <= 99)) id = 'rain';
        else if ((w.code >= 71 && w.code <= 77) || w.code === 85 || w.code === 86) id = 'snow';
      }
    } catch (e) {}
    this.applyPreset(id, true);
    const top = $('tod-now-top');
    if (top) top.textContent = '자동 · ' + ({ am: '오전', pm: '오후', night: '밤', rain: '비', snow: '눈' }[id]);
  }

  renderRoster() {
    const box = $('office-roster');
    if (!box || !this.world) return;
    const st = this.state.ui.statuses;
    // 2초마다 버튼을 새로 만들면 누르는 도중 DOM이 교체돼 탭이 사라진다(A9).
    // 선택·상태가 그대로면 다시 그리지 않는다.
    const sig = JSON.stringify([this.selected, this.world.actors.actors.map(a => {
      const s = st[a.id]; return s ? [s.key, s.label] : 0;
    })]);
    if (sig === this._rosterSig && box.childElementCount) return;
    this._rosterSig = sig;
    box.innerHTML = '';
    for (const a of this.world.actors.actors) {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'roster';
      b.setAttribute('data-actor', a.id);
      b.setAttribute('aria-pressed', this.selected === a.id ? 'true' : 'false');
      const s = st[a.id];
      const cls = !s ? 'idle' : (s.key === 'working' || s.key === 'review' || s.key === 'approve') ? 'work'
        : (s.key === 'done') ? 'work' : (s.key === 'error') ? 'rest' : 'idle';
      b.innerHTML = '<img src="' + a.portrait + '" alt=""><span>' + a.displayName + '</span>'
        + '<span class="rd ' + cls + '" title="' + (s ? s.label : '상태 없음') + '"></span>';
      b.addEventListener('click', () => this.select(a.id));
      box.appendChild(b);
    }
  }

  _detailText(def) {
    if (!def) return '';
    const tasks = (this._tasks || []).filter(t => AI_NAME_TO_ID[t.ai] === def.id);
    return { def, tasks };
  }

  drawDetail() {
    const box = $('office-detail');
    if (!box) return;
    if (!this.selected) { box.hidden = true; return; }
    // 피클은 총괄 카드(pkpop)가 상세를 대신한다 — 두 시트가 겹치지 않게
    const pop = $('pickle-pop');
    if (this.selected === 'pickle' && pop && !pop.hidden) { box.hidden = true; return; }
    const def = this.world.actors.actors.find(a => a.id === this.selected);
    const st = this.state.ui.statuses[this.selected];
    const tasks = (this._tasks || []).filter(t => AI_NAME_TO_ID[t.ai] === def.id);
    const seat = this.seatCtl.seatOfActor(def.id);
    const act = this.seatCtl.getActor(def.id);
    const strolling = !!(act && act.mode === 'strolling');
    const esc = window.esc || ((s) => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])));
    const cls = !st ? '' : (st.key === 'working' || st.key === 'review' || st.key === 'approve') ? 'run'
      : st.key === 'done' ? 'done' : 'review';
    let html = '<div class="od-top"><b>' + esc(def.displayName) + '</b><span>' + esc(def.role || '') + '</span>'
      + '<span class="od-st ' + cls + '">' + esc(st ? st.label : '상태 없음') + '</span>'
      + '<button type="button" class="od-x" id="od-close" aria-label="닫기">✕</button></div>'
      + '<div class="od-line muted">' + (strolling ? '산책 중 · 사무실 한 바퀴 걷는 중'
          : seat ? '착석 · ' + esc((this.world.map.zones.find(z => z.id === seat.zone) || {}).label || '') : '자리 비움') + '</div>';
    if (tasks.length) {
      html += '<ul class="od-list">' + tasks.slice(0, 6).map(t =>
        '<li><span class="od-st ' + (/진행|검토|승인/.test(t.status || '') ? 'run' : /완료/.test(t.status || '') ? 'done' : '') + '">'
        + esc(t.status || '대기') + '</span> <span>' + esc(t.title || '') + '</span></li>').join('') + '</ul>';
    } else {
      html += '<div class="od-line muted" style="margin-top:4px">배정된 업무가 없어요.</div>';
    }
    html += '<div class="od-row"><button type="button" class="btn od-stroll" data-stroll="' + esc(def.id) + '"'
      + (act && act.mode === 'seated' ? '' : ' disabled') + '>🚶 산책·모션 확인</button></div>';
    box.innerHTML = html;
    box.hidden = false;
    const x = $('od-close');
    if (x) x.addEventListener('click', () => this.select(this.selected));
    const sb = box.querySelector('[data-stroll]');
    if (sb) sb.addEventListener('click', () => { this.motionTour(sb.getAttribute('data-stroll')); this.drawDetail(); });
  }

  // ------------------------------------------------------------- test API
  seatChecks(actorId) {
    const built = this.renderer.lastBuild;
    const actor = this.seatCtl.getActor(actorId);
    const def = this.world.actors.actors.find(a => a.id === actorId);
    const u = built && built.byId.get('actor:' + actorId);
    const seat = actor.seatId ? this.seatCtl.getSeat(actor.seatId) : this.seatCtl.getSeat(this.state.actors[actorId].targetSeat);
    const res = { actorId, seatId: actor.seatId, pose: u && u.poseId, pass: false };
    if (!u || !seat) { res.error = 'no unit/seat'; return res; }
    res.anchor = [u.drawRect.x + u.pose.anchor[0] * def.scale, u.drawRect.y + u.pose.anchor[1] * def.scale];
    res.contact = [seat.contact.x, seat.contact.y];
    res.floatingPx = Math.hypot(res.anchor[0] - seat.contact.x, res.anchor[1] - seat.contact.y);
    res.seatSlipPx = Math.hypot(actor.x - seat.ground.x, actor.y - seat.ground.y);
    res.duplicateRender = built.units.filter(x => x.kind === 'actor' && x.actorId === actorId).length - 1;
    res.cycles = built.cycles.length;
    const inst = seat.furnitureId;
    const idx = (id) => built.orderIndex.get(id);
    // P2-C: 좌석 그룹 순서(카탈로그 variant.order)를 그대로 검사한다 — 의자(등받이·좌판·팔걸이) 뒤 → 캐릭터 → 책상/테이블 앞
    // (2026-12-20) 의자 레이어 규칙: chair 파츠는 감싸는 좌석의 배우보다 먼저(뒤) — 팔걸이가 캐릭터 위로 올라오지 않게
    const finst = this.world.map.furniture.find(f => f.id === inst) || {};
    const fdef = this.world.catalog.defs.find(d => d.id === finst.defId);
    const variant = fdef && fdef.variants[finst.facing];
    const seq = (variant?.order || []).map(o => {
      if (!o.startsWith('actor:')) return { id: inst + ':' + o, k: idx(inst + ':' + o) };
      if (o.slice(6) === seat.slotId) return { id: 'actor:' + actorId, k: idx('actor:' + actorId) };
      return null;
    }).filter(Boolean);
    res.order = seq.map(s => s.k);
    const ai = idx('actor:' + actorId);
    const myPos = seq.findIndex(s => s.id === 'actor:' + actorId);
    res.orderOK = myPos >= 0 ? (
      seq.every((s, k) => s.id === 'actor:' + actorId ? true : (k < myPos ? s.k < ai : s.k > ai)) &&
      seq.every((s, k) => k === 0 ? s.k >= 0 : s.k > seq[k - 1].k)
    ) : false;
    // foot exposure: opaque actor pixels below the seat's floor line not covered by a front layer.
    // (2026-12-20) v93 피클 sit 은 hip anchor(162) 아래로 몸통이 좌석 안에 들어가는 'sink' 를 가진다 —
    // 침몰분(sitSinkPx)은 의도된 것이라 검사선을 hip line 이 아니라 좌석 바닥선(screenGround.y)에 둔다.
    const fbPose = u.pose && u.pose.src ? this.renderer.getFrameBounds(u.pose.src, 0) : null;
    res.sitSinkPx = fbPose ? Math.max(0, +((u.drawRect.y + (fbPose.maxY + 1) * def.scale) - seat.contact.y).toFixed(2)) : 0;
    const ac = this.renderer.actorLayer(this.state, actorId);
    const oc = this.renderer.occluderLayer(this.state, actorId);
    const A = ac.getContext('2d', { willReadFrequently: true }).getImageData(0, 0, 1200, 800).data;
    const O = oc.getContext('2d', { willReadFrequently: true }).getImageData(0, 0, 1200, 800).data;
    let exposed = 0;
    const y0 = Math.min(799, Math.max(0, Math.floor(seat.screenGround.y + 1.5)));  // 좌석 바닥선 + 안티에일리어싱 여유 1.5px
    for (let y = y0; y < 800; y++) {
      for (let x = 0; x < 1200; x++) {
        const i = (y * 1200 + x) * 4;
        if (A[i + 3] > 40 && O[i + 3] <= 40) exposed++;
      }
    }
    res.footExposurePx = exposed;
    // (2026-12-20) 의자 가림 검사 — 같은 좌석(그룹)의 chair 파츠(등받이·좌판·팔걸이)가 배우보다 늦게(앞에)
    // 그려져 배우의 불투명 픽셀을 덮은 수. 0 이어야 팔걸이·좌판이 캐릭터 위로 뜨지 않는다.
    // (이웃 스툴처럼 다른 가구와의 깊이 겹침은 일반 깊이 정렬 결과라 여기서 세지 않는다)
    const ca = built.orderIndex.get('actor:' + actorId);
    // (2026-12-20) renderer.normalizeSeatGroupOrder 와 같은 규칙으로 센다 — 이 배우의 좌석을 감싸는(coversSlots)
    // chair 파츠만 '가림'으로 본다. 다른 좌석을 감싸는 의자(단체 테이블 근거리 의자 등)가 원거리 배우와 겹치는 것은
    // 일반 깊이 정렬 결과다(아래 이웃 스툴 주석과 같은 이유).
    const seatSlotIds = (variant?.slots || []).map(s => s.id);
    const chairCovers = (pd) => (pd && (pd.coversSlots || (seatSlotIds.length === 1 ? seatSlotIds : []))) || [];
    const ch = this.renderer.renderLayerCanvas(this.state, x => x.kind === 'part' && x.role === 'chair' &&
      x.groupId === u.groupId && built.orderIndex.get(x.id) > ca && chairCovers(x.part).includes(seat.slotId));
    const C = ch.getContext('2d', { willReadFrequently: true }).getImageData(0, 0, 1200, 800).data;
    let chairCover = 0;
    for (let i = 0; i < A.length; i += 4) if (A[i + 3] > 40 && C[i + 3] > 40) chairCover++;
    res.chairCoverPx = chairCover;
    res.pass = u.poseId === 'sit' && res.duplicateRender === 0 && res.floatingPx <= 2.0 && res.orderOK &&
               res.cycles === 0 && res.footExposurePx === 0 && res.chairCoverPx === 0 && res.seatSlipPx <= 1e-6;
    return res;
  }

  exitChecks(actorId) {
    const actor = this.seatCtl.getActor(actorId);
    const sp = this.seatCtl.spawns.get(actorId);
    const built = this.renderer.lastBuild;
    const res = { actorId, mode: actor.mode, pose: actor.pose, seatId: actor.seatId };
    // reservations·entryReservations 는 Map 이다 — Object.values 로는 늘 [] 이 나와
    // 이 검사가 아무것도 보지 못했다(A14)
    res.reservationCleared = ![...this.seatCtl.reservations.values()].includes(actorId) &&
                             ![...this.seatCtl.entryReservations.values()].includes(actorId);
    res.atSpawn = Math.hypot(actor.x - sp.x, actor.y - sp.y) < 1e-6;
    res.duplicateRender = built.units.filter(x => x.kind === 'actor' && x.actorId === actorId).length - 1;
    res.pass = actor.mode === 'idle' && actor.pose === 'idle' && actor.seatId === null &&
               res.reservationCleared && res.atSpawn && res.duplicateRender === 0;
    return res;
  }

  stepUntil(pred, maxSteps = 900, dt = 1 / 60) {
    let n = 0;
    while (!pred() && n < maxSteps) {
      this.state.clock += dt;
      this.seatCtl.update(dt);
      n++;
    }
    return n;
  }

  runSitLeaveTest(cycles = 20, actorIds = null) {
    const ids = actorIds || this.world.actors.actors.map(a => a.id);
    const prevFrozen = this.frozen;
    this.frozen = true;
    const t0 = performance.now();
    const log = [];
    let pass = 0, total = 0;
    const agg = { floating: 0, footExposure: 0, duplicateRender: 0, orderFail: 0, cyclesFail: 0, requestFail: 0, exitFail: 0, slip: 0 };
    for (const id of ids) {
      const actor = this.seatCtl.getActor(id);
      const seatId = this.world.map.assignments[id];
      for (let c = 0; c < cycles; c++) {
        total++;
        if (actor.mode !== 'idle') {
          this.seatCtl.requestLeave(id);
          this.stepUntil(() => actor.mode === 'idle', 1200);
        }
        const sp = this.seatCtl.spawns.get(id);
        actor.x = sp.x; actor.y = sp.y; actor.path = []; actor.pathIndex = 0;
        const req = this.seatCtl.requestSit(id, seatId);
        const stepsIn = req.ok ? this.stepUntil(() => actor.mode === 'seated', 1500) : -1;
        this.renderer.draw(this.state);
        const s1 = this.seatChecks(id);
        for (let k = 0; k < 6; k++) { this.state.clock += 1 / 60; this.seatCtl.update(1 / 60); }
        this.renderer.draw(this.state);
        const s2 = this.seatChecks(id);
        const lv = this.seatCtl.requestLeave(id);
        const stepsOut = lv.ok ? this.stepUntil(() => actor.mode === 'idle', 1500) : -1;
        this.renderer.draw(this.state);
        const ex = this.exitChecks(id);
        const ok = req.ok && lv.ok && s1.pass && s2.pass && ex.pass;
        if (s2.floatingPx > 2) agg.floating++;
        if (s2.footExposurePx > 0) agg.footExposure++;
        if (s2.duplicateRender !== 0 || ex.duplicateRender !== 0) agg.duplicateRender++;
        if (!s2.orderOK) agg.orderFail++;
        if (s2.cycles !== 0) agg.cyclesFail++;
        if (s2.seatSlipPx > 1e-6) agg.slip++;
        if (!req.ok || stepsIn < 0) agg.requestFail++;
        if (!lv.ok || stepsOut < 0 || !ex.pass) agg.exitFail++;
        if (ok) pass++;
        log.push({ actorId: id, cycle: c + 1, pass: ok, req: req.reason || null, lv: lv.reason || null,
          stepsIn, stepsOut, floatingPx: +s2.floatingPx.toFixed(3), footExposurePx: s2.footExposurePx,
          duplicateRender: s2.duplicateRender, orderOK: s2.orderOK, cycles: s2.cycles,
          slip: +s2.seatSlipPx.toFixed(6), exit: { mode: ex.mode, atSpawn: ex.atSpawn, resCleared: ex.reservationCleared } });
      }
    }
    // reservation guarantee on one seat (dummy double booking)
    const occ = this.occupancyTest();
    this.renderer.draw(this.state);
    this.frozen = prevFrozen;
    return { cycles, actorCount: ids.length, total, passCount: pass, allPass: pass === total,
      aggregate: agg, occupancy: occ, durationMs: Math.round(performance.now() - t0),
      gridRoundTrip: checkRoundTrip(this.world.map.projection), log };
  }

  occupancyTest() {
    const dummy = '__dummy';
    const seatId = this.world.map.assignments.gpt;
    const out = {};
    if (this.seatCtl.actors[dummy]) delete this.seatCtl.actors[dummy];
    this.seatCtl.actors[dummy] = { id: dummy, x: 12.4, y: 6.2, pose: 'idle', facing: 'SW', seatId: null,
      mode: 'idle', targetSeat: null, path: [], pathIndex: 0, walkTime: 0, walkDist: 0, facingVec: { x: 0, y: 1 } };
    const gpt = this.seatCtl.getActor('gpt');
    if (gpt.mode !== 'idle') { this.seatCtl.requestLeave('gpt'); this.stepUntil(() => gpt.mode === 'idle', 1200); }
    const r0 = this.seatCtl.requestSit('gpt', seatId);
    out.firstRequest = r0.ok;
    this.stepUntil(() => gpt.mode === 'seated', 1500);
    const r1 = this.seatCtl.requestSit(dummy, seatId);
    const r2 = this.seatCtl.requestSit('gpt', seatId);
    out.dummyWhileOccupied = { ok: r1.ok, reason: r1.reason || null };
    out.sameActorWhileSeated = { ok: r2.ok, reason: r2.reason || null };
    this.seatCtl.requestLeave('gpt');
    this.stepUntil(() => gpt.mode === 'idle', 1500);
    delete this.seatCtl.actors[dummy];
    out.pass = out.firstRequest && r1.ok === false && r1.reason === 'seat_reserved' && r2.ok === false;
    return out;
  }

  presetInvariance() {
    const snap = () => {
      const b = this.renderer.lastBuild;
      return JSON.stringify(b.order.map(id => {
        const u = b.byId.get(id);
        return [id, +u.drawRect.x.toFixed(2), +u.drawRect.y.toFixed(2), +u.drawRect.w.toFixed(2), +u.drawRect.h.toFixed(2)];
      }));
    };
    this.renderer.draw(this.state);
    const base = snap();
    const out = {};
    for (const id of ['am', 'pm', 'night', 'rain', 'snow']) {
      this.applyPreset(id, true);
      out[id] = snap() === base;
    }
    this.applyPreset('am', true);
    return { allIdentical: Object.values(out).every(Boolean), perPreset: out, units: JSON.parse(base).length };
  }

  poseForShot(opts = {}) {
    this.frozen = true;
    if (opts.preset) this.applyPreset(opts.preset, true);
    if (opts.debug) Object.assign(this.state.debug, opts.debug);
    if (opts.chatMode !== undefined) this.setChatMode(opts.chatMode);
    if (opts.select) { this.selected = opts.select; this.state.ui.selected = opts.select; this.renderRoster(); this.drawDetail(); }
    if (opts.say) for (const [id, text] of Object.entries(opts.say)) this.say(id, text, 60000);
    this.renderer.draw(this.state);
    return true;
  }

  getSummary() {
    const b = this.renderer.lastBuild;
    return {
      preset: this.state.preset,
      mapVersion: this.world.map.mapVersion,
      catalogVersion: this.world.catalog.catalogVersion,
      validation: this.world.validation,
      actors: Object.values(this.seatCtl.actors).map(a => ({ id: a.id, mode: a.mode, pose: a.pose, seat: a.seatId, x: +a.x.toFixed(2), y: +a.y.toFixed(2) })),
      seats: [...this.seatCtl.seats.keys()],
      reservations: Object.fromEntries(this.seatCtl.reservations),
      order: b && b.order, cycles: b && b.cycles, ambiguous: b && b.ambiguous, edges: b && b.edges,
      fps: +this.fps.toFixed(1),
      nav: { blockedCells: Array.from(this.nav.blocked).reduce((s, v) => s + v, 0), cells: this.nav.blocked.length },
    };
  }
}

// window bridge: the work UI calls these small functions only.
window.__V9__ = { ready: false, error: null, view: null };

export async function bootOffice() {
  const view = new OfficeView({ base: './' });
  window.__V9__.view = view;
  window.OfficeView = view;
  try {
    await view.boot();
    view.autoApply();
    setInterval(() => view.autoApply(), 60000);
    window.__V9__.ready = true;
  } catch (err) {
    window.__V9__.error = String(err && err.stack || err);
    const loading = $('office-loading');
    if (loading) loading.textContent = '사무실을 불러오지 못했어요 — ' + (err && err.message ? err.message : err);
    console.error('v9 boot failed', err);
  }
  return view;
}

bootOffice();

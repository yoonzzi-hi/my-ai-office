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
import { pointerToLogical } from '../engine/projection.js';
import { checkRoundTrip } from '../engine/projection.js';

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
    this.ready = true;
    const loading = $('office-loading');
    if (loading) loading.hidden = true;
    this.renderRoster();
    this._bindUI();
    this.layout();
    this._autoSeat();
    requestAnimationFrame((t) => this._frame(t));
    window.__V9__.ready = true;
  }

  // Stage fitting (B안): the canvas keeps its 3:2 drawing surface; the stage box
  // decides how much of it is visible. Tall boxes (phone) are covered so the eight
  // characters stay large, wide boxes (desktop) are contained so nothing is cut.
  layout() {
    const stage = $('office-stage');
    const inner = $('office-inner');
    if (!stage || !inner) return;
    const r = stage.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) return;
    const W = 1536, H = 1024;
    const ar = r.width / r.height;
    let w, h, dy = 0;
    if (ar < 1.35) {                    // tall: fill the height, crop the sides
      h = r.height; w = h * (W / H);
      if (w < r.width) { w = r.width; h = w * (H / W); }
      dy = 8;                           // 말풍선이 상단 유리 바에 덜 가리게 살짝 내린다
    } else {                            // wide: fill the width, letterbox the sides
      w = r.width; h = w * (H / W);
      if (h > r.height) { h = r.height; w = h * (W / H); }
    }
    inner.style.width = Math.round(w) + 'px';
    inner.style.height = Math.round(h) + 'px';
    inner.style.top = dy + 'px';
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
      if (raw > 0) {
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
    for (const q of this.autoSeatAt) {
      if (q.done) continue;
      if (this.state.clock >= q.at) {
        q.done = true;
        const seatId = this.world.map.assignments[q.id];
        if (seatId && this.seatCtl.getActor(q.id).mode === 'idle') this.seatCtl.requestSit(q.id, seatId);
      }
    }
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
      const rank = { working: 5, review: 4, approve: 4, error: 6, waiting: 2, done: 1, cancelled: 0 }[st.key] ?? 0;
      const cur = per[id];
      if (!cur || rank > cur.rank) per[id] = { st, rank, title: t.title };
    }
    for (const a of this.world ? this.world.actors.actors : []) {
      if (!ID_TO_AI_NAME[a.id]) continue;
      if (list.length === 0) { this.state.ui.statuses[a.id] = BADGE.waiting; continue; }
      this.state.ui.statuses[a.id] = per[a.id] ? per[a.id].st : { key: 'idle', label: '업무 없음', color: '#B9C0CC' };
    }
    this._tasks = list;
    this.renderRoster();
    this.drawDetail();
  }

  setStatus(actorId, status) {
    const st = resolveBadge(status);
    this.state.ui.statuses[actorId] = st;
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
    const seatId = this.world.map.assignments[actorId];
    if (!seatId) return { ok: false, reason: 'no_assignment' };
    return this.seatCtl.requestSit(actorId, seatId);
  }

  leaveSeat(actorId) { return this.seatCtl.requestLeave(actorId); }

  sitAll() {
    const out = {};
    for (const a of this.world.actors.actors) {
      const seatId = this.world.map.assignments[a.id];
      if (!seatId) continue;
      out[a.id] = this.seatCtl.requestSit(a.id, seatId);
    }
    return out;
  }

  standAll() {
    const out = {};
    for (const a of this.world.actors.actors) out[a.id] = this.seatCtl.requestLeave(a.id);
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
    if (!silent && this.renderer) this.renderer.draw(this.state);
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
    canvas.addEventListener('click', (ev) => {
      const p = pointerToLogical(ev, canvas);
      const id = this.renderer.hitTest(this.state, p);
      if (id) this.select(id);
      else if (this.selected) this.select(this.selected);
    });
    canvas.addEventListener('pointermove', (ev) => {
      const p = pointerToLogical(ev, canvas);
      canvas.style.cursor = this.renderer.hitTest(this.state, p) ? 'pointer' : 'default';
    });

    const chat = $('chat-toggle');
    if (chat) chat.addEventListener('click', () => {
      this.setChatMode(!this.chatMode);
      if (window.toast) window.toast(this.chatMode ? '수다모드 ON — 캐릭터들이 이야기해요' : '수다모드 OFF');
    });

    const bar = $('tod-bar');
    if (bar) bar.addEventListener('click', (ev) => {
      const b = ev.target.closest('button[data-tod]');
      if (!b) return;
      const v = b.dataset.tod;
      if (v === 'auto') { this.autoTod = true; this.autoApply(); if (window.toast) window.toast('배경이 현재 날씨·시간대를 따라가요'); }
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

    // zoom / immersive
    document.querySelectorAll('.zoomctl button[data-z]').forEach(btn => {
      btn.addEventListener('click', () => {
        const z = btn.dataset.z;
        if (z === 'fs') { this.toggleImmersive(); return; }
        this.zoom = Math.max(1, Math.min(2.2, (this.zoom || 1) + (z === 'in' ? 0.18 : -0.18)));
        const inner = $('office-inner');
        if (inner) inner.style.transform = `scale(${this.zoom})`;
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
    const esc = window.esc || ((s) => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])));
    const cls = !st ? '' : (st.key === 'working' || st.key === 'review' || st.key === 'approve') ? 'run'
      : st.key === 'done' ? 'done' : 'review';
    let html = '<div class="od-top"><b>' + esc(def.displayName) + '</b><span>' + esc(def.role || '') + '</span>'
      + '<span class="od-st ' + cls + '">' + esc(st ? st.label : '상태 없음') + '</span>'
      + '<button type="button" class="od-x" id="od-close" aria-label="닫기">✕</button></div>'
      + '<div class="od-line muted">' + (seat ? '착석 · ' + esc((this.world.map.zones.find(z => z.id === seat.zone) || {}).label || '') : '자리 비움') + '</div>';
    if (tasks.length) {
      html += '<ul class="od-list">' + tasks.slice(0, 6).map(t =>
        '<li><span class="od-st ' + (/진행|검토|승인/.test(t.status || '') ? 'run' : /완료/.test(t.status || '') ? 'done' : '') + '">'
        + esc(t.status || '대기') + '</span> <span>' + esc(t.title || '') + '</span></li>').join('') + '</ul>';
    } else {
      html += '<div class="od-line muted" style="margin-top:4px">배정된 업무가 없어요.</div>';
    }
    box.innerHTML = html;
    box.hidden = false;
    const x = $('od-close');
    if (x) x.addEventListener('click', () => this.select(this.selected));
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
    res.order = [idx(inst + ':chair-back'), idx('actor:' + actorId), idx(inst + ':desk-top'), idx(inst + ':monitor')];
    res.orderOK = res.order[0] < res.order[1] && res.order[1] < res.order[2] && res.order[2] < res.order[3];
    // foot exposure: opaque actor pixels below the contact line not covered by a front layer
    const ac = this.renderer.actorLayer(this.state, actorId);
    const oc = this.renderer.occluderLayer(this.state, actorId);
    const A = ac.getContext('2d', { willReadFrequently: true }).getImageData(0, 0, 1200, 800).data;
    const O = oc.getContext('2d', { willReadFrequently: true }).getImageData(0, 0, 1200, 800).data;
    let exposed = 0;
    const y0 = Math.min(799, Math.max(0, Math.floor(seat.contact.y + 0.5)));
    for (let y = y0; y < 800; y++) {
      for (let x = 0; x < 1200; x++) {
        const i = (y * 1200 + x) * 4;
        if (A[i + 3] > 40 && O[i + 3] <= 40) exposed++;
      }
    }
    res.footExposurePx = exposed;
    res.pass = u.poseId === 'sit' && res.duplicateRender === 0 && res.floatingPx <= 2.0 && res.orderOK &&
               res.cycles === 0 && res.footExposurePx === 0 && res.seatSlipPx <= 1e-6;
    return res;
  }

  exitChecks(actorId) {
    const actor = this.seatCtl.getActor(actorId);
    const sp = this.seatCtl.spawns.get(actorId);
    const built = this.renderer.lastBuild;
    const res = { actorId, mode: actor.mode, pose: actor.pose, seatId: actor.seatId };
    res.reservationCleared = !Object.values(this.seatCtl.reservations).includes(actorId);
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
    this.seatCtl.actors[dummy] = { id: dummy, x: 11.8, y: 2.2, pose: 'idle', facing: 'SW', seatId: null,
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

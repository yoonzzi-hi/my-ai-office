#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — D5 integration / stability verification (headless Chromium).

Covers the D5 brief (work/v90/reconstruction-plan.md D5):
  1. reachability: 8 seats x (8 spawns + random free cells + seat entries) -> 0 disconnected
  2. long-run stress: >=20 rounds of 8-actor leave/sit/move with chat mode on
     (FPS, frame-time p95, image memory <= 64MiB, console errors 0,
      JS heap growth / duplicate timers / duplicate render loops 0,
      HUD pill+bubble overlap 0)
  3. lighting: 5 presets + auto mode -> identical unit coordinates, window-clipped
     rain/snow particles, night monitor glow
  4. offline -> offline reload -> back online: sw.js v9 cache only, foreign cache untouched
  5. work UI regression: 4 tabs, status badge mapping, state copy, chat mode,
     draft save + restore after reload
Desktop 1280x1000 and mobile 390x844 (DPR2, touch).
Results -> qa/evidence/d5-test-results.json, screenshots -> qa/evidence/d5-*.png
"""
import base64
import json
import os
import socket
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVID = os.path.join(ROOT, "qa/evidence")
os.makedirs(EVID, exist_ok=True)
PORT = 8143
BASE = f"http://127.0.0.1:{PORT}"
URL = f"{BASE}/index.html"
CHROMIUM_LIBS = "/workspace/.chromium-libs/usr/lib/x86_64-linux-gnu"
ROUNDS = int(os.environ.get("D5_ROUNDS", "20"))
IMAGE_BUDGET = 64 * 1024 * 1024

# seeded before any app script runs on every document of the context
INIT_SCRIPT = r"""
(() => {
  // --- work data that the GAS backend would return (roadmap rows for 구축현황) ---
  try {
    if (!localStorage.getItem('office_last_good_v1')) {
      const roadmap = [
        { step: 1, title: '공동 자료실(드라이브) 구축', status: 'done', note: '00~99 트리' },
        { step: 2, title: '업무관리 대장·지시서 폼', status: 'done', note: '15열 대장' },
        { step: 3, title: 'Make 1차 자동화', status: 'done', note: '업무접수·분류' },
        { step: 4, title: '멀티 AI 실행 모드', status: 'in_progress', note: '4사 분업' },
        { step: 5, title: '2.5D 오피스 화면', status: 'in_progress', note: 'v9 엔진' },
        { step: 6, title: 'PWA 앱 전환', status: 'in_progress', note: 'sw v9' },
        { step: 7, title: '숏츠 파이프라인', status: 'todo', note: '9단계' },
        { step: 8, title: '릴스 자동 업로드', status: 'todo', note: '' },
        { step: 9, title: '통합 대시보드', status: 'todo', note: '' },
        { step: 10, title: '실기기 검증', status: 'todo', note: 'D6' }
      ];
      localStorage.setItem('office_last_good_v1', JSON.stringify({
        tasks: [], pipeline: [], roadmap: roadmap,
        roadmapUpdatedAt: '2026-12-17 16:00', roadmapSource: 'd5-seed',
        multiai: [{ step: 1, title: '5AI 분업(피클·GPT·제미나이·클로드·그록)', status: 'in_progress', note: '검수 역할' }],
        multiaiUpdatedAt: '2026-12-17 16:00', version: 'd5-seed', fetchedAt: '2026-12-17 16:00'
      }));
    }
  } catch (e) {}

  // --- perf / timer instrumentation ---
  const perf = window.__perf = { deltas: [], last: 0, rafScheduled: 0, startedAt: performance.now() };
  const timers = window.__timers = { intervals: new Set(), timeouts: new Set(), intervalsCreated: 0, timeoutsCreated: 0 };
  const _si = window.setInterval.bind(window), _ci = window.clearInterval.bind(window);
  const _st = window.setTimeout.bind(window), _ct = window.clearTimeout.bind(window);
  window.setInterval = function (fn, ms) {
    const id = _si(fn, ms);
    timers.intervals.add(id); timers.intervalsCreated++;
    return id;
  };
  window.clearInterval = function (id) { timers.intervals.delete(id); return _ci(id); };
  window.setTimeout = function (fn, ms) {
    const id = _st(function () { timers.timeouts.delete(id); return fn.apply(this, arguments); }, ms);
    timers.timeouts.add(id); timers.timeoutsCreated++;
    return id;
  };
  window.clearTimeout = function (id) { timers.timeouts.delete(id); return _ct(id); };
  const _raf = window.requestAnimationFrame.bind(window);
  window.requestAnimationFrame = function (cb) { perf.rafScheduled++; return _raf(cb); };
  (function sample(t) {
    if (perf.last) perf.deltas.push(+(t - perf.last).toFixed(2));
    perf.last = t;
    if (perf.deltas.length > 40000) perf.deltas.splice(0, 20000);
    _raf(sample);
  })(performance.now());
})();
"""

# page-side helpers (defined once per document)
PAGE_HELPERS = r"""
window.__d5 = {
  waitUntil(pred, timeoutMs) {
    return new Promise((resolve) => {
      const t0 = performance.now();
      const tick = () => {
        let ok = false;
        try { ok = !!pred(); } catch (e) { ok = false; }
        if (ok) return resolve({ ok: true, ms: Math.round(performance.now() - t0) });
        if (performance.now() - t0 > timeoutMs) return resolve({ ok: false, ms: Math.round(performance.now() - t0) });
        setTimeout(tick, 40);
      };
      tick();
    });
  },
  ids() { return window.OfficeView.world.actors.actors.map(a => a.id); },

  /* ---- one stress round: everyone leaves at once, then everyone sits at once ---- */
  async round(opts) {
    const v = window.OfficeView, sc = v.seatCtl, ids = this.ids();
    const r = { leave: null, sit: null, seated: 0, fails: [], bubble: null };
    const t0 = performance.now();
    for (const id of ids) if (sc.getActor(id).mode !== 'idle') v.leaveSeat(id);
    r.leave = await this.waitUntil(() => ids.every(id => sc.getActor(id).mode === 'idle'), opts.leaveMs || 12000);
    // chat while they walk: bubbles on the two slowest seats + mid-walk actors
    if (opts.chat) {
      v.say('pickle', '다 같이 일어나서 한 바퀴 돌아볼까요?', 6000);
      v.say('grok', '잠깐 스트레칭하고 바로 앉을게요', 6000);
      v.say('claude', '자리 확인하고 앉겠습니다', 6000);
      r.bubble = this.hudCheck();
    }
    const sitRes = {};
    for (const id of (opts.order || ids)) sitRes[id] = v.goSeat(id);
    r.sit = await this.waitUntil(() => ids.every(id => sc.getActor(id).mode === 'seated'), opts.sitMs || 14000);
    r.sitRequests = Object.entries(sitRes).filter(([, x]) => !x.ok).map(([id, x]) => id + ':' + x.reason);
    r.seated = ids.filter(id => sc.getActor(id).mode === 'seated' && sc.getActor(id).seatId === v.world.map.assignments[id]).length;
    r.check = this.poseCheck();
    r.ms = Math.round(performance.now() - t0);
    return r;
  },

  /* geometry-only seat check (cheap, every round) */
  poseCheck() {
    const v = window.OfficeView, built = v.renderer.lastBuild;
    const out = { floatingMax: 0, duplicate: 0, orderFail: 0, cycles: 0, slipMax: 0, poseFail: [], hud: null };
    if (!built) return out;
    out.cycles = built.cycles.length;
    for (const [id, seatId] of Object.entries(v.world.map.assignments)) {
      const a = v.seatCtl.getActor(id), seat = v.seatCtl.getSeat(seatId);
      const u = built.byId.get('actor:' + id);
      const def = v.world.actors.actors.find(x => x.id === id);
      if (!u || !seat) { out.poseFail.push(id + ':missing'); continue; }
      const ax = u.drawRect.x + u.pose.anchor[0] * def.scale;
      const ay = u.drawRect.y + u.pose.anchor[1] * def.scale;
      out.floatingMax = Math.max(out.floatingMax, +Math.hypot(ax - seat.contact.x, ay - seat.contact.y).toFixed(3));
      out.duplicate += built.units.filter(x => x.kind === 'actor' && x.actorId === id).length - 1;
      out.slipMax = Math.max(out.slipMax, +Math.hypot(a.x - seat.ground.x, a.y - seat.ground.y).toFixed(6));
      const inst = seat.furnitureId;
      const idx = (k) => built.orderIndex.get(k);
      const ok = idx(inst + ':chair-back') < idx('actor:' + id) && idx('actor:' + id) < idx(inst + ':desk-top')
        && idx(inst + ':desk-top') < idx(inst + ':monitor');
      if (!ok) out.orderFail++;
      if (u.poseId !== 'sit') out.poseFail.push(id + ':' + u.poseId);
    }
    out.hud = this.hudCheck();
    return out;
  },

  /* HUD pill/bubble overlap + out-of-canvas (uses the renderer measurement hook) */
  hudCheck() {
    const v = window.OfficeView, r = v.renderer;
    const boxes = r.lastHudBoxes || [];
    let overlap = 0, outside = 0;
    const detail = [];
    for (let i = 0; i < boxes.length; i++) {
      const a = boxes[i];
      if (a.x < 0 || a.y < 0 || a.x + a.w > 1200 || a.y + a.h > 800) outside++;
      for (let j = i + 1; j < boxes.length; j++) {
        const b = boxes[j];
        const hit = !(a.x + a.w <= b.x || b.x + b.w <= a.x || a.y + a.h <= b.y || b.y + b.h <= a.y);
        if (hit) { overlap++; if (detail.length < 4) detail.push([i, j, Math.round(a.x), Math.round(a.y), Math.round(b.x), Math.round(b.y)]); }
      }
    }
    return { boxes: boxes.length, overlap, outside, detail };
  },

  /* put a bubble on all eight and measure the painted HUD boxes */
  async bubblesAll(text) {
    const v = window.OfficeView;
    const lines = {
      boss: text || '오늘 업무 마무리하고 다 같이 정리해요', wife: '저는 자료 정리 마치고 커피 내릴게요',
      pickle: '업무대장 확인했고 다음 지시 기다릴게요 🥒', gpt: '초안 두 개로 비교해서 올려둘게요',
      gemini: '자료 조사 표로 정리해서 공유할게요', claude: '빠진 항목 없는지 다시 확인했습니다',
      grok: '새 소식 훑어서 핵심만 정리해뒀어요', muse: '다음 영상 아이디어 메모해 둘게요'
    };
    for (const [id, t] of Object.entries(lines)) v.say(id, t, 20000);
    v.renderer.draw(v.state);
    await new Promise(r => setTimeout(r, 120));
    v.renderer.draw(v.state);
    return this.hudCheck();
  },

  /* ---- reachability ---- */
  reachability() {
    const v = window.OfficeView, nav = v.nav;
    const seats = [...v.seatCtl.seats.values()];
    const starts = [];
    for (const [id, sp] of v.seatCtl.spawns) starts.push({ label: 'spawn:' + id, x: sp.x, y: sp.y });
    for (const s of seats) starts.push({ label: 'entry:' + s.id, x: s.entry.x, y: s.entry.y });
    // deterministic pseudo-random free cells
    let seed = 20261217;
    const rnd = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
    const free = [];
    for (let cy = 0; cy < nav.rows; cy++) for (let cx = 0; cx < nav.cols; cx++) if (!nav.blocked[nav.idx(cx, cy)]) free.push(nav.cellCenter(cx, cy));
    for (let i = 0; i < 24; i++) { const c = free[Math.floor(rnd() * free.length)]; starts.push({ label: 'random#' + i, x: +c.x.toFixed(2), y: +c.y.toFixed(2) }); }
    // the four map corners (snapped to the nearest free cell by the navigator itself)
    for (const c of [{ x: 0.2, y: 0.2 }, { x: 17.8, y: 0.2 }, { x: 0.2, y: 17.8 }, { x: 17.8, y: 17.8 }]) starts.push({ label: 'corner', x: c.x, y: c.y });

    const toSeats = { total: 0, broken: [], invalid: [], minLen: 1e9, maxLen: 0, sumLen: 0, terminalMax: 0, terminalMin: 1e9, startSnap: 0 };
    const perSeat = {};
    for (const st of starts) {
      for (const seat of seats) {
        toSeats.total++;
        const p = nav.findPath({ x: st.x, y: st.y }, seat.entry);
        perSeat[seat.id] = (perSeat[seat.id] || 0) + 1;
        if (!p) { toSeats.broken.push(st.label + '->' + seat.id); continue; }
        if (p.length) {
          toSeats.minLen = Math.min(toSeats.minLen, p.length);
          toSeats.maxLen = Math.max(toSeats.maxLen, p.length);
          toSeats.sumLen += p.length;
          const startFree = nav.isFree(st.x, st.y);
          if (!startFree) toSeats.startSnap++;
          for (let i = 1; i < p.length; i++) {
            const a = p[i - 1], b = p[i];
            const isLast = i === p.length - 1;
            if (isLast) {
              // seat.entry is the reserved entry->seat transition (navigation.js header):
              // it may sit inside the expanded clearance, so only measure its length
              const d = Math.hypot(b.x - a.x, b.y - a.y);
              toSeats.terminalMax = Math.max(toSeats.terminalMax, +d.toFixed(3));
              toSeats.terminalMin = Math.min(toSeats.terminalMin, +d.toFixed(3));
              continue;
            }
            if (!nav.isFree(b.x, b.y)) toSeats.invalid.push(st.label + '->' + seat.id + ':blockedWaypoint');
            if (!nav.lineFree(a, b)) toSeats.invalid.push(st.label + '->' + seat.id + ':segment');
          }
          const last = p[p.length - 1];
          if (Math.hypot(last.x - seat.entry.x, last.y - seat.entry.y) > 1e-9) toSeats.invalid.push(st.label + '->' + seat.id + ':endpoint');
        }
      }
    }
    // reverse: every seat entry back to every spawn (leave path)
    const back = { total: 0, broken: [] };
    for (const seat of seats) for (const [id, sp] of v.seatCtl.spawns) {
      back.total++;
      if (!nav.findPath(seat.entry, sp)) back.broken.push(seat.id + '->spawn:' + id);
    }
    // actor->actor: every actor's own spawn to every seat (the 8x8 matrix)
    const matrix = { total: 0, broken: [] };
    for (const [id, sp] of v.seatCtl.spawns) for (const seat of seats) {
      matrix.total++;
      if (!nav.findPath(sp, seat.entry)) matrix.broken.push(id + '->' + seat.id);
    }
    return {
      starts: starts.length, seats: seats.length,
      forward: { ...toSeats, avgLen: +(toSeats.sumLen / Math.max(1, toSeats.total - toSeats.broken.length)).toFixed(2) },
      back, matrix,
      reachableFromAllStartsPerSeat: Object.fromEntries(Object.entries(perSeat).map(([k, v2]) => [k, v2 === starts.length])),
      blockedCells: Array.from(nav.blocked).reduce((s, x) => s + x, 0), cells: nav.blocked.length,
    };
  },

  /* ---- lighting ---- */
  presetInvariance() {
    const snap = () => {
      const b = window.OfficeView.renderer.lastBuild;
      return JSON.stringify(b.order.map(id => {
        const u = b.byId.get(id);
        return [id, +u.drawRect.x.toFixed(2), +u.drawRect.y.toFixed(2), +u.drawRect.w.toFixed(2), +u.drawRect.h.toFixed(2)];
      }));
    };
    const v = window.OfficeView;
    v.frozen = true; v.renderer.draw(v.state);
    const base = snap();
    const per = {};
    for (const id of ['am', 'pm', 'night', 'rain', 'snow']) { v.applyPreset(id, true); v.renderer.draw(v.state); per[id] = snap() === base; }
    return { allIdentical: Object.values(per).every(Boolean), per, units: JSON.parse(base).length };
  },

  autoPreset(kstHour, wcode) {
    const v = window.OfficeView;
    const prevAuto = v.autoTod, prevPreset = v.state.preset, prevWeather = localStorage.getItem('office_weather_v1');
    const realNow = Date.now;
    v.autoTod = true;
    if (wcode === null || wcode === undefined) localStorage.removeItem('office_weather_v1');
    else localStorage.setItem('office_weather_v1', JSON.stringify({ code: wcode }));
    const utcHour = (kstHour - 9 + 24) % 24;
    const ts = Date.UTC(2026, 11, 17, utcHour, 0, 0);
    Date.now = () => ts;
    let got = null, top = null;
    try { v.autoApply(); got = v.state.preset; top = (document.getElementById('tod-now-top') || {}).textContent; } finally {
      Date.now = realNow; v.autoTod = prevAuto;
      if (prevWeather === null) localStorage.removeItem('office_weather_v1'); else localStorage.setItem('office_weather_v1', prevWeather);
      v.applyPreset(prevPreset, true); v.renderer.draw(v.state);
    }
    return { kstHour, wcode: (wcode === undefined ? null : wcode), preset: got, label: top };
  },

  /* particles clipped to the window polygon: diff two clocks, look at where pixels changed */
  weatherClip(presetId, deltaT) {
    const v = window.OfficeView, cv = document.getElementById('office-canvas');
    const ctx = cv.getContext('2d', { willReadFrequently: true });
    const sx = cv.width / 1200, sy = cv.height / 800;
    v.frozen = true;
    v.applyPreset(presetId, true);
    v.state.clock = 10; v.renderer.draw(v.state);
    const a = ctx.getImageData(0, 0, cv.width, cv.height).data;
    v.state.clock = 10 + (deltaT || 2); v.renderer.draw(v.state);
    const b = ctx.getImageData(0, 0, cv.width, cv.height).data;
    const areas = v.world.map.weatherAreas || [];
    const poly = areas[0] ? areas[0].polygon : [];
    let minX = 1e9, minY = 1e9, maxX = -1e9, maxY = -1e9, changed = 0, outsidePoly = 0, outsideBbox = 0;
    const bbox = poly.length ? [Math.min(...poly.map(p => p[0])), Math.min(...poly.map(p => p[1])), Math.max(...poly.map(p => p[0])), Math.max(...poly.map(p => p[1]))] : null;
    const inPoly = (x, y) => {
      let inside = false;
      for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
        const xi = poly[i][0], yi = poly[i][1], xj = poly[j][0], yj = poly[j][1];
        if (((yi > y) !== (yj > y)) && (x < (xj - xi) * (y - yi) / (yj - yi) + xi)) inside = !inside;
      }
      return inside;
    };
    for (let y = 0; y < cv.height; y += 2) {
      for (let x = 0; x < cv.width; x += 2) {
        const i = (y * cv.width + x) * 4;
        if (Math.abs(a[i] - b[i]) + Math.abs(a[i + 1] - b[i + 1]) + Math.abs(a[i + 2] - b[i + 2]) > 24) {
          changed++;
          const gx = x / sx, gy = y / sy;
          minX = Math.min(minX, gx); maxX = Math.max(maxX, gx);
          minY = Math.min(minY, gy); maxY = Math.max(maxY, gy);
          if (!inPoly(gx, gy)) outsidePoly++;
          if (bbox && (gx < bbox[0] - 2 || gy < bbox[1] - 2 || gx > bbox[2] + 2 || gy > bbox[3] + 2)) outsideBbox++;
        }
      }
    }
    return { preset: presetId, changed, outsidePoly, outsideBbox, bboxLogical: changed ? [Math.round(minX), Math.round(minY), Math.round(maxX), Math.round(maxY)] : null, windowPolygon: poly, windowBbox: bbox };
  },

  /* monitor glow = the pixels the emissive pass actually adds (night with glow minus night without) */
  glow(presetId) {
    const v = window.OfficeView, cv = document.getElementById('office-canvas');
    const ctx = cv.getContext('2d', { willReadFrequently: true });
    const def = (v.world.environments.presets || []).find(p => p.id === presetId);
    v.frozen = true; v.applyPreset(presetId, true);
    const orig = def.emissive;
    def.emissive = false; v.renderer.draw(v.state);
    const base = ctx.getImageData(0, 0, cv.width, cv.height).data;
    def.emissive = orig; v.renderer.draw(v.state);
    const lit = ctx.getImageData(0, 0, cv.width, cv.height).data;
    const built = v.renderer.lastBuild;
    let added = 0, warmAdded = 0, sum = 0, sumBase = 0, total = 0, maxAdd = 0;
    for (let i = 0; i < base.length; i += 4) {
      const dr = lit[i] - base[i], dg = lit[i + 1] - base[i + 1], db = lit[i + 2] - base[i + 2];
      const dsum = dr + dg + db;
      total++;
      sum += (lit[i] + lit[i + 1] + lit[i + 2]) / 3;
      sumBase += (base[i] + base[i + 1] + base[i + 2]) / 3;
      if (dsum > 12) { added++; if (lit[i] >= lit[i + 2] && dr > 0) warmAdded++; if (dsum > maxAdd) maxAdd = dsum; }
    }
    return {
      preset: presetId, emissiveUnits: built.units.filter(u => u.kind === 'part' && u.part.emissive).length,
      glowPixels: added, warmGlowPixels: warmAdded, glowRatio: +(added / total).toFixed(5),
      meanLuma: +(sum / total).toFixed(1), meanLumaNoGlow: +(sumBase / total).toFixed(1), maxChannelAdd: maxAdd,
    };
  },
  luma(presetId) {
    const v = window.OfficeView, cv = document.getElementById('office-canvas');
    const ctx = cv.getContext('2d', { willReadFrequently: true });
    v.frozen = true; v.applyPreset(presetId, true); v.renderer.draw(v.state);
    const d = ctx.getImageData(0, 0, cv.width, cv.height).data;
    let s = 0, n = 0;
    for (let i = 0; i < d.length; i += 16) { s += (d[i] + d[i + 1] + d[i + 2]) / 3; n++; }
    return { preset: presetId, meanLuma: +(s / n).toFixed(1) };
  },

  /* mean luma inside the window polygon (the night glass tint must darken it) */
  windowLuma(presetId) {
    const v = window.OfficeView, cv = document.getElementById('office-canvas');
    const ctx = cv.getContext('2d', { willReadFrequently: true });
    v.frozen = true; v.applyPreset(presetId, true); v.renderer.draw(v.state);
    const d = ctx.getImageData(0, 0, cv.width, cv.height).data;
    const areas = v.world.map.weatherAreas || [];
    const poly = areas[0] ? areas[0].polygon : [];
    const xs = poly.map(p => p[0]), ys = poly.map(p => p[1]);
    const sx = cv.width / 1200, sy = cv.height / 800;
    const x0 = Math.floor(Math.min(...xs) * sx) + 6, x1 = Math.floor(Math.max(...xs) * sx) - 6;
    const y0 = Math.floor(Math.min(...ys) * sy) + 6, y1 = Math.floor(Math.max(...ys) * sy) - 6;
    let s = 0, n = 0;
    for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) {
      const i = (y * cv.width + x) * 4;
      s += (d[i] + d[i + 1] + d[i + 2]) / 3; n++;
    }
    return { preset: presetId, meanLuma: +(s / Math.max(1, n)).toFixed(1), pixels: n };
  },

  /* the selection mark is floor light painted under the depth units: it must not
     touch a single opaque furniture pixel of its own seat (desk top / monitor /
     chair). Translucent sprite pixels (baked soft shadows / AA edges) cannot be
     excluded by any behind-drawn glow and are reported separately. */
  selectionUnderDepth(actorId) {
    const v = window.OfficeView, cv = document.getElementById('office-canvas');
    const ctx = cv.getContext('2d', { willReadFrequently: true });
    const prevFrozen = v.frozen, prevSel = v.state.ui.selected;
    v.frozen = true;
    v.state.ui.selected = null; v.renderer.draw(v.state);
    const a = ctx.getImageData(0, 0, cv.width, cv.height).data;
    const built = v.renderer.lastBuild;
    const idx = built.orderIndex.get('actor:' + actorId);
    const rects = built.units.filter(u => u.kind === 'part' && built.orderIndex.get(u.id) > idx)
      .map(u => ({ id: u.id, x: u.screen.x, y: u.screen.y, w: u.screen.w, h: u.screen.h }));
    const occ = v.renderer.renderLayerCanvas(v.state, u => u.kind === 'part' && built.orderIndex.get(u.id) > idx);
    const O = occ.getContext('2d', { willReadFrequently: true }).getImageData(0, 0, cv.width, cv.height).data;
    v.state.ui.selected = actorId; v.renderer.draw(v.state);
    const b = ctx.getImageData(0, 0, cv.width, cv.height).data;
    const E = 8;
    let changedFront = 0, changedOpaque = 0, opaqueFront = 0;
    const d = (i) => Math.abs(a[i] - b[i]) + Math.abs(a[i + 1] - b[i + 1]) + Math.abs(a[i + 2] - b[i + 2]);
    for (const r of rects) {
      const x0 = Math.max(0, Math.floor(r.x + E)), x1 = Math.min(cv.width, Math.ceil(r.x + r.w - E));
      const y0 = Math.max(0, Math.floor(r.y + E)), y1 = Math.min(cv.height, Math.ceil(r.y + r.h - E));
      for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) {
        const i = (y * cv.width + x) * 4;
        if (O[i + 3] >= 250) { opaqueFront++; if (d(i) > 6) changedOpaque++; }
        if (d(i) > 6) changedFront++;
      }
    }
    let changedAny = 0;
    for (let i = 0; i < a.length; i += 4) if (d(i) > 6) changedAny++;
    const info = v.renderer.lastSelectionInfo;
    v.state.ui.selected = prevSel; v.renderer.draw(v.state);
    v.frozen = prevFrozen;
    return { actorId, frontParts: rects.map(r => r.id), opaqueFront, changedOpaque, changedFront,
      markPixels: changedAny, ring: info && info.ring, seated: info && info.seated,
      ok: changedOpaque === 0 && rects.length > 0 && changedAny > 0 };
  },

  /* ---- memory / timers ---- */
  imageMemory() {
    const v = window.OfficeView, r = v.renderer;
    const imgs = Object.entries(v.world.images).map(([k, img]) => ({ k, w: img.width, h: img.height, bytes: img.width * img.height * 4 }));
    const canvases = [];
    const cv = document.getElementById('office-canvas');
    canvases.push({ k: 'office-canvas', w: cv.width, h: cv.height, bytes: cv.width * cv.height * 4 });
    // v9.0 검수 반영: 쓰이지 않던 renderer.temp(1200×800)는 제거됐다 — 실제로 들고 있는
    // 오프스크린 캔버스(창유리 스크래치·선택 마크·틴트·여백 샘플)를 센다.
    const extras = [['renderer.glassLayer', r._glassLayer && r._glassLayer.canvas],
                    ['renderer.selectionLayer', r.selLayer],
                    ['renderer.tintLayer', r.tintLayer],
                    ['office.fillCanvas', v._fillCanvas]].filter(([, c]) => c);
    for (const [k, c] of extras) canvases.push({ k, w: c.width, h: c.height, bytes: c.width * c.height * 4 });
    const imgBytes = imgs.reduce((s, x) => s + x.bytes, 0);
    const cvBytes = canvases.reduce((s, x) => s + x.bytes, 0);
    return {
      imageCount: imgs.length, imageBytes: imgBytes, canvasBytes: cvBytes, totalBytes: imgBytes + cvBytes,
      budgetBytes: 64 * 1024 * 1024, withinBudget: imgBytes + cvBytes <= 64 * 1024 * 1024,
      biggest: imgs.sort((a, b) => b.bytes - a.bytes).slice(0, 5), canvases,
      domCanvases: document.querySelectorAll('canvas').length,
    };
  },
  timers() {
    return { intervals: window.__timers.intervals.size, timeouts: window.__timers.timeouts.size,
             intervalsCreated: window.__timers.intervalsCreated, timeoutsCreated: window.__timers.timeoutsCreated,
             rafScheduled: window.__perf.rafScheduled };
  },
  frameStats(since) {
    const d = window.__perf.deltas.slice(since || 0).slice(30);
    if (!d.length) return { frames: 0 };
    const s = d.slice().sort((a, b) => a - b);
    const pct = (p) => +s[Math.min(s.length - 1, Math.floor(s.length * p))].toFixed(2);
    const mean = d.reduce((a, b) => a + b, 0) / d.length;
    return {
      frames: d.length, fps: +(1000 / mean).toFixed(1), meanMs: +mean.toFixed(2),
      p50: pct(0.5), p95: pct(0.95), p99: pct(0.99), max: +s[s.length - 1].toFixed(2),
      longFrames33: d.filter(x => x > 33.4).length, longFrames50: d.filter(x => x > 50).length,
    };
  },
  resetFrames() { window.__perf.deltas.length = 0; window.__perf.rafScheduled = 0; },
};
"""


def wait_port(port, timeout=15):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return True
        except OSError:
            time.sleep(0.2)
    return False


def save_data_url(data_url, path):
    _, b64 = data_url.split(",", 1)
    with open(path, "wb") as f:
        f.write(base64.b64decode(b64))
    return os.path.getsize(path)


def collect_console(page, sink, name):
    def on_console(msg):
        sink.setdefault(name, {"errors": [], "warnings": [], "all": 0})
        sink[name]["all"] += 1
        if msg.type == "error":
            sink[name]["errors"].append(msg.text[:300])
        elif msg.type == "warning":
            sink[name]["warnings"].append(msg.text[:300])

    def on_pageerror(err):
        sink.setdefault(name, {"errors": [], "warnings": [], "all": 0})
        sink[name]["errors"].append("pageerror: " + str(err)[:300])

    page.on("console", on_console)
    page.on("pageerror", on_pageerror)


def heap(cdp):
    try:
        cdp.send("HeapProfiler.enable")
        cdp.send("HeapProfiler.collectGarbage")
        m = cdp.send("Performance.getMetrics")["metrics"]
        d = {x["name"]: x["value"] for x in m}
        return {"jsHeapMB": round(d.get("JSHeapUsedSize", 0) / 1048576, 2),
                "nodes": int(d.get("Nodes", 0)), "documents": int(d.get("Documents", 0)),
                "listeners": int(d.get("JSEventListeners", 0))}
    except Exception as exc:
        return {"error": str(exc)[:200]}


def canvas_png(page, name):
    url = page.evaluate("() => document.getElementById('office-canvas').toDataURL('image/png')")
    path = os.path.join(EVID, name)
    return {"path": os.path.relpath(path, ROOT), "bytes": save_data_url(url, path)}


def run_ui_tests(page):
    """work UI regression: tabs, badges, copy, chat mode, draft save (restore is checked after a reload)"""
    return page.evaluate(r"""async () => {
      const out = {};
      const $ = (id) => document.getElementById(id);
      const v = window.OfficeView;
      // ---- tabs
      out.tabs = {};
      for (const key of ['dash', 'order', 'staff', 'road', 'dash']) {
        $('tabbtn-' + key).click();
        await new Promise(r => setTimeout(r, 120));
        const states = ['dash', 'order', 'staff', 'road'].map(k => [k, $(('panel-' + k)).hidden, $('tabbtn-' + k).getAttribute('aria-selected')]);
        out.tabs[key] = states.every(([k, hidden, sel]) => k === key ? (hidden === false && sel === 'true') : (hidden === true && sel === 'false'));
      }
      // ---- staff tab content
      $('tabbtn-staff').click();
      out.staffCards = document.querySelectorAll('#panel-staff .agent').length;
      out.staffAvatarsLoaded = [...document.querySelectorAll('#panel-staff .agent img')].filter(i => i.complete && i.naturalWidth > 0).length;
      out.staffLinks = document.querySelectorAll('#panel-staff .linkrow').length;
      // ---- road tab content (seeded last-good roadmap: 10 steps, 3 done)
      $('tabbtn-road').click();
      await new Promise(r => setTimeout(r, 150));
      out.roadCount = $('road-count').textContent.trim();
      out.roadPct = $('road-pct').textContent.trim();
      out.roadRows = document.querySelectorAll('#road-list .roadrow, #road-list .road, #road-list > *').length;
      out.roadChips = document.querySelectorAll('#road-chips .chip').length;
      out.roadFillWidth = $('road-fill').style.width;
      out.multiaiRows = document.querySelectorAll('#multiai-list > *').length;
      out.roadTitleText = $('road-list').innerText.slice(0, 60).replace(/\n/g, ' | ');
      // ---- status badge mapping (8 keys + fallback)
      const cases = [['진행중', '작업중'], ['검토필요', '검토'], ['승인대기', '승인대기'], ['보안확인필요', '검토'],
                     ['완료', '완료'], ['대기', '대기'], ['미지정', '대기'], ['취소', '취소'], ['???', '확인 대기']];
      out.badges = {};
      for (const [status, expect] of cases) {
        v.setTasks([{ id: 'D5-' + status, title: '상태 매핑 ' + status, field: '축협', ai: '피클', status: status, priority: '보통(이번 주)', mode: '비용 절약' }]);
        const got = (v.state.ui.statuses.pickle || {}).label;
        out.badges[status] = { got, expect, ok: got === expect };
      }
      out.badgeAllOk = Object.values(out.badges).every(b => b.ok);
      // ---- task list / KPI with 6 rows
      const tasks = [
        { id: 'UP-101', title: '12월 조합원 안내문 초안', field: '축협', ai: 'GPT', status: '진행중', priority: '높음(오늘)', mode: '비용 절약' },
        { id: 'UP-102', title: '숏츠 9단계 대본 검토', field: '숏츠', ai: '클로드', status: '검토필요', priority: '보통(이번 주)', mode: '정밀 검토' },
        { id: 'UP-103', title: '금리 동향 자료 조사', field: '축협', ai: '제미나이', status: '진행중', priority: '보통(이번 주)', mode: '비용 절약' },
        { id: 'UP-104', title: '주간 회의록 정리', field: '축협', ai: '피클', status: '대기', priority: '보통(이번 주)', mode: '피클 자동 판단' },
        { id: 'UP-105', title: '릴스 썸네일 후보 정리', field: '숏츠', ai: '그록', status: '검토필요', priority: '낮음(여유될 때)', mode: '비용 절약' },
        { id: 'UP-106', title: '11월 결산 보고', field: '축협', ai: 'GPT', status: '완료', priority: '보통(이번 주)', mode: '비용 절약' }
      ];
      $('tabbtn-dash').click();
      window.MYAIOFFICE_V9.simulate(tasks);
      await new Promise(r => setTimeout(r, 300));
      out.taskCards = document.querySelectorAll('#task-list .task').length;
      // B안 HUD에는 #kpi-* 가 없다 — 같은 값을 보여 주는 칩으로 읽는다(대기는 칩이 없어 업무 수로 센다)
      out.kpi = {
        all: ($('list-count').textContent || '').trim(),
        done: ($('res-done-n').textContent || '').trim(),
        run: ($('res-run-n').textContent || '').trim(),
        wait: String(window.MYAIOFFICE_V9.tasks().filter(t => t.status === '대기').length)
      };
      out.chips = { status: document.querySelectorAll('#status-chips .chip').length, field: document.querySelectorAll('#field-chips .chip').length, ai: document.querySelectorAll('#ai-chips .chip, #ai-chips button').length };
      out.roster = document.querySelectorAll('#office-roster .roster').length;
      // ---- status copy
      const txt = window.MYAIOFFICE_V9.copyText();
      out.copy = { len: txt.length, has1: txt.includes('①'), has2: txt.includes('②'), has3: txt.includes('③'), has4: txt.includes('④'), hasTask: txt.includes('12월 조합원 안내문 초안') };
      out.copyHead = txt.slice(0, 90).replace(/\n/g, ' | ');
      // ---- chat mode
      const chatBtn = $('chat-toggle');
      chatBtn.click();
      await new Promise(r => setTimeout(r, 1600));
      out.chat = { on: v.chatMode === true, label: $('chat-state').textContent.trim(), stored: localStorage.getItem('office_chat_mode'), bubbles: Object.keys(v.state.ui.bubbles).length };
      chatBtn.click();
      await new Promise(r => setTimeout(r, 200));
      out.chat.off = v.chatMode === false && $('chat-state').textContent.trim() === 'OFF' && localStorage.getItem('office_chat_mode') === '0';
      out.chat.offBubbles = Object.keys(v.state.ui.bubbles).length;
      // ---- draft save
      $('tabbtn-order').click();
      $('f-title').value = 'D5 초안 복원 검증';
      $('f-title').dispatchEvent(new Event('input', { bubbles: true }));
      $('f-detail').value = '새 업무 지시 초안이 새로고침 뒤에도 남는지 확인합니다.';
      $('f-detail').dispatchEvent(new Event('input', { bubbles: true }));
      document.querySelector('.segbar[data-seg="field"] button[data-v="숏츠"]').click();
      document.querySelector('.segbar[data-seg="priority"] button[data-v="높음(오늘)"]').click();
      document.querySelector('.segbar[data-seg="mode"] button[data-v="정밀 검토"]').click();
      await new Promise(r => setTimeout(r, 600));
      const saved = JSON.parse(localStorage.getItem('new_task_draft') || '{}');
      out.draft = { stored: saved, ok: saved.title === 'D5 초안 복원 검증' && saved.field === '숏츠' && saved.priority === '높음(오늘)' && saved.mode === '정밀 검토' && saved.detail.length > 10 };
      // ---- actor select + detail panel
      $('tabbtn-dash').click();
      v.select('gemini');
      out.detail = { visible: !$('office-detail').hidden, selected: v.selected, text: $('office-detail').innerText.replace(/\n/g, ' | ').slice(0, 120) };
      v.select('gemini');
      out.v9 = { version: window.MYAIOFFICE_V9.version, ready: window.__V9__.ready, mapVersion: v.world.map.mapVersion };
      return out;
    }""")


def run_draft_restore(page):
    page.reload(wait_until="load")
    page.wait_for_function("window.__V9__ && window.__V9__.ready === true", timeout=30000)
    page.wait_for_timeout(800)
    return page.evaluate(r"""() => {
      const $ = (id) => document.getElementById(id);
      $('tabbtn-order').click();
      const checked = (seg, v) => {
        const b = document.querySelector('.segbar[data-seg="' + seg + '"] button[data-v="' + v + '"]');
        return b ? b.getAttribute('aria-checked') : null;
      };
      return {
        title: $('f-title').value, detail: $('f-detail').value.slice(0, 40),
        field: checked('field', '숏츠'), priority: checked('priority', '높음(오늘)'), mode: checked('mode', '정밀 검토'),
        ok: $('f-title').value === 'D5 초안 복원 검증' && checked('field', '숏츠') === 'true' && checked('priority', '높음(오늘)') === 'true' && checked('mode', '정밀 검토') === 'true'
      };
    }""")


def run_context(browser, label, viewport, dsf, mobile):
    ctx = browser.new_context(viewport=viewport, device_scale_factor=dsf, is_mobile=mobile, has_touch=mobile)
    ctx.add_init_script(INIT_SCRIPT)
    page = ctx.new_page()
    console = {}
    collect_console(page, console, label)
    failed = []
    page.on("requestfailed", lambda r: failed.append({"url": r.url, "err": r.failure}))
    page.goto(URL, wait_until="load")
    page.wait_for_function("window.__V9__ && window.__V9__.ready === true", timeout=40000)
    page.wait_for_timeout(4500)  # staggered entrance
    page.evaluate(PAGE_HELPERS)
    cdp = ctx.new_cdp_session(page)
    cdp.send("Performance.enable")

    out = {"label": label, "viewport": viewport, "deviceScaleFactor": dsf, "shots": {}}

    # ---------------- 1. work UI regression
    out["ui"] = run_ui_tests(page)
    page.evaluate(PAGE_HELPERS)
    out["draftRestore"] = run_draft_restore(page)
    page.evaluate(PAGE_HELPERS)
    page.wait_for_timeout(3000)

    # ---------------- 2. reachability
    out["reachability"] = page.evaluate("() => window.__d5.reachability()")
    page.evaluate("() => { const v=window.OfficeView; v.state.debug.grid=true; v.sitAll(); }")
    page.wait_for_timeout(1600)
    page.evaluate("() => window.OfficeView.renderer.draw(window.OfficeView.state)")
    if label == "desktop":
        out["shots"]["reach-grid"] = canvas_png(page, "d5-01-reachability-grid.png")
    page.evaluate("() => { window.OfficeView.state.debug.grid=false; window.OfficeView.renderer.draw(window.OfficeView.state); }")

    # ---------------- 3. lighting: invariance, auto mode, window clip, glow
    page.evaluate("() => window.OfficeView.sitAll()")
    page.wait_for_timeout(1500)
    out["lighting"] = page.evaluate("() => window.__d5.presetInvariance()")
    out["auto"] = {}
    for label2, (hour, code) in {
        "kst08-clear": (8, None), "kst14-clear": (14, None), "kst22-clear": (22, None),
        "kst10-rain(61)": (10, 61), "kst12-snow(71)": (12, 71),
    }.items():
        out["auto"][label2] = page.evaluate("([h,c]) => window.__d5.autoPreset(h,c)", [hour, code])
    # coordinates identical before/after the auto walk
    out["autoInvariance"] = page.evaluate("() => window.__d5.presetInvariance()")
    out["clip"] = {p: page.evaluate("(p) => window.__d5.weatherClip(p, 2)", p) for p in ["rain", "snow"]}
    out["glow"] = {p: page.evaluate("(p) => window.__d5.glow(p)", p) for p in ["am", "night"]}
    out["glow"]["snow"] = page.evaluate("(p) => window.__d5.glow(p)", "snow")
    out["luma"] = {p: page.evaluate("(p) => window.__d5.luma(p)", p) for p in ["am", "pm", "night", "rain", "snow"]}
    out["windowLuma"] = {p: page.evaluate("(p) => window.__d5.windowLuma(p)", p) for p in ["am", "night"]}
    out["selection"] = {a: page.evaluate("(a) => window.__d5.selectionUnderDepth(a)", a) for a in ["gpt", "boss", "muse"]}
    # shots for the weather window
    if label == "desktop":
        for preset, name in [("night", "d5-03-night-glow.png"), ("rain", "d5-04-rain-window.png"), ("snow", "d5-05-snow-window.png"), ("pm", "d5-06-pm.png")]:
            page.evaluate("(p) => { const v=window.OfficeView; v.frozen=true; v.applyPreset(p,true); v.renderer.draw(v.state); }", preset)
            out["shots"][name] = canvas_png(page, name)
        # zoomed shot with a selected actor: the floor ring must stay under the desk/monitor
        page.evaluate("() => { const v=window.OfficeView; v.frozen=true; v.applyPreset('am',true); v.state.ui.selected='gpt'; v.selected='gpt'; v.renderer.draw(v.state); }")
        page.wait_for_timeout(80)
        url = page.evaluate("() => { const cv=document.getElementById('office-canvas'); const t=document.createElement('canvas'); t.width=840; t.height=600; const x=t.getContext('2d'); x.imageSmoothingEnabled=true; x.drawImage(cv,520,280,420,300,0,0,840,600); return t.toDataURL('image/png'); }")
        pth = os.path.join(EVID, "d5-14-selection-ring.png")
        out["shots"]["d5-14-selection-ring.png"] = {"path": os.path.relpath(pth, ROOT), "bytes": save_data_url(url, pth)}
    else:
        page.evaluate("() => { const v=window.OfficeView; v.frozen=true; v.applyPreset('rain',true); v.renderer.draw(v.state); }")
        out["shots"]["mobile-rain"] = canvas_png(page, "d5-11-mobile-rain.png")
    page.evaluate("() => { const v=window.OfficeView; v.frozen=false; v.applyPreset('am',true); v.renderer.draw(v.state); }")

    # ---------------- 4. HUD overlap with all eight bubbles
    out["bubbles"] = page.evaluate("() => window.__d5.bubblesAll()")
    if label == "desktop":
        out["shots"]["bubbles8"] = canvas_png(page, "d5-02-bubbles-8.png")
    page.evaluate("() => { window.OfficeView.state.ui.bubbles = {}; window.OfficeView.renderer.draw(window.OfficeView.state); }")

    # ---------------- 5. stress: 20 rounds, chat on, concurrent movement
    page.evaluate("() => { const v=window.OfficeView; v.setChatMode(true); v.setMotion(true, 1); window.__d5.resetFrames(); }")
    out["imageMemoryStart"] = page.evaluate("() => window.__d5.imageMemory()")
    out["heapStart"] = heap(cdp)
    out["timersStart"] = page.evaluate("() => window.__d5.timers()")
    rounds = []
    heap_mid = None
    for r in range(ROUNDS):
        order = None
        if r % 3 == 0:  # rotate the request order so arrival order varies
            order = page.evaluate("() => window.__d5.ids().slice().reverse()")
        elif r % 3 == 1:
            order = page.evaluate("() => { const ids = window.__d5.ids(); return ids.slice(6).concat(ids.slice(0, 6)); }")
        res = page.evaluate("(o) => window.__d5.round({chat: true, order: o})", order)
        res["round"] = r + 1
        res["frames"] = page.evaluate("() => window.__d5.frameStats(0)")
        rounds.append(res)
        if r == 9:
            heap_mid = heap(cdp)
    out["rounds"] = rounds
    out["frames"] = page.evaluate("() => window.__d5.frameStats(0)")
    out["heapMid"] = heap_mid
    out["heapEnd"] = heap(cdp)
    out["timersEnd"] = page.evaluate("() => window.__d5.timers()")
    out["imageMemoryEnd"] = page.evaluate("() => window.__d5.imageMemory()")
    out["roundSummary"] = {
        "rounds": len(rounds),
        "allSeated": all(r["seated"] == 8 for r in rounds),
        "leaveTimeouts": sum(1 for r in rounds if not r["leave"]["ok"]),
        "sitTimeouts": sum(1 for r in rounds if not r["sit"]["ok"]),
        "badSitRequests": [x for r in rounds for x in r["sitRequests"]],
        "floatingMax": max(r["check"]["floatingMax"] for r in rounds),
        "duplicateRender": sum(r["check"]["duplicate"] for r in rounds),
        "orderFail": sum(r["check"]["orderFail"] for r in rounds),
        "dagCycles": sum(r["check"]["cycles"] for r in rounds),
        "slipMax": max(r["check"]["slipMax"] for r in rounds),
        "poseFail": [x for r in rounds for x in r["check"]["poseFail"]][:8],
        "hudOverlap": sum((r["check"]["hud"] or {}).get("overlap", 0) for r in rounds),
        "hudOutside": sum((r["check"]["hud"] or {}).get("outside", 0) for r in rounds),
        "bubbleOverlapMidWalk": sum((r["bubble"] or {}).get("overlap", 0) for r in rounds if r["bubble"]),
        "bubbleChecks": sum(1 for r in rounds if r["bubble"]),
        "avgRoundMs": round(sum(r["ms"] for r in rounds) / len(rounds)),
    }
    # pixel-level foot exposure at the end of the run
    out["seatChecksFinal"] = page.evaluate("""() => {
      const v = window.OfficeView; const out = {};
      for (const id of window.__d5.ids()) { const c = v.seatChecks(id); out[id] = { pass: c.pass, floatingPx: +c.floatingPx.toFixed(3), footExposurePx: c.footExposurePx, orderOK: c.orderOK, cycles: c.cycles, slip: +c.seatSlipPx.toFixed(6) }; }
      return out;
    }""")
    page.evaluate("() => { const v=window.OfficeView; v.setChatMode(false); v.applyPreset('am', true); v.say('pickle','D5 스트레스 20라운드 완료했어요 🥒', 20000); v.say('gpt','다들 제자리로 돌아왔습니다', 20000); v.renderer.draw(v.state); }")
    out["shots"]["stress-end"] = canvas_png(page, "d5-07-stress-end.png" if label == "desktop" else "d5-12-mobile-stress-end.png")

    # ---------------- 6. offline -> offline reload -> back online
    try:
      sw = page.evaluate("""async () => {
      const r = await navigator.serviceWorker.getRegistration();
      for (let i = 0; i < 60 && !(r && r.active); i++) await new Promise(s => setTimeout(s, 250));
      const keys = await caches.keys();
      const mine = keys.filter(k => k.startsWith('my-ai-office-pwa-v9-'));
      let manifestCount = 0, cachedCount = 0, missing = [];
      if (mine.length) {
        const c = await caches.open(mine[0]);
        const reqs = await c.keys();
        cachedCount = reqs.length;
        const cachedPaths = reqs.map(q => new URL(q.url).pathname.replace(/^\\//, ''));
        const man = await (await fetch('data/v9/cache-manifest.json', { cache: 'no-store' })).json();
        manifestCount = man.files.length;
        missing = man.files.filter(f => !cachedPaths.includes(String(f).replace(/^\\.\\//, ''))).slice(0, 10);
      }
      return { scope: r ? r.scope : null, active: !!(r && r.active), cacheKeys: keys, v9Keys: mine, cachedCount, manifestCount, missing };
    }""")
    except Exception as exc:
      sw = {"error": str(exc)[:300]}
    # a foreign repository's cache on the same origin must survive the v9 activate
    foreign = page.evaluate("""async () => {
      const c = await caches.open('foreign-app-cache-v6');
      await c.put(location.origin + '/foreign-marker.txt', new Response('keep-me', { headers: { 'content-type': 'text/plain' } }));
      const keys = await caches.keys();
      const hit = await c.match(location.origin + '/foreign-marker.txt');
      return { keys, marker: hit ? await hit.text() : null };
    }""")
    out["sw"] = sw
    out["foreignCacheBefore"] = foreign

    ctx.set_offline(True)
    offline = {"reload": False, "actors": 0, "error": None, "cacheKeys": [], "foreignMarker": None}
    try:
        page.reload(wait_until="load")
        page.wait_for_function("window.__V9__ && window.__V9__.ready === true", timeout=25000)
        page.evaluate(PAGE_HELPERS)
        page.wait_for_timeout(2500)
        offline["reload"] = True
        offline["actors"] = page.evaluate("() => { const b = window.OfficeView.renderer.lastBuild; return b ? new Set(b.units.filter(u => u.kind === 'actor').map(u => u.actorId)).size : 0; }")
        offline["seated"] = page.evaluate("() => Object.values(window.OfficeView.seatCtl.actors).filter(a => a.mode === 'seated').length")
        offline["sw"] = page.evaluate("async () => ({ controller: !!navigator.serviceWorker.controller, keys: await caches.keys() })")
        offline["cacheKeys"] = (offline["sw"] or {}).get("keys", [])
        offline["foreignMarker"] = page.evaluate("async () => { const c = await caches.open('foreign-app-cache-v6'); const r = await c.match(location.origin + '/foreign-marker.txt'); return r ? await r.text() : null; }")
        if label == "desktop":
            out["shots"]["offline"] = canvas_png(page, "d5-08-offline-reload.png")
    except Exception as exc:
        offline["error"] = str(exc)[:300]
    ctx.set_offline(False)
    page.wait_for_timeout(500)
    online = {"reload": False, "actors": 0, "error": None, "cacheKeys": [], "foreignMarker": None}
    try:
        page.reload(wait_until="load")
        page.wait_for_function("window.__V9__ && window.__V9__.ready === true", timeout=25000)
        page.evaluate(PAGE_HELPERS)
        page.wait_for_timeout(2200)
        online["reload"] = True
        online["actors"] = page.evaluate("() => { const b = window.OfficeView.renderer.lastBuild; return b ? new Set(b.units.filter(u => u.kind === 'actor').map(u => u.actorId)).size : 0; }")
        online["seated"] = page.evaluate("() => Object.values(window.OfficeView.seatCtl.actors).filter(a => a.mode === 'seated').length")
        online["cacheKeys"] = page.evaluate("async () => await caches.keys()")
        online["foreignMarker"] = page.evaluate("async () => { const c = await caches.open('foreign-app-cache-v6'); const r = await c.match(location.origin + '/foreign-marker.txt'); return r ? await r.text() : null; }")
        online["swActive"] = page.evaluate("async () => { const r = await navigator.serviceWorker.getRegistration(); return !!(r && r.active); }")
        if label == "desktop":
            out["shots"]["online"] = canvas_png(page, "d5-09-online-return.png")
    except Exception as exc:
        online["error"] = str(exc)[:300]
    out["offline"] = offline
    out["online"] = online
    out["heapAfterReloads"] = heap(cdp)

    # full-page shots of the app itself
    page.set_viewport_size(viewport)
    app_shot = os.path.join(EVID, "d5-10-desktop-app.png" if label == "desktop" else "d5-13-mobile-app.png")
    page.screenshot(path=app_shot, full_page=False)
    out["shots"]["app"] = {"path": os.path.relpath(app_shot, ROOT), "bytes": os.path.getsize(app_shot)}

    out["console"] = console.get(label, {})
    out["failedRequests"] = failed[:10]
    ctx.close()
    return out


def main():
    os.environ["LD_LIBRARY_PATH"] = CHROMIUM_LIBS + (":" + os.environ.get("LD_LIBRARY_PATH", "") if os.environ.get("LD_LIBRARY_PATH") else "")
    only = [a for a in sys.argv[1:] if a in ("desktop", "mobile")] or ["desktop", "mobile"]
    server = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"],
                              cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    result = {"url": URL, "rounds": ROUNDS, "startedAt": time.strftime("%Y-%m-%d %H:%M:%S")}
    try:
        if not wait_port(PORT):
            raise RuntimeError("server did not start")
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox", "--enable-precise-memory-info"])
            if "desktop" in only:
                result["desktop"] = run_context(browser, "desktop", {"width": 1280, "height": 1000}, 1, False)
            if "mobile" in only:
                result["mobile"] = run_context(browser, "mobile", {"width": 390, "height": 844}, 2, True)
            result["browserVersion"] = browser.version
            browser.close()
    finally:
        server.terminate()

    result["finishedAt"] = time.strftime("%Y-%m-%d %H:%M:%S")
    path = os.path.join(EVID, "d5-test-results.json" if len(only) == 2 else "d5-part-%s.json" % only[0])
    with open(path, "w") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)

    brief = {}
    for label in only:
        d = result[label]
        brief[label] = {
            "ui": d["ui"]["tabs"], "draft": d["ui"]["draft"]["ok"], "draftRestore": d["draftRestore"]["ok"],
            "reachability": {k: d["reachability"][k] for k in ("starts", "seats")},
            "reachForwardBroken": len(d["reachability"]["forward"]["broken"]),
            "reachBackBroken": len(d["reachability"]["back"]["broken"]),
            "reachMatrixBroken": len(d["reachability"]["matrix"]["broken"]),
            "invariance": d["lighting"]["allIdentical"], "auto": d["auto"],
            "clip": {k: (v["changed"], v["outsidePoly"], v["outsideBbox"]) for k, v in d["clip"].items()},
            "glow": d["glow"], "luma": d["luma"], "windowLuma": d["windowLuma"], "selection": d["selection"], "bubbles": d["bubbles"],
            "rounds": d["roundSummary"], "frames": d["frames"],
            "imageMemory": d["imageMemoryEnd"]["totalBytes"], "withinBudget": d["imageMemoryEnd"]["withinBudget"],
            "heap": (d["heapStart"], d["heapMid"], d["heapEnd"]),
            "timers": (d["timersStart"], d["timersEnd"]),
            "offline": d["offline"], "online": d["online"], "console": d["console"],
        }
    print(json.dumps(brief, ensure_ascii=False, indent=1)[:20000])
    print("\nsaved:", path)


if __name__ == "__main__":
    main()

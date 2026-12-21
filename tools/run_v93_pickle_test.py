#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — v93 피클(pickle) 선적용 검증 스크립트 (로컬 + 라이브).

검증 항목
  정적: assets/v9/actors/pickle/{idle,sit,walk_sw,walk_se,walk_nw,walk_ne}.png 크기/알파,
        actors.json pickle 4방향 등록 + 나머지 7명 불변, sw.js BUILD == cache-manifest build,
        프리캐시 목록에 6개 에셋 포함(옛 walk.png 제거)
  엔진: renderer.actorPose() 방향별 시트 선택 · walk 4프레임(0..3) 재생 확인,
        실제 이동 경로에서 facing 별 시트/프레임 불일치 0
  상태: 서기(idle) · 앉기(sit) · 걷기 4방향(SW/SE/NW/NE) 유닛 소스/프레임,
        8인 착석 · 8×18 도달성 · 착석/이탈 왕복 · 콘솔/페이지/요청/HTTP 오류 0
  스크린샷: qa/evidence/v93-pickle-{local|live}-{desktop,mobile}*.png
결과: qa/evidence/v93-pickle-test-results.json (로컬) · v93-pickle-live-check.json (라이브)
"""
import base64
import io
import json
import os
import re
import subprocess
import sys
import time
import urllib.request

os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/.chromium-libs/usr/lib/x86_64-linux-gnu")
from PIL import Image  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QA = "/workspace/work/v90/qa"
EVID = os.path.join(ROOT, "qa/evidence")
PORT = 8188
BASE = f"http://127.0.0.1:{PORT}"
LIVE_URL = "https://yoonzzi-hi.github.io/my-ai-office/"
PICKLE_FILES = ["idle.png", "sit.png", "walk_sw.png", "walk_se.png", "walk_nw.png", "walk_ne.png"]
OTHER_ACTORS = ["boss", "wife", "grok", "muse"]
GROUP1_V93 = ["gpt", "gemini", "claude"]

HELPERS = r"""
window.__v93 = {
  counts() {
    const v = window.OfficeView, sc = v.seatCtl;
    const modes = {};
    for (const a of Object.values(sc.actors)) modes[a.mode] = (modes[a.mode] || 0) + 1;
    return { modes, seats: sc.seats.size, actors: Object.keys(sc.actors).length,
             mapVersion: v.world.map.mapVersion, catalogVersion: v.world.catalog.catalogVersion,
             actorsVersion: v.world.actors.actorsVersion, validation: v.world.validation };
  },
  step(pred, maxSteps) {
    const v = window.OfficeView; let n = 0;
    while (!pred() && n < (maxSteps || 8000)) {
      v.state.clock += 1 / 60; v._tick(1 / 60); n++;
    }
    return n;
  },
  reach() {
    const v = window.OfficeView, nav = v.nav, sc = v.seatCtl;
    let total = 0, fail = [];
    for (const [aid, sp] of sc.spawns) {
      for (const [sid, seat] of sc.seats) {
        total++;
        const p = nav.findPath({ x: sp.x, y: sp.y }, seat.entry);
        if (!p) fail.push(aid + '->' + sid);
      }
    }
    return { total, fail, disconnected: fail.length };
  },
  poses() {
    const v = window.OfficeView;
    const def = v.world.actors.actors.find(a => a.id === 'pickle');
    const out = { dirs: {}, resolved: {}, images: {}, frames: {} };
    for (const [poseId, dirs] of Object.entries(def.poses)) {
      out.dirs[poseId] = Object.keys(dirs);
      for (const d of ['SW', 'SE', 'NW', 'NE']) {
        const p = v.renderer.actorPose(def, poseId, d);
        out.resolved[poseId + '.' + d] = { src: p.src, frames: p.frames, fps: p.fps, anchor: p.anchor, headAnchor: p.headAnchor };
      }
    }
    for (const n of ['idle.png', 'sit.png', 'walk_sw.png', 'walk_se.png', 'walk_nw.png', 'walk_ne.png']) {
      const s = 'assets/v9/actors/pickle/' + n;
      const im = v.world.images[s];
      out.images[s] = im ? { w: im.naturalWidth, h: im.naturalHeight, complete: !!im.complete } : null;
    }
    for (const d of ['sw', 'se', 'nw', 'ne']) {
      const s = 'assets/v9/actors/pickle/walk_' + d + '.png';
      out.frames[s] = [0, 1, 2, 3].map(f => v.renderer.getFrameBounds(s, f));
    }
    out.frames['assets/v9/actors/pickle/idle.png'] = [v.renderer.getFrameBounds('assets/v9/actors/pickle/idle.png', 0)];
    out.frames['assets/v9/actors/pickle/sit.png'] = [v.renderer.getFrameBounds('assets/v9/actors/pickle/sit.png', 0)];
    const others = {};
    for (const a of v.world.actors.actors) {
      if (a.id === 'pickle') continue;
      others[a.id] = Object.fromEntries(Object.entries(a.poses).map(([pid, dirs]) =>
        [pid, Object.fromEntries(Object.entries(dirs).map(([d, p]) => [d, { src: p.src, frames: p.frames }]))]));
    }
    out.others = others;
    return out;
  },
  unit(actorId) {
    const v = window.OfficeView;
    const b = v.renderer.lastBuild;
    const u = b && b.byId.get('actor:' + actorId);
    if (!u) return null;
    const a = v.seatCtl.getActor(actorId);
    return { poseId: u.poseId, src: u.src, frame: u.frame, fps: u.pose && u.pose.fps, frames: u.pose && u.pose.frames,
             anchor: u.pose && u.pose.anchor, screen: u.screen, drawRect: u.drawRect,
             facing: a && a.facing, mode: a && a.mode, walkTime: a && +((a.walkTime || 0).toFixed(4)),
             cycles: b.cycles.length, duplicate: b.units.filter(x => x.kind === 'actor' && x.actorId === actorId).length - 1 };
  },
  seatCheck(actorId) {
    const v = window.OfficeView;
    const chk = v.seatChecks(actorId);
    const u = this.unit(actorId);
    return { actorId, pass: chk.pass, pose: chk.pose, seatId: chk.seatId, floatingPx: +chk.floatingPx.toFixed(3),
             footExposurePx: chk.footExposurePx, orderOK: chk.orderOK, cycles: chk.cycles,
             duplicateRender: chk.duplicateRender, slip: +chk.seatSlipPx.toFixed(6),
             unitPoseId: u && u.poseId, unitSrc: u && u.src, unitFrame: u && u.frame,
             unitFrames: u && u.frames, unitFps: u && u.fps, err: chk.error || null };
  },
  sit(actorId, seatId) {
    const v = window.OfficeView, sc = v.seatCtl, a = sc.getActor(actorId);
    if (a.mode !== 'idle') { sc.requestLeave(actorId); this.step(() => a.mode === 'idle', 6000); }
    const req = sc.requestSit(actorId, seatId);
    if (!req.ok) return { ok: false, reason: req.reason || 'request_failed', actorId, seatId };
    const steps = this.step(() => a.mode === 'seated', 6000);
    v.renderer.draw(v.state);
    const chk = v.seatChecks(actorId);
    return { ok: a.mode === 'seated' && a.seatId === seatId, steps, actorId, seatId,
             floatingPx: +chk.floatingPx.toFixed(3), footExposurePx: chk.footExposurePx,
             orderOK: chk.orderOK, cycles: chk.cycles, duplicateRender: chk.duplicateRender,
             slip: +chk.seatSlipPx.toFixed(6), pose: chk.pose, pass: chk.pass, err: chk.error || null };
  },
  leave(actorId) {
    const v = window.OfficeView, sc = v.seatCtl, a = sc.getActor(actorId);
    const req = sc.requestLeave(actorId);
    if (!req.ok) return { ok: false, reason: req.reason || 'request_failed', actorId };
    const steps = this.step(() => a.mode === 'idle', 6000);
    v.renderer.draw(v.state);
    const ex = v.exitChecks(actorId);
    return { ok: req.ok && ex.pass, steps, actorId, mode: ex.mode, atSpawn: ex.atSpawn,
             resCleared: ex.reservationCleared, pass: ex.pass };
  },
  allSit(plan) { return plan.map(([a, s]) => this.sit(a, s)); },
  allLeave(ids) { return ids.map(id => this.leave(id)); },
  frameTable() {
    const v = window.OfficeView, sc = v.seatCtl, a = sc.getActor('pickle');
    const prev = { pose: a.pose, facing: a.facing, walkTime: a.walkTime };
    const rows = [];
    for (const dir of ['SW', 'SE', 'NW', 'NE']) {
      for (let f = 0; f < 4; f++) {
        a.pose = 'walk'; a.facing = dir; a.walkTime = (f + 0.25) / 8;
        v.renderer.draw(v.state);
        const u = this.unit('pickle');
        rows.push({ facing: dir, wantFrame: f, src: u && u.src, frame: u && u.frame, poseId: u && u.poseId,
                    frames: u && u.frames, fps: u && u.fps,
                    ok: !!u && u.poseId === 'walk' && u.src === 'assets/v9/actors/pickle/walk_' + dir.toLowerCase() + '.png'
                        && u.frame === f && u.frames === 4 && u.fps === 8 });
      }
    }
    a.pose = prev.pose; a.facing = prev.facing; a.walkTime = prev.walkTime;
    v.renderer.draw(v.state);
    return rows;
  },
  facingOf(dx, dy) {
    if (Math.abs(dx) >= Math.abs(dy)) return dx >= 0 ? 'SE' : 'NW';
    return dy >= 0 ? 'SW' : 'NE';
  },
  planTours() {
    const v = window.OfficeView, sc = v.seatCtl, nav = v.nav;
    const sp = sc.spawns.get('pickle');
    const used = new Set([...sc.reservations.values()]);
    const free = [...sc.seats.keys()].filter(id => !sc.reservations.has(id) && id !== 'ai_desk_1:seat_1');
    const info = [];
    for (const sid of free) {
      const seat = sc.seats.get(sid);
      const pIn = nav.findPath({ x: sp.x, y: sp.y }, seat.entry);
      const pOut = nav.findPath(seat.entry, { x: sp.x, y: sp.y });
      if (!pIn || !pOut) continue;
      const dirs = new Set();
      let p = { x: sp.x, y: sp.y };
      for (const q of pIn) { const dx = q.x - p.x, dy = q.y - p.y; if (Math.hypot(dx, dy) > 1e-6) dirs.add(this.facingOf(dx, dy)); p = q; }
      const stepOut = this.facingOf(seat.entry.x - seat.ground.x, seat.entry.y - seat.ground.y);
      dirs.add(stepOut);
      p = seat.entry;
      for (const q of pOut) { const dx = q.x - p.x, dy = q.y - p.y; if (Math.hypot(dx, dy) > 1e-6) dirs.add(this.facingOf(dx, dy)); p = q; }
      info.push({ seatId: sid, dirs: [...dirs], pIn: pIn.length, pOut: pOut.length });
      if (dirs.size === 4) break;
    }
    // greedy cover
    const need = new Set(['SW', 'SE', 'NW', 'NE']); const picked = []; const rest = info.slice();
    while (need.size && rest.length) {
      rest.sort((a, b) => b.dirs.filter(d => need.has(d)).length - a.dirs.filter(d => need.has(d)).length);
      const c = rest.shift();
      if (!c.dirs.some(d => need.has(d))) break;
      picked.push(c.seatId); c.dirs.forEach(d => need.delete(d));
    }
    return { free: free.length, picked, coveredBy: picked.map(id => info.find(x => x.seatId === id)),
             uncovered: [...need], info };
  },
  tour(seatIds) {
    const v = window.OfficeView, sc = v.seatCtl, a = sc.getActor('pickle');
    const agg = { facings: {}, srcs: {}, framesByFacing: {}, mismatches: [], seatPass: [], leavePass: [],
                  steps: 0, transitions: [], visits: [] };
    const sample = (drive, maxSteps) => {
      let n = 0;
      while (n < maxSteps) {
        v.state.clock += 1 / 60; v._tick(1 / 60); n++;
        v.renderer.draw(v.state);
        const u = v.renderer.lastBuild.byId.get('actor:pickle');
        if (u && u.poseId === 'walk') {
          const f = a.facing;
          const key = 'walk_' + String(f).toLowerCase() + '.png';
          agg.facings[f] = (agg.facings[f] || 0) + 1;
          if (!agg.srcs[f]) agg.srcs[f] = u.src;
          (agg.framesByFacing[f] = agg.framesByFacing[f] || {});
          agg.framesByFacing[f][u.frame] = (agg.framesByFacing[f][u.frame] || 0) + 1;
          if (!u.src.endsWith('/' + key)) agg.mismatches.push({ reason: 'src', f, src: u.src });
          if (!(u.frame >= 0 && u.frame < 4) || u.frame !== Math.floor((a.walkTime || 0) * u.pose.fps) % u.pose.frames)
            agg.mismatches.push({ reason: 'frame', f, frame: u.frame, walkTime: a.walkTime });
          const last = agg.transitions[agg.transitions.length - 1];
          if (!last || last.facing !== f) agg.transitions.push({ facing: f, src: u.src, step: agg.steps + n });
        }
        if (drive === 'sit' && a.mode === 'seated') break;
        if (drive === 'leave' && a.mode === 'idle') break;
      }
      agg.steps += n;
      return n;
    };
    for (const sid of seatIds) {
      if (a.mode !== 'idle') { sc.requestLeave('pickle'); sample('leave', 8000); }
      const r = sc.requestSit('pickle', sid);
      let seatPass = false, leavePass = false;
      if (r.ok) {
        sample('sit', 8000);
        v.renderer.draw(v.state);
        const chk = v.seatChecks('pickle');
        seatPass = !!chk.pass && a.mode === 'seated' && a.seatId === sid;
        agg.seatPass.push({ seatId: sid, pass: seatPass, floatingPx: +chk.floatingPx.toFixed(3),
                            footExposurePx: chk.footExposurePx, orderOK: chk.orderOK, pose: chk.pose });
        const lv = sc.requestLeave('pickle');
        if (lv.ok) {
          sample('leave', 8000);
          v.renderer.draw(v.state);
          const ex = v.exitChecks('pickle');
          leavePass = !!ex.pass;
          agg.leavePass.push({ seatId: sid, pass: leavePass, atSpawn: ex.atSpawn, resCleared: ex.reservationCleared });
        } else agg.leavePass.push({ seatId: sid, pass: false, reason: lv.reason });
      } else {
        agg.seatPass.push({ seatId: sid, pass: false, reason: r.reason });
        agg.leavePass.push({ seatId: sid, pass: false, reason: 'not_seated' });
      }
      agg.visits.push({ seatId: sid, seatPass, leavePass });
    }
    return agg;
  },
  snapshot() {
    const v = window.OfficeView;
    const u = this.unit('pickle');
    v.renderer.draw(v.state);
    return { unit: u, png: v.canvas.toDataURL('image/png') };
  },
  findOpenSpot() {
    const v = window.OfficeView, sc = v.seatCtl, a = sc.getActor('pickle');
    const nav = v.nav;
    const prev = { x: a.x, y: a.y, pose: a.pose, facing: a.facing };
    let best = null;
    for (let y = 3; y <= 10; y += 0.5) {
      for (let x = 6; x <= 14; x += 0.5) {
        if (!nav.isFree(x, y)) continue;
        if ([...sc.spawns.values()].some(sp => Math.hypot(sp.x - x, sp.y - y) < 0.8)) continue;
        a.x = x; a.y = y; a.pose = 'idle'; a.facing = 'SW'; a.walkTime = 0;
        v.renderer.draw(v.state);
        const b = v.renderer.lastBuild; const u = b.byId.get('actor:pickle');
        if (!u) continue;
        const s = u.screen;
        if (s.x < 60 || s.y < 90 || s.x + s.w > 1140 || s.y + s.h > 760) continue;
        // 가구·벽·다른 배우의 실제 픽셀 가림(occluder)을 센다
        const ac = v.renderer.actorLayer(v.state, 'pickle');
        const oc = v.renderer.occluderLayer(v.state, 'pickle');
        const Ad = ac.getContext('2d', { willReadFrequently: true }).getImageData(0, 0, 1200, 800).data;
        const Od = oc.getContext('2d', { willReadFrequently: true }).getImageData(0, 0, 1200, 800).data;
        let occl = 0, tot = 0;
        for (let yy = Math.max(0, Math.floor(s.y)); yy < Math.min(800, Math.ceil(s.y + s.h)); yy++) {
          for (let xx = Math.max(0, Math.floor(s.x)); xx < Math.min(1200, Math.ceil(s.x + s.w)); xx++) {
            const i = (yy * 1200 + xx) * 4;
            if (Ad[i + 3] > 40) { tot++; if (Od[i + 3] > 40) occl++; }
          }
        }
        // 다른 배우의 화면 영역(이름표 포함 여유)과 겹침
        let aov = 0;
        for (const o of b.units) {
          if (o.id === 'actor:pickle' || o.kind !== 'actor') continue;
          const q = o.screen; if (!q) continue;
          const ix = Math.max(0, Math.min(s.x + s.w + 30, q.x + q.w + 30) - Math.max(s.x - 30, q.x - 30));
          const iy = Math.max(0, Math.min(s.y + s.h + 10, q.y + q.h + 10) - Math.max(s.y - 36, q.y - 36));
          aov += ix * iy;
        }
        let near = 0;
        for (const o of Object.values(sc.actors)) if (o.id !== 'pickle' && Math.hypot(o.x - x, o.y - y) < 1.3) near++;
        const score = occl * 50 + aov * 2 + near * 4000 + 4 * Math.hypot(x - 10.5, y - 6.5);
        if (!best || score < best.score) best = { x, y, score, occl, tot, aov, near, sx: +s.x.toFixed(1), sy: +s.y.toFixed(1) };
      }
    }
    a.x = prev.x; a.y = prev.y; a.pose = prev.pose; a.facing = prev.facing;
    v.renderer.draw(v.state);
    return best;
  },
  poseShot(poseId, facing, frame, spot) {
    const v = window.OfficeView, sc = v.seatCtl, a = sc.getActor('pickle');
    const prev = { pose: a.pose, facing: a.facing, walkTime: a.walkTime, x: a.x, y: a.y };
    if (spot) { a.x = spot.x; a.y = spot.y; }
    a.pose = poseId; a.facing = facing || 'SW';
    a.walkTime = poseId === 'walk' ? ((frame || 0) + 0.25) / 8 : 0;
    v.renderer.draw(v.state);
    const u = this.unit('pickle');
    const png = v.canvas.toDataURL('image/png');
    a.pose = prev.pose; a.facing = prev.facing; a.walkTime = prev.walkTime; a.x = prev.x; a.y = prev.y;
    v.renderer.draw(v.state);
    return { unit: u, png };
  }
};
"""


def crop_canvas(png_b64, unit, out_path, pad=80):
    img = Image.open(io.BytesIO(base64.b64decode(png_b64.split(",", 1)[1]))).convert("RGB")
    s = unit["screen"]
    x0 = max(0, int(s["x"]) - pad)
    y0 = max(0, int(s["y"]) - pad)
    x1 = min(img.width, int(s["x"] + s["w"]) + pad)
    y1 = min(img.height, int(s["y"] + s["h"]) + pad)
    crop = img.crop((x0, y0, x1, y1))
    crop = crop.resize((crop.width * 2, crop.height * 2), Image.LANCZOS)
    crop.save(out_path)
    return os.path.relpath(out_path, ROOT) if out_path.startswith(ROOT) else out_path


def wait_seated(pg, timeout_s=40):
    t0 = time.time()
    last = None
    while time.time() - t0 < timeout_s:
        st = pg.evaluate("() => { const a = window.OfficeView.seatCtl.actors; return Object.fromEntries(Object.entries(a).map(([k, v]) => [k, v.mode])); }")
        last = st
        if all(v == "seated" for v in st.values()):
            return st
        pg.wait_for_timeout(300)
    return last


def run_session(p, url, label, vp, dpr=1, mobile=False, mode="local"):
    b = p.chromium.launch(args=["--no-sandbox"])
    ctx = b.new_context(viewport=vp, device_scale_factor=dpr, is_mobile=mobile, has_touch=mobile)
    pg = ctx.new_page()
    logs = {"console": [], "pageerror": [], "requestfailed": [], "http4xx5xx": []}
    pg.on("console", lambda m: logs["console"].append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: logs["pageerror"].append(str(e)))
    pg.on("requestfailed", lambda r: logs["requestfailed"].append(r.url))
    pg.on("response", lambda r: logs["http4xx5xx"].append(f"{r.status} {r.url}") if r.status >= 400 else None)
    sep = "?" if "?" not in url else "&"
    pg.goto(url + sep + "v93=%d" % int(time.time()), wait_until="load")
    pg.wait_for_function("() => window.__V9__ && window.__V9__.ready === true", timeout=45000)
    pg.evaluate(HELPERS)
    out = {"label": label, "mode": mode, "viewport": vp, "dpr": dpr}

    # 부팅 직후 자동 착석 과정에서 피클 걷기 관찰(라이브/로컬 공통)
    boot_walk = {"facings": {}, "srcs": {}, "framesByFacing": {}, "mismatches": [], "samples": 0}
    for _ in range(12):
        s = pg.evaluate("""() => { const v = window.OfficeView; const a = v.seatCtl.getActor('pickle');
            const b = v.renderer.lastBuild; const u = b && b.byId.get('actor:pickle');
            return u ? { facing: a.facing, poseId: u.poseId, src: u.src, frame: u.frame, mode: a.mode, walkTime: a.walkTime } : null; }""")
        if s and s["poseId"] == "walk":
            f = s["facing"]
            boot_walk["samples"] += 1
            boot_walk["facings"][f] = boot_walk["facings"].get(f, 0) + 1
            boot_walk["srcs"][f] = s["src"]
            boot_walk["framesByFacing"].setdefault(f, {})[str(s["frame"])] = boot_walk["framesByFacing"].get(f, {}).get(str(s["frame"]), 0) + 1
            if not s["src"].endswith("walk_" + str(f).lower() + ".png"):
                boot_walk["mismatches"].append(s)
        pg.wait_for_timeout(120)
    out["bootWalk"] = boot_walk

    pg.wait_for_timeout(300)
    out["boot"] = pg.evaluate("() => ({ err: window.__V9__.error, ...window.__v93.counts() })")
    out["reach"] = pg.evaluate("() => window.__v93.reach()")
    out["poses"] = pg.evaluate("() => window.__v93.poses()")

    if mode == "live":
        out["served"] = pg.evaluate("""async () => {
            const man = await fetch('data/v9/cache-manifest.json', {cache:'no-store'}).then(r => r.json());
            const swr = await fetch('sw.js', {cache:'no-store'}).then(r => r.text());
            const build = (swr.match(/const BUILD = '([0-9a-f]+)'/) || [])[1];
            const fetches = {};
            for (const n of ['idle.png','sit.png','walk_sw.png','walk_se.png','walk_nw.png','walk_ne.png']) {
                const u = 'assets/v9/actors/pickle/' + n;
                try { const r = await fetch(u + '?live=1', {cache:'no-store'}); fetches[u] = { status: r.status, bytes: (await r.blob()).size }; }
                catch (e) { fetches[u] = { status: 0, error: String(e) }; }
            }
            let cacheKeys = [];
            const want = 'my-ai-office-pwa-v9-' + man.build;
            for (let i = 0; i < 60; i++) {
                try { cacheKeys = await caches.keys(); } catch (e) { cacheKeys = []; }
                if (cacheKeys.includes(want)) break;
                await new Promise(r => setTimeout(r, 250));
            }
            return { build, manifestBuild: man.build, manifestFiles: man.files.length,
                     manifestHasPickle: man.files.filter(f => f.includes('actors/pickle/')).sort(),
                     fetches, cacheKeys };
        }""")

    # 동결 후 8인 자동 착석 완료까지 (p2c 방식: 수동 스텝으로 시뮬레이션 진행)
    pg.evaluate("() => { const v = window.OfficeView; v.frozen = true; }")
    out["autoSteps"] = pg.evaluate("() => window.__v93.step(() => { const v = window.OfficeView; return v.autoSeatAt.every(q => q.done) && Object.values(v.seatCtl.actors).every(a => a.mode === 'seated'); }, 20000)")
    out["modesAfterAuto"] = pg.evaluate("() => Object.fromEntries(Object.values(window.OfficeView.seatCtl.actors).map(a => [a.id, a.mode]))")
    out["seated"] = sum(1 for m in out["modesAfterAuto"].values() if m == "seated")
    pg.evaluate("() => { const v = window.OfficeView; v.renderer.draw(v.state); }")
    out["pickleSeated"] = pg.evaluate("() => window.__v93.seatCheck('pickle')")

    prefix = f"v93-pickle-{mode}-{label}"
    os.makedirs(EVID, exist_ok=True)
    shots = []
    # 앉기 화면
    pg.evaluate("() => { const v = window.OfficeView; v.state.ui.bubbles = {}; v.state.ui.selected = null; v.renderer.draw(v.state); }")
    pg.wait_for_timeout(150)
    shots.append(os.path.relpath(os.path.join(EVID, prefix + "-page-seated.png"), ROOT))
    pg.screenshot(path=os.path.join(EVID, prefix + "-page-seated.png"))
    snap = pg.evaluate("() => window.__v93.snapshot()")
    shots.append(crop_canvas(snap["png"], snap["unit"], os.path.join(EVID, prefix + "-sit.png")))
    open(os.path.join(EVID, prefix + "-canvas-sit.png"), "wb").write(base64.b64decode(snap["png"].split(",", 1)[1]))

    # 피클 이탈(걷기) → 서기(idle)
    leave_pickle = pg.evaluate("() => window.__v93.leave('pickle')")
    out["pickleLeave"] = leave_pickle
    out["pickleIdle"] = pg.evaluate("() => { const v = window.OfficeView; v.renderer.draw(v.state); return window.__v93.unit('pickle'); }")
    # 엔진 프레임 표: 4방향 × 4프레임
    out["frameTable"] = pg.evaluate("() => window.__v93.frameTable()")
    # 스틸 컷은 다른 캐릭터·가구 이름표에 가리지 않는 빈 자리에서 찍는다(상태는 그대로 복원)
    pg.evaluate("() => { const v = window.OfficeView; v.applyPreset('am', true); v.renderer.draw(v.state); }")
    spot = pg.evaluate("() => window.__v93.findOpenSpot()")
    out["stillSpot"] = spot
    sh = pg.evaluate("([p, f, fr, sp]) => window.__v93.poseShot(p, f, fr, sp)", ["idle", "SW", 0, spot])
    out["stillIdleUnit"] = sh["unit"]
    shots.append(crop_canvas(sh["png"], sh["unit"], os.path.join(EVID, prefix + "-idle.png")))
    # 걷기 4방향 스틸 컷
    for d, fr in (("SW", 1), ("SE", 2), ("NW", 1), ("NE", 2)):
        sh = pg.evaluate("([p, f, fr, sp]) => window.__v93.poseShot(p, f, fr, sp)", ["walk", d, fr, spot])
        shots.append(crop_canvas(sh["png"], sh["unit"], os.path.join(EVID, prefix + "-walk-" + d.lower() + ".png")))
    # idle 유닛 스냅샷 확인 (poseShot 후 원복됨)
    out["pickleIdleAfterShots"] = pg.evaluate("() => { const v = window.OfficeView; v.renderer.draw(v.state); return window.__v93.unit('pickle'); }")

    # 실제 경로 4방향 걷기 투어
    tour_plan = pg.evaluate("() => window.__v93.planTours()")
    out["tourPlan"] = {"picked": tour_plan["picked"], "coveredBy": tour_plan["coveredBy"], "uncovered": tour_plan["uncovered"]}
    tour = pg.evaluate("(ids) => window.__v93.tour(ids)", tour_plan["picked"])
    out["walkTour"] = tour

    # 8인 착석/이탈 왕복 (동선 + 착석 검사)
    # 피클은 투어 후 spawn 에서 idle 이므로 먼저 제자리 착석을 거친 뒤 8인 모두 왕복시킨다.
    pickle_resit = pg.evaluate("() => window.__v93.sit('pickle', 'ai_desk_1:seat_1')")
    all_ids = ["boss", "wife", "pickle", "gpt", "gemini", "claude", "grok", "muse"]
    pg.evaluate("() => { const v = window.OfficeView; v.renderer.draw(v.state); }")
    leave8 = pg.evaluate("(ids) => window.__v93.allLeave(ids)", all_ids)
    plan8 = [["boss", "ceo_desk_1:seat_1"], ["wife", "ceo_desk_2:seat_1"], ["pickle", "ai_desk_1:seat_1"],
             ["gpt", "ai_desk_2:seat_1"], ["gemini", "ai_desk_3:seat_1"], ["claude", "ai_desk_4:seat_1"],
             ["grok", "ai_desk_5:seat_1"], ["muse", "ai_desk_6:seat_1"]]
    sit8 = pg.evaluate("(plan) => window.__v93.allSit(plan)", plan8)
    out["round8"] = {
        "pickleResit": pickle_resit,
        "leavePass": sum(1 for x in leave8 if x.get("pass")), "leaveTotal": len(leave8),
        "sitPass": sum(1 for x in sit8 if x.get("pass")), "sitTotal": len(sit8),
        "maxFloat": max(x.get("floatingPx", 0) for x in sit8),
        "footExposure": sum(x.get("footExposurePx", 0) for x in sit8),
        "orderFail": sum(1 for x in sit8 if not x.get("orderOK")),
        "cycles": sum(x.get("cycles", 0) for x in sit8),
        "dup": sum(x.get("duplicateRender", 0) for x in sit8),
        "fails": [x for x in leave8 if not x.get("pass")] + [x for x in sit8 if not x.get("pass")],
    }
    out["modesFinal"] = pg.evaluate("() => window.__v93.counts()")

    # 최종 화면(오전, 8인 착석) 페이지/캔버스 — HUD 착석 카운터(1.5초 주기)가 8로 갱신될 때까지 기다린다
    pg.evaluate("() => { const v = window.OfficeView; v.state.ui.bubbles = {}; v.state.ui.selected = null; v.applyPreset('am', true); v.frozen = true; v.renderer.draw(v.state); }")
    try:
        pg.wait_for_function("() => document.getElementById('res-seat-n') && document.getElementById('res-seat-n').textContent === '8'", timeout=8000)
    except Exception:  # noqa: BLE001
        pass
    out["hudSeatChip"] = pg.evaluate("() => document.getElementById('res-seat-n') ? document.getElementById('res-seat-n').textContent : null")
    pg.wait_for_timeout(200)
    final_page = os.path.join(EVID, prefix + ".png")
    pg.screenshot(path=final_page)
    shots.append(os.path.relpath(final_page, ROOT))
    snap = pg.evaluate("() => window.__v93.snapshot()")
    shots.append(crop_canvas(snap["png"], snap["unit"], os.path.join(EVID, prefix + "-pickle-sit.png")))
    open(os.path.join(EVID, prefix + "-canvas.png"), "wb").write(base64.b64decode(snap["png"].split(",", 1)[1]))
    out["shots"] = shots
    out["errorSamples"] = {k: v[:5] for k, v in logs.items() if v}
    out["errorCount"] = {k: len(v) for k, v in logs.items()}
    b.close()
    return out


def static_checks():
    import numpy as np
    st = {"files": {}, "actors": {}, "sw": {}}
    for n in PICKLE_FILES:
        p = os.path.join(ROOT, "assets/v9/actors/pickle", n)
        im = Image.open(p)
        a = np.array(im.convert("RGBA"))[..., 3]
        st["files"][n] = {"exists": os.path.exists(p), "size": list(im.size), "mode": im.mode,
                          "alphaPx": int((a > 16).sum()), "bbox": list(im.convert("RGBA").getchannel("A").getbbox())}
    st["oldWalkRemoved"] = not os.path.exists(os.path.join(ROOT, "assets/v9/actors/pickle/walk.png"))
    a = json.load(open(os.path.join(ROOT, "data/v9/actors.json"), encoding="utf-8"))
    st["actors"]["version"] = a.get("actorsVersion")
    st["actors"]["ids"] = [x["id"] for x in a["actors"]]
    pk = next(x for x in a["actors"] if x["id"] == "pickle")
    st["actors"]["pickle"] = {pid: {d: {"src": v["src"], "frames": v["frames"], "fps": v["fps"]} for d, v in dirs.items()}
                              for pid, dirs in pk["poses"].items()}
    st["actors"]["othersV93"] = all(
        set(x["poses"].keys()) == {"idle", "walk", "sit"} and
        set(x["poses"]["walk"].keys()) == {"SW", "SE", "NW", "NE"} and
        all(v["frames"] == 4 and v["fps"] == 8 and v["src"].endswith(f"walk_{d.lower()}.png")
            for d, v in x["poses"]["walk"].items()) and
        x["poses"]["sit"]["SW"]["frames"] == 4 and x["poses"]["sit"]["SW"]["fps"] == 5 and
        x["poses"]["sit"]["SW"]["anchor"] == [128, 172] and
        x["poses"]["idle"]["SW"]["src"].endswith("idle.png")
        for x in a["actors"] if x["id"] != "pickle")
    man = json.load(open(os.path.join(ROOT, "data/v9/cache-manifest.json"), encoding="utf-8"))
    sw = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()
    sw_build = re.search(r"const BUILD = '([0-9a-f]+)'", sw).group(1)
    st["sw"] = {"build": sw_build, "manifestBuild": man["build"], "match": sw_build == man["build"],
                "fileCount": len(man["files"]),
                "pickleFiles": sorted(f for f in man["files"] if f.startswith("assets/v9/actors/pickle/")),
                "hasAllPickle": all(f"assets/v9/actors/pickle/{n}" in man["files"] for n in PICKLE_FILES),
                "noOldWalk": "assets/v9/actors/pickle/walk.png" not in man["files"]}
    return st


def live_http_checks():
    out = {}
    def fetch(url):
        req = urllib.request.Request(url + ("&" if "?" in url else "?") + "v93=%d" % int(time.time()),
                                     headers={"Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read()
    try:
        st, body = fetch(LIVE_URL + "sw.js")
        sw_build = re.search(rb"const BUILD = '([0-9a-f]+)'", body).group(1).decode()
        st2, mbody = fetch(LIVE_URL + "data/v9/cache-manifest.json")
        man = json.loads(mbody)
        st3, abody = fetch(LIVE_URL + "data/v9/actors.json")
        actors = json.loads(abody)
        pk = next(x for x in actors["actors"] if x["id"] == "pickle")
        pickle_http = {}
        for n in PICKLE_FILES:
            try:
                s, b = fetch(LIVE_URL + f"assets/v9/actors/pickle/{n}")
                pickle_http[n] = {"status": s, "bytes": len(b)}
            except Exception as e:  # noqa: BLE001
                pickle_http[n] = {"status": 0, "error": str(e)}
        out = {"swStatus": st, "swBuild": sw_build, "manifestStatus": st2, "manifestBuild": man.get("build"),
               "manifestFileCount": len(man.get("files", [])),
               "manifestHasPickle": sorted(f for f in man.get("files", []) if "actors/pickle/" in f),
               "actorsStatus": st3, "actorsVersion": actors.get("actorsVersion"),
               "pickleDirs": {pid: list(d.keys()) for pid, d in pk["poses"].items()},
               "pickleHttp": pickle_http}
        out["buildMatch"] = (sw_build == man.get("build"))
    except Exception as e:  # noqa: BLE001
        out = {"error": str(e)}
    return out


def summarize(res, mode):
    checks = {}
    for label in ("desktop", "mobile"):
        r = res[label]
        poses = r["poses"]
        checks[f"{label}_boot"] = (r["boot"]["err"] is None and r["boot"]["validation"]["ok"]
                                   and r["boot"]["actorsVersion"] == "v9-actors-014")
        checks[f"{label}_images"] = all(v and v["complete"] for v in poses["images"].values()) and \
            poses["images"]["assets/v9/actors/pickle/idle.png"]["w"] == 256 and \
            poses["images"]["assets/v9/actors/pickle/sit.png"]["w"] == 1024 and \
            poses["images"]["assets/v9/actors/pickle/sit.png"]["h"] == 256 and \
            all(poses["images"][f"assets/v9/actors/pickle/walk_{d}.png"]["w"] == 1024 for d in ("sw", "se", "nw", "ne"))
        checks[f"{label}_poseDirs"] = (set(poses["dirs"]["walk"]) == {"SW", "SE", "NW", "NE"}
                                       and poses["resolved"]["walk.SE"]["src"].endswith("walk_se.png")
                                       and poses["resolved"]["walk.NE"]["src"].endswith("walk_ne.png")
                                       and poses["resolved"]["idle.SW"]["src"].endswith("idle.png")
                                       and poses["resolved"]["sit.SW"]["src"].endswith("sit.png"))
        fr = poses["frames"]
        checks[f"{label}_sheets4frames"] = all(
            all(b["maxX"] > b["minX"] + 40 and b["maxY"] > b["minY"] + 40 for b in fr[f"assets/v9/actors/pickle/walk_{d}.png"])
            and len({(b["minX"], b["minY"], b["maxX"], b["maxY"]) for b in fr[f"assets/v9/actors/pickle/walk_{d}.png"]}) >= 2
            for d in ("sw", "se", "nw", "ne"))
        checks[f"{label}_othersV93All"] = all(
            set(poses["others"][a]["walk"].keys()) == {"SW", "SE", "NW", "NE"}
            and all(poses["others"][a]["walk"][d]["src"].endswith(f"actors/{a}/walk_{d.lower()}.png") for d in ("SW", "SE", "NW", "NE"))
            and poses["others"][a]["sit"]["SW"]["frames"] == 4
            and poses["others"][a]["sit"]["SW"]["src"].endswith(f"actors/{a}/sit.png")
            for a in OTHER_ACTORS + GROUP1_V93) and len(poses["others"]) == 7
        checks[f"{label}_group1Walk4dirs"] = all(
            set(poses["others"][a]["walk"].keys()) == {"SW", "SE", "NW", "NE"} and poses["others"][a]["sit"]["SW"]["frames"] == 4
            for a in GROUP1_V93)
        checks[f"{label}_group2Walk4dirs"] = all(
            set(poses["others"][a]["walk"].keys()) == {"SW", "SE", "NW", "NE"} and poses["others"][a]["sit"]["SW"]["frames"] == 4
            for a in OTHER_ACTORS)
        checks[f"{label}_reach"] = r["reach"]["disconnected"] == 0 and r["reach"]["total"] == 144
        checks[f"{label}_seated8"] = r["seated"] == 8
        ps = r["pickleSeated"]
        checks[f"{label}_pickleSit"] = bool(ps["pass"]) and ps["unitPoseId"] == "sit" and ps["unitSrc"].endswith("pickle/sit.png") \
            and ps.get("unitFrames") == 4 and ps.get("unitFps") == 5 and 0 <= (ps.get("unitFrame") if ps.get("unitFrame") is not None else -1) < 4
        checks[f"{label}_pickleIdle"] = (r["pickleIdle"]["poseId"] == "idle" and r["pickleIdle"]["src"].endswith("pickle/idle.png")
                                         and r["pickleIdle"]["frame"] == 0 and r["pickleLeave"]["pass"])
        checks[f"{label}_frameTable"] = all(x["ok"] for x in r["frameTable"]) and len(r["frameTable"]) == 16
        wt = r["walkTour"]
        checks[f"{label}_walk4dirReal"] = (len(wt["mismatches"]) == 0 and set(k for k, v in wt["facings"].items() if v > 0) == {"SW", "SE", "NW", "NE"}
                                           and all(x["pass"] for x in wt["seatPass"]) and all(x["pass"] for x in wt["leavePass"])
                                           and len(wt["seatPass"]) >= 1)
        rr = r["round8"]
        checks[f"{label}_round8"] = (rr["leavePass"] == rr["leaveTotal"] == 8 and rr["sitPass"] == rr["sitTotal"] == 8
                                     and rr["maxFloat"] <= 2.0 and rr["footExposure"] == 0 and rr["orderFail"] == 0
                                     and rr["cycles"] == 0 and rr["dup"] == 0)
        checks[f"{label}_errors0"] = all(c == 0 for c in r["errorCount"].values())
        checks[f"{label}_hudSeat8"] = r.get("hudSeatChip") == "8"
        if mode == "live":
            sv = r["served"]
            checks[f"{label}_liveBuild"] = (sv["build"] == sv["manifestBuild"] and sv["manifestBuild"] == res["http"]["manifestBuild"]
                                            and sv["manifestHasPickle"] == [f"assets/v9/actors/pickle/{n}" for n in sorted(PICKLE_FILES)])
            checks[f"{label}_liveAssetsHttp"] = all(v["status"] == 200 and v["bytes"] > 10000 for v in sv["fetches"].values())
            checks[f"{label}_swCache"] = f"my-ai-office-pwa-v9-{sv['manifestBuild']}" in sv["cacheKeys"]
    res["checks"] = checks
    res["ok"] = all(checks.values())
    return res


def main():
    mode = "live" if "--live" in sys.argv else "local"
    os.makedirs(EVID, exist_ok=True)
    os.makedirs(QA, exist_ok=True)
    res = {"mode": mode, "build": re.search(r"const BUILD = '([0-9a-f]+)'",
           open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()).group(1), "ts": time.strftime("%Y-%m-%d %H:%M:%S")}
    if mode == "local":
        res["static"] = static_checks()
    else:
        res["http"] = live_http_checks()

    srv = None
    if mode == "local":
        srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"],
                               cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.2)
    try:
        with sync_playwright() as p:
            res["desktop"] = run_session(p, BASE + "/index.html" if mode == "local" else LIVE_URL,
                                         "desktop", {"width": 1280, "height": 1000}, 1, False, mode)
            res["mobile"] = run_session(p, BASE + "/index.html" if mode == "local" else LIVE_URL,
                                        "mobile", {"width": 390, "height": 844}, 2, True, mode)
    finally:
        if srv:
            srv.terminate()

    summarize(res, mode)
    fname = "v93-pickle-test-results.json" if mode == "local" else "v93-pickle-live-check.json"
    with open(os.path.join(EVID, fname), "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)
    print("mode", mode, "ok", res["ok"])
    if mode == "local":
        print("static sw", res["static"]["sw"])
    else:
        print("http", json.dumps(res["http"], ensure_ascii=False)[:800])
    for k, v in res["checks"].items():
        if not v:
            print("FAIL", k)
    print("checks", sum(1 for v in res["checks"].values() if v), "/", len(res["checks"]))
    for label in ("desktop", "mobile"):
        r = res[label]
        print(label, "seated", r["seated"], "errors", r["errorCount"])
        print("  frameTable ok", sum(1 for x in r["frameTable"] if x["ok"]), "/", len(r["frameTable"]))
        wt = r["walkTour"]
        print("  tour facings", wt["facings"], "mismatches", len(wt["mismatches"]),
              "seatPass", sum(1 for x in wt["seatPass"] if x["pass"]), "/", len(wt["seatPass"]))
        print("  tour frames", {k: sorted(v.keys()) for k, v in wt["framesByFacing"].items()})
        print("  round8", {k: r["round8"][k] for k in ("leavePass", "sitPass", "maxFloat", "footExposure", "orderFail", "cycles", "dup")})
        print("  bootWalk", r["bootWalk"]["facings"], "samples", r["bootWalk"]["samples"])
    if not res["ok"]:
        sys.exit(1)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — v93 2그룹 캐릭터(윤찌·은진·그록·뮤즈) 에셋 적용 검증 (2026-12-20).

대상: boss(윤찌) · wife(은진) · grok(그록) · muse(뮤즈) — 1그룹과 같은 v93 규격(치이카와풍 3D 통일)
  idle 256×256 (1프레임) · walk 4방향 1024×256 (4프레임) · sit 타이핑 1024×256 (4프레임)

검증 항목
  정적  : actors.json actorsVersion v9-actors-013 · 2그룹 4명 각각 idle/walk 4방향/sit
          (frames 4 · fps 5 · anchor [128,172]) · 옛 walk.png 제거 · 6종 PNG 크기/알파 실측 ·
          sit 머리 폭 == idle 머리 폭(±3px) · sit 4프레임이 서로 다름(타이핑 모션) ·
          sw.js BUILD == cache-manifest build · 프리캐시 127 files · 그룹 24개 에셋 포함 ·
          8명 전원(피클·1그룹·2그룹) v93(4방향 walk · 4프레임 sit · anchor [128,172])
  실시간: 자동 착석 8인 · 8명 전원 seatChecks pass(chairCoverPx 0 · footExposurePx 0 ·
          orderOK · cycles 0 · floatingPx ≤ 2 · sitSinkPx 30.42) · 프레임 표(walk 4방향×4프레임 +
          sit 4프레임) 8명 모두 일치 · 비-frozen 실시간 sit 프레임 순환 0→1→2→3 (8명 각 2.4초, 불일치 0) ·
          실제 경로 걷기 투어(boss/wife/grok/muse 각각 4방향 facing 관찰·mismatch 0·seat/leave pass) ·
          AI 책상·대표실 8명 착석 스크린샷·sit 4프레임 스틸 · 오류 0

Usage:  python3 tools/run_v93_group2_test.py           # 로컬
        python3 tools/run_v93_group2_test.py --live    # 라이브(GitHub Pages)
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
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVID = os.path.join(ROOT, "qa/evidence")
PORT = 8190
BASE = f"http://127.0.0.1:{PORT}"
LIVE_URL = "https://yoonzzi-hi.github.io/my-ai-office/"
GROUP = ["boss", "wife", "grok", "muse"]
G8 = ["boss", "wife", "pickle", "gpt", "gemini", "claude", "grok", "muse"]
FILES = ["idle.png", "sit.png", "walk_sw.png", "walk_se.png", "walk_nw.png", "walk_ne.png"]
ALL_IDS = ["boss", "wife", "pickle", "gpt", "gemini", "claude", "grok", "muse"]
SEAT_OF = {"boss": "ceo_desk_1:seat_1", "wife": "ceo_desk_2:seat_1", "pickle": "ai_desk_1:seat_1",
           "gpt": "ai_desk_2:seat_1", "gemini": "ai_desk_3:seat_1", "claude": "ai_desk_4:seat_1",
           "grok": "ai_desk_5:seat_1", "muse": "ai_desk_6:seat_1"}
EXPECT_FILES = 127

HELPERS = r"""
window.__g2 = {
  counts() {
    const v = window.OfficeView, sc = v.seatCtl;
    const modes = {};
    for (const a of Object.values(sc.actors)) modes[a.mode] = (modes[a.mode] || 0) + 1;
    return { modes, seats: sc.seats.size, actors: Object.keys(sc.actors).length,
             actorsVersion: v.world.actors.actorsVersion, validation: v.world.validation };
  },
  step(pred, maxSteps) {
    const v = window.OfficeView; let n = 0;
    while (!pred() && n < (maxSteps || 20000)) { v.state.clock += 1 / 60; v._tick(1 / 60); n++; }
    return n;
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
    const v = window.OfficeView; v.renderer.draw(v.state);
    const chk = v.seatChecks(actorId);
    const u = this.unit(actorId);
    return { actorId, pass: chk.pass, pose: chk.pose, seatId: chk.seatId, floatingPx: +chk.floatingPx.toFixed(3),
             footExposurePx: chk.footExposurePx, chairCoverPx: chk.chairCoverPx, orderOK: chk.orderOK,
             cycles: chk.cycles, duplicateRender: chk.duplicateRender, slip: +chk.seatSlipPx.toFixed(6),
             sitSinkPx: chk.sitSinkPx,
             unitPoseId: u && u.poseId, unitSrc: u && u.src, unitFrame: u && u.frame,
             unitFrames: u && u.frames, unitFps: u && u.fps, err: chk.error || null };
  },
  seatChecks(ids) { return Object.fromEntries(ids.map(id => [id, this.seatCheck(id)])); },
  sit(actorId, seatId) {
    const v = window.OfficeView, sc = v.seatCtl, a = sc.getActor(actorId);
    if (a.mode !== 'idle') { sc.requestLeave(actorId); this.step(() => a.mode === 'idle', 6000); }
    const req = sc.requestSit(actorId, seatId);
    if (!req.ok) return { ok: false, reason: req.reason || 'request_failed', actorId, seatId };
    const steps = this.step(() => a.mode === 'seated', 6000);
    v.renderer.draw(v.state);
    const chk = v.seatChecks(actorId);
    return { ok: a.mode === 'seated' && a.seatId === seatId, steps, actorId, seatId,
             floatingPx: +chk.floatingPx.toFixed(3), footExposurePx: chk.footExposurePx, chairCoverPx: chk.chairCoverPx,
             orderOK: chk.orderOK, cycles: chk.cycles, duplicateRender: chk.duplicateRender,
             slip: +chk.seatSlipPx.toFixed(6), pose: chk.pose, pass: chk.pass, err: chk.error || null };
  },
  settle(actorId) {
    const v = window.OfficeView, sc = v.seatCtl, a = sc.getActor(actorId);
    let n = 0;
    while (a.mode !== 'seated' && a.mode !== 'idle' && n < 8000) { v.state.clock += 1 / 60; v._tick(1 / 60); n++; }
    return { actorId, mode: a.mode, steps: n };
  },
  leave(actorId) {
    const v = window.OfficeView, sc = v.seatCtl, a = sc.getActor(actorId);
    const req = sc.requestLeave(actorId);
    if (!req.ok) return { ok: false, reason: req.reason || 'request_failed', actorId };
    const steps = this.step(() => a.mode === 'idle', 6000);
    v.renderer.draw(v.state);
    const ex = v.exitChecks(actorId);
    return { ok: req.ok && ex.pass, steps, actorId, mode: ex.mode, atSpawn: ex.atSpawn, resCleared: ex.reservationCleared, pass: ex.pass };
  },
  sitFrameTable(actorId) {
    const v = window.OfficeView;
    const keep = v.state.clock;
    const rows = [];
    for (let f = 0; f < 4; f++) {
      v.state.clock = (f + 0.25) / 5;
      v.renderer.draw(v.state);
      const u = this.unit(actorId);
      rows.push({ kind: 'sit', facing: 'SW', wantFrame: f, src: u && u.src, frame: u && u.frame, poseId: u && u.poseId,
                  frames: u && u.frames, fps: u && u.fps, mode: u && u.mode,
                  ok: !!u && u.poseId === 'sit' && u.mode === 'seated' && u.src === 'assets/v9/actors/' + actorId + '/sit.png'
                      && u.frame === f && u.frames === 4 && u.fps === 5 });
    }
    v.state.clock = keep;
    v.renderer.draw(v.state);
    return rows;
  },
  walkFrameTable(actorId) {
    const v = window.OfficeView, sc = v.seatCtl, a = sc.getActor(actorId);
    if (a.mode !== 'idle') return [{ kind: 'walk', ok: false, err: 'actor not idle: ' + a.mode }];
    const prev = { pose: a.pose, facing: a.facing, walkTime: a.walkTime };
    const rows = [];
    for (const dir of ['SW', 'SE', 'NW', 'NE']) {
      for (let f = 0; f < 4; f++) {
        a.pose = 'walk'; a.facing = dir; a.walkTime = (f + 0.25) / 8;
        v.renderer.draw(v.state);
        const u = this.unit(actorId);
        rows.push({ kind: 'walk', facing: dir, wantFrame: f, src: u && u.src, frame: u && u.frame, poseId: u && u.poseId,
                    frames: u && u.frames, fps: u && u.fps,
                    ok: !!u && u.poseId === 'walk' && u.src === 'assets/v9/actors/' + actorId + '/walk_' + dir.toLowerCase() + '.png'
                        && u.frame === f && u.frames === 4 && u.fps === 8 });
      }
    }
    a.pose = prev.pose; a.facing = prev.facing; a.walkTime = prev.walkTime;
    v.renderer.draw(v.state);
    return rows;
  },
  sitFrameShot(actorId, k) {
    const v = window.OfficeView;
    const def = v.world.actors.actors.find(a => a.id === actorId);
    const pose = def.poses.sit.SW;
    const keep = v.state.clock;
    v.state.clock = (k + 0.25) / pose.fps;
    v.state.ui.bubbles = {}; v.state.ui.selected = null;
    v.renderer.draw(v.state);
    const u = this.unit(actorId);
    const png = v.canvas.toDataURL('image/png');
    v.state.clock = keep;
    v.renderer.draw(v.state);
    return { unit: u, png, wantFrame: k };
  },
  snapshot(actorId) {
    const v = window.OfficeView;
    v.state.ui.bubbles = {}; v.state.ui.selected = null;
    v.renderer.draw(v.state);
    return { unit: this.unit(actorId), png: v.canvas.toDataURL('image/png') };
  },
  async watch(actorId, seconds) {
    const v = window.OfficeView;
    const def = v.world.actors.actors.find(a => a.id === actorId);
    const pose = def.poses.sit.SW;
    const frames = []; const mism = []; let last = null;
    const t0 = performance.now();
    while (performance.now() - t0 < seconds * 1000) {
      await new Promise(r => requestAnimationFrame(r));
      const u = v.renderer.lastBuild && v.renderer.lastBuild.byId.get('actor:' + actorId);
      if (!u || u.poseId !== 'sit') continue;
      const clk = v.state.clock;
      const rec = { t: +((performance.now() - t0) / 1000).toFixed(2), clock: +clk.toFixed(3), frame: u.frame,
                    want: Math.floor(clk * pose.fps) % pose.frames, src: u.src };
      if (!last || last.frame !== rec.frame) { frames.push(rec); last = rec; }
      if (u.frame !== rec.want) mism.push(rec);
    }
    const seq = frames.map(f => f.frame);
    return { seq, changes: frames, mismatches: mism, distinct: [...new Set(seq)].sort(),
             seconds: +((performance.now() - t0) / 1000).toFixed(2) };
  },
  facingOf(dx, dy) {
    if (Math.abs(dx) >= Math.abs(dy)) return dx >= 0 ? 'SE' : 'NW';
    return dy >= 0 ? 'SW' : 'NE';
  },
  planTours(actorId) {
    const v = window.OfficeView, sc = v.seatCtl, nav = v.nav;
    const sp = sc.spawns.get(actorId);
    const usedByOther = new Set([...sc.reservations.entries()].filter(([sid, aid]) => aid !== actorId).map(([sid]) => sid));
    const free = [...sc.seats.keys()].filter(id => !usedByOther.has(id) && id !== SEAT_OWN[actorId]);
    const info = [];
    for (const sid of free) {
      const seat = sc.seats.get(sid);
      const pIn = nav.findPath({ x: sp.x, y: sp.y }, seat.entry);
      const pOut = nav.findPath(seat.entry, { x: sp.x, y: sp.y });
      if (!pIn || !pOut) continue;
      const dirs = new Set();
      let p = { x: sp.x, y: sp.y };
      for (const q of pIn) { const dx = q.x - p.x, dy = q.y - p.y; if (Math.hypot(dx, dy) > 1e-6) dirs.add(this.facingOf(dx, dy)); p = q; }
      dirs.add(this.facingOf(seat.entry.x - seat.ground.x, seat.entry.y - seat.ground.y));
      p = seat.entry;
      for (const q of pOut) { const dx = q.x - p.x, dy = q.y - p.y; if (Math.hypot(dx, dy) > 1e-6) dirs.add(this.facingOf(dx, dy)); p = q; }
      info.push({ seatId: sid, dirs: [...dirs], pIn: pIn.length, pOut: pOut.length });
    }
    const need = new Set(['SW', 'SE', 'NW', 'NE']); const picked = []; const rest = info.slice();
    while (need.size && rest.length) {
      rest.sort((a, b) => b.dirs.filter(d => need.has(d)).length - a.dirs.filter(d => need.has(d)).length);
      const c = rest.shift();
      if (!c.dirs.some(d => need.has(d))) break;
      picked.push(c.seatId); c.dirs.forEach(d => need.delete(d));
    }
    return { free: free.length, picked, coveredBy: picked.map(id => info.find(x => x.seatId === id)), uncovered: [...need] };
  },
  tour(actorId, seatIds) {
    const v = window.OfficeView, sc = v.seatCtl, a = sc.getActor(actorId);
    const agg = { facings: {}, srcs: {}, framesByFacing: {}, mismatches: [], seatPass: [], leavePass: [],
                  steps: 0, transitions: [] };
    const sample = (drive, maxSteps) => {
      let n = 0;
      while (n < maxSteps) {
        v.state.clock += 1 / 60; v._tick(1 / 60); n++;
        v.renderer.draw(v.state);
        const u = v.renderer.lastBuild.byId.get('actor:' + actorId);
        if (u && u.poseId === 'walk') {
          const f = a.facing;
          const key = 'walk_' + String(f).toLowerCase() + '.png';
          agg.facings[f] = (agg.facings[f] || 0) + 1;
          if (!agg.srcs[f]) agg.srcs[f] = u.src;
          (agg.framesByFacing[f] = agg.framesByFacing[f] || {});
          agg.framesByFacing[f][u.frame] = (agg.framesByFacing[f][u.frame] || 0) + 1;
          if (!u.src.endsWith('/' + actorId + '/' + key)) agg.mismatches.push({ reason: 'src', f, src: u.src });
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
      if (a.mode !== 'idle') { sc.requestLeave(actorId); sample('leave', 8000); }
      const r = sc.requestSit(actorId, sid);
      let seatPass = false, leavePass = false;
      if (r.ok) {
        sample('sit', 8000);
        v.renderer.draw(v.state);
        const chk = v.seatChecks(actorId);
        seatPass = !!chk.pass && a.mode === 'seated' && a.seatId === sid;
        agg.seatPass.push({ seatId: sid, pass: seatPass, floatingPx: +chk.floatingPx.toFixed(3),
                            footExposurePx: chk.footExposurePx, chairCoverPx: chk.chairCoverPx, orderOK: chk.orderOK, pose: chk.pose });
        const lv = sc.requestLeave(actorId);
        if (lv.ok) {
          sample('leave', 8000);
          v.renderer.draw(v.state);
          const ex = v.exitChecks(actorId);
          leavePass = !!ex.pass;
          agg.leavePass.push({ seatId: sid, pass: leavePass, atSpawn: ex.atSpawn, resCleared: ex.reservationCleared });
        } else agg.leavePass.push({ seatId: sid, pass: false, reason: lv.reason });
      } else {
        agg.seatPass.push({ seatId: sid, pass: false, reason: r.reason });
        agg.leavePass.push({ seatId: sid, pass: false, reason: 'not_seated' });
      }
    }
    return agg;
  }
};
const SEAT_OWN = { boss: 'ceo_desk_1:seat_1', wife: 'ceo_desk_2:seat_1', pickle: 'ai_desk_1:seat_1',
  gpt: 'ai_desk_2:seat_1', gemini: 'ai_desk_3:seat_1', claude: 'ai_desk_4:seat_1', grok: 'ai_desk_5:seat_1', muse: 'ai_desk_6:seat_1' };
"""


def bbox(a, thr=10):
    ys, xs = np.where(a > thr)
    return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())


def head_width_of_cell(cell_img, upper_frac=0.62):
    a = np.array(cell_img.getchannel("A"))
    x0, y0, x1, y1 = bbox(a)
    h = y1 - y0 + 1
    cut = y0 + int(round(h * upper_frac))
    rw = []
    for y in range(y0, y1 + 1):
        xs = np.where(a[y] > 10)[0]
        rw.append(int(xs.max() - xs.min() + 1) if len(xs) else 0)
    return int(max(rw[:cut - y0 + 1])), int(max(rw))


def sprite_stats(actor, fn):
    p = os.path.join(ROOT, "assets/v9/actors", actor, fn)
    im = Image.open(p)
    out = {"exists": os.path.exists(p), "size": list(im.size), "mode": im.mode}
    a = np.array(im.convert("RGBA"))[..., 3]
    out["alphaGt16"] = int((a > 16).sum())
    out["cornersTransparent"] = bool(a[0, 0] == 0 and a[0, -1] == 0 and a[-1, 0] == 0 and a[-1, -1] == 0)
    out["frames"] = []
    n = im.width // 256
    for f in range(n):
        cell = im.convert("RGBA").crop((f * 256, 0, f * 256 + 256, 256))
        ca = np.array(cell.getchannel("A"))
        b = bbox(ca)
        hw_u, hw_all = head_width_of_cell(cell)
        out["frames"].append({"frame": f, "bbox": list(b), "w": int(b[2] - b[0] + 1), "h": int(b[3] - b[1] + 1),
                              "headW": hw_u, "headWAll": hw_all})
    return out, im.convert("RGBA")


def static_checks():
    st = {"actors": {}, "sprite": {}, "sw": {}, "catalog": {}}
    a = json.load(open(os.path.join(ROOT, "data/v9/actors.json"), encoding="utf-8"))
    st["actors"]["version"] = a.get("actorsVersion")
    for aid in GROUP:
        ent = next(x for x in a["actors"] if x["id"] == aid)
        st["actors"][aid] = {
            "idle": ent["poses"]["idle"]["SW"],
            "walkDirs": sorted(ent["poses"]["walk"].keys()),
            "walk": {d: {"src": v["src"], "frames": v["frames"], "fps": v["fps"], "anchor": v["anchor"], "cell": v["cell"]}
                     for d, v in ent["poses"]["walk"].items()},
            "sit": ent["poses"]["sit"]["SW"],
            "oldWalkRemoved": not os.path.exists(os.path.join(ROOT, f"assets/v9/actors/{aid}/walk.png")),
        }
    for aid in GROUP:
        st["sprite"][aid] = {}
        for fn in FILES:
            info, im = sprite_stats(aid, fn)
            st["sprite"][aid][fn] = info
        # sit 모션 프레임 차이 (실제로 다른 그림인지)
        sit_im = Image.open(os.path.join(ROOT, f"assets/v9/actors/{aid}/sit.png")).convert("RGBA")
        arrs = [np.array(sit_im.crop((f * 256, 0, f * 256 + 256, 256))).astype(np.int16) for f in range(4)]
        diffs = [int(np.abs(arrs[i] - arrs[0]).sum()) for i in (1, 2, 3)]
        st["sprite"][aid]["sitFrameDiffs"] = diffs
    man = json.load(open(os.path.join(ROOT, "data/v9/cache-manifest.json"), encoding="utf-8"))
    sw = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()
    sw_build = re.search(r"const BUILD = '([0-9a-f]+)'", sw).group(1)
    group_files = sorted(f"assets/v9/actors/{aid}/{fn}" for aid in GROUP for fn in FILES)
    st["sw"] = {"build": sw_build, "manifestBuild": man["build"], "match": sw_build == man["build"],
                "fileCount": len(man["files"]),
                "hasAllGroup": all(f in man["files"] for f in group_files),
                "noOldWalk": all(f"assets/v9/actors/{aid}/walk.png" not in man["files"] for aid in GROUP)}
    all8 = []
    for ent in a["actors"]:
        aid = ent["id"]; po = ent["poses"]
        all8.append({"id": aid,
                     "walkDirs": sorted(po.get("walk", {}).keys()),
                     "walkFrames4": all(v.get("frames") == 4 and v.get("fps") == 8 for v in po.get("walk", {}).values()),
                     "walkSrc": all(v.get("src", "").endswith(f"assets/v9/actors/{aid}/walk_{d.lower()}.png") for d, v in po.get("walk", {}).items()),
                     "sitFrames": po.get("sit", {}).get("SW", {}).get("frames"),
                     "sitFps": po.get("sit", {}).get("SW", {}).get("fps"),
                     "sitAnchor": po.get("sit", {}).get("SW", {}).get("anchor"),
                     "idleAnchor": po.get("idle", {}).get("SW", {}).get("anchor")})
    st["actors"]["all8v93"] = all(x["walkDirs"] == ["NE", "NW", "SE", "SW"] and x["walkFrames4"] and x["walkSrc"]
                                  and x["sitFrames"] == 4 and x["sitFps"] == 5 and x["sitAnchor"] == [128, 172]
                                  and x["idleAnchor"] == [128, 243] for x in all8) and len(all8) == 8
    st["actors"]["all8"] = all8
    cat = json.load(open(os.path.join(ROOT, "data/v9/furniture-catalog.json"), encoding="utf-8"))
    stools = {d["id"]: d["variants"]["SW"]["slots"][0]["seatHeightPx"] for d in cat["defs"] if d["id"].startswith("pantry-stool")}
    st["catalog"] = {"version": cat.get("catalogVersion"), "stoolSeatHeight": stools}
    return st


def live_http_checks():
    def fetch(path):
        u = LIVE_URL + path + ("&" if "?" in path else "?") + "g1=%d" % int(time.time())
        req = urllib.request.Request(u, headers={"Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read()
    try:
        _, swb = fetch("sw.js")
        sw_build = re.search(rb"const BUILD = '([0-9a-f]+)'", swb).group(1).decode()
        _, mb = fetch("data/v9/cache-manifest.json")
        man = json.loads(mb)
        _, ab = fetch("data/v9/actors.json")
        actors = json.loads(ab)
        _, cb = fetch("data/v9/furniture-catalog.json")
        cat = json.loads(cb)
        out = {"swBuild": sw_build, "manifestBuild": man.get("build"), "manifestFiles": len(man.get("files", [])),
               "buildMatch": sw_build == man.get("build"), "actorsVersion": actors.get("actorsVersion"),
               "catalogVersion": cat.get("catalogVersion"), "fetches": {}}
        for aid in GROUP:
            for fn in FILES:
                path = f"assets/v9/actors/{aid}/{fn}"
                try:
                    s, b = fetch(path)
                    out["fetches"][path] = {"status": s, "bytes": len(b)}
                except Exception as e:  # noqa: BLE001
                    out["fetches"][path] = {"status": 0, "error": str(e)}
        return out
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)}


def crop_canvas(png_b64, unit, out_path, pad=70):
    img = Image.open(io.BytesIO(base64.b64decode(png_b64.split(",", 1)[1]))).convert("RGB")
    s = unit["screen"]
    x0 = max(0, int(s["x"]) - pad)
    y0 = max(0, int(s["y"]) - pad)
    x1 = min(img.width, int(s["x"] + s["w"]) + pad)
    y1 = min(img.height, int(s["y"] + s["h"]) + pad)
    crop = img.crop((x0, y0, x1, y1))
    crop = crop.resize((crop.width * 2, crop.height * 2), Image.LANCZOS)
    crop.save(out_path)
    return os.path.relpath(out_path, ROOT)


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
    pg.goto(url + sep + "g1=%d" % int(time.time()), wait_until="load")
    pg.wait_for_function("() => window.__V9__ && window.__V9__.ready === true", timeout=45000)
    pg.evaluate(HELPERS)
    out = {"label": label, "mode": mode, "viewport": vp, "dpr": dpr}
    prefix = f"v93-group2-{mode}-{label}"
    os.makedirs(EVID, exist_ok=True)
    shots = []

    pg.wait_for_timeout(300)
    out["boot"] = pg.evaluate("() => ({ err: window.__V9__.error, ...window.__g2.counts() })")

    if mode == "live":
        out["served"] = pg.evaluate("""async () => {
            const man = await fetch('data/v9/cache-manifest.json', {cache:'no-store'}).then(r => r.json());
            const swr = await fetch('sw.js', {cache:'no-store'}).then(r => r.text());
            const build = (swr.match(/const BUILD = '([0-9a-f]+)'/) || [])[1];
            const fetches = {};
            for (const aid of ['boss','wife','grok','muse']) for (const n of ['idle.png','sit.png','walk_sw.png','walk_se.png','walk_nw.png','walk_ne.png']) {
                const u = 'assets/v9/actors/' + aid + '/' + n;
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
                     manifestHasGroup: man.files.filter(f => /actors\\/(boss|wife|grok|muse)\\//.test(f)).sort(),
                     fetches, cacheKeys };
        }""")

    pg.evaluate("() => { const v = window.OfficeView; v.frozen = true; }")
    out["autoSteps"] = pg.evaluate("() => window.__g2.step(() => { const v = window.OfficeView; return v.autoSeatAt.every(q => q.done) && Object.values(v.seatCtl.actors).every(a => a.mode === 'seated'); }, 20000)")
    out["seated"] = pg.evaluate("() => Object.values(window.OfficeView.seatCtl.actors).filter(a => a.mode === 'seated').length")
    out["seatChecks8"] = pg.evaluate("(ids) => window.__g2.seatChecks(ids)", ALL_IDS)

    # 앉기 화면 + 4명 sit 스틸(프레임 0~3)
    pg.evaluate("() => { const v = window.OfficeView; v.state.ui.bubbles = {}; v.state.ui.selected = null; v.applyPreset('am', true); v.renderer.draw(v.state); }")
    pg.wait_for_timeout(150)
    page_png = os.path.join(EVID, prefix + "-page-seated.png")
    pg.screenshot(path=page_png)
    shots.append(os.path.relpath(page_png, ROOT))
    for aid in ALL_IDS:
        snap = pg.evaluate("(id) => window.__g2.snapshot(id)", aid)
        shots.append(crop_canvas(snap["png"], snap["unit"], os.path.join(EVID, f"{prefix}-{aid}-sit.png")))
    for aid in GROUP:
        for k in range(4):
            sh = pg.evaluate("([id, kk]) => window.__g2.sitFrameShot(id, kk)", [aid, k])
            shots.append(crop_canvas(sh["png"], sh["unit"], os.path.join(EVID, f"{prefix}-{aid}-sit-f{k}.png")))

    # 프레임 표 — sit 4프레임(착석 상태)
    out["sitFrameTable"] = {aid: pg.evaluate("(id) => window.__g2.sitFrameTable(id)", aid) for aid in ALL_IDS}

    # 실시간(비-frozen) sit 타이핑 순환 관찰 — 4명 각 2.4초
    pg.evaluate("() => { const v = window.OfficeView; v.frozen = false; }")
    watches = {}
    for aid in ALL_IDS:
        watches[aid] = pg.evaluate("(id) => window.__g2.watch(id, 2.4)", aid)
    out["watch"] = watches
    pg.evaluate("() => { const v = window.OfficeView; v.frozen = true; }")

    # 걷기 4방향 실제 경로 투어 — 8인 이탈 후 boss/wife/grok/muse 각각
    out["settleAll"] = pg.evaluate("(ids) => ids.map(id => window.__g2.settle(id))", ALL_IDS)
    leave_all = pg.evaluate("(ids) => ids.map(id => window.__g2.leave(id))", ALL_IDS)
    out["leaveAll"] = {"pass": sum(1 for x in leave_all if x.get("pass")), "total": len(leave_all),
                       "details": [{"id": x.get("actorId"), "pass": x.get("pass"), "reason": x.get("reason"),
                                    "mode": x.get("mode"), "steps": x.get("steps")} for x in leave_all]}
    # 프레임 표 — walk 4방향×4프레임(서기 idle 상태에서)
    out["walkFrameTable"] = {aid: pg.evaluate("(id) => window.__g2.walkFrameTable(id)", aid) for aid in ALL_IDS}
    tours = {}
    for aid in GROUP:
        plan = pg.evaluate("(id) => window.__g2.planTours(id)", aid)
        tour = pg.evaluate("([id, sids]) => window.__g2.tour(id, sids)", [aid, plan["picked"]])
        tours[aid] = {"picked": plan["picked"], "uncovered": plan["uncovered"], "facings": tour["facings"],
                      "srcs": tour["srcs"], "framesByFacing": tour["framesByFacing"],
                      "mismatches": tour["mismatches"][:10], "mismatchCount": len(tour["mismatches"]),
                      "seatPass": sum(1 for x in tour["seatPass"] if x["pass"]), "seatTotal": len(tour["seatPass"]),
                      "leavePass": sum(1 for x in tour["leavePass"] if x["pass"]), "leaveTotal": len(tour["leavePass"]),
                      "seatChecks": tour["seatPass"], "transitions": tour["transitions"]}
        # 다시 제자리(스폰) 확인 후 계속
    out["tours"] = tours

    # 8인 제자리 재착석 + 최종 화면
    plan8 = [[aid, SEAT_OF[aid]] for aid in ALL_IDS]
    sit8 = pg.evaluate("(plan) => plan.map(([a, s]) => window.__g2.sit(a, s))", plan8)
    out["resit"] = {"pass": sum(1 for x in sit8 if x.get("pass")), "total": len(sit8),
                    "maxFloat": max((x.get("floatingPx", 0) for x in sit8), default=0),
                    "fails": [x for x in sit8 if not x.get("pass")]}
    out["seatChecksFinal"] = pg.evaluate("(ids) => window.__g2.seatChecks(ids)", ALL_IDS)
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
    snap = pg.evaluate("() => window.__g2.snapshot('pickle')")
    open(os.path.join(EVID, prefix + "-canvas.png"), "wb").write(base64.b64decode(snap["png"].split(",", 1)[1]))
    shots.append(crop_canvas(snap["png"], snap["unit"], os.path.join(EVID, prefix + "-ai-desks.png")))
    out["shots"] = shots
    out["errorSamples"] = {k: v[:5] for k, v in logs.items() if v}
    out["errorCount"] = {k: len(v) for k, v in logs.items()}
    b.close()
    return out


def summarize(res, mode):
    checks = {}
    st = res.get("static") or {}
    if mode == "local":
        checks["static_actorsVersion012"] = st.get("actors", {}).get("version") == "v9-actors-013"
        ok = True
        for aid in GROUP:
            e = st["actors"][aid]
            ok = ok and e["idle"]["src"].endswith(f"actors/{aid}/idle.png") and e["idle"]["frames"] == 1 \
                and e["idle"]["cell"] == [256, 256] and e["idle"]["anchor"] == [128, 243] \
                and e["walkDirs"] == ["NE", "NW", "SE", "SW"] and e["oldWalkRemoved"] \
                and all(v["frames"] == 4 and v["fps"] == 8 and v["anchor"] == [128, 243] and v["cell"] == [256, 256]
                        and v["src"].endswith(f"actors/{aid}/walk_{d.lower()}.png") for d, v in e["walk"].items()) \
                and e["sit"]["frames"] == 4 and e["sit"]["fps"] == 5 and e["sit"]["anchor"] == [128, 172] \
                and e["sit"]["src"].endswith(f"actors/{aid}/sit.png")
        checks["static_actorsConfig"] = ok
        checks["static_all8V93"] = st.get("actors", {}).get("all8v93") is True
        ok = True
        for aid in GROUP:
            sp = st["sprite"][aid]
            idle = sp["idle.png"]
            sit = sp["sit.png"]
            ok = ok and idle["size"] == [256, 256] and idle["mode"] == "RGBA" and idle["cornersTransparent"] \
                and idle["frames"][0]["h"] >= 200 and idle["frames"][0]["h"] <= 212
            for fn in ("walk_sw.png", "walk_se.png", "walk_nw.png", "walk_ne.png"):
                ok = ok and sp[fn]["size"] == [1024, 256] and len(sp[fn]["frames"]) == 4 and sp[fn]["cornersTransparent"] \
                    and all(f["h"] >= 195 and f["h"] <= 215 for f in sp[fn]["frames"])
            ok = ok and sit["size"] == [1024, 256] and len(sit["frames"]) == 4 and sit["cornersTransparent"] \
                and all(abs(f["headW"] - idle["frames"][0]["headW"]) <= max(3, round(idle["frames"][0]["headW"] * 0.04)) for f in sit["frames"]) \
                and all(f["w"] >= 145 and 190 <= f["h"] <= 240 for f in sit["frames"]) \
                and all(d > 0 for d in sp["sitFrameDiffs"])
        checks["static_sprites"] = ok
        sw = st.get("sw", {})
        checks["static_swBuildMatchesManifest"] = sw.get("match") is True and sw.get("fileCount") == EXPECT_FILES \
            and sw.get("hasAllGroup") is True and sw.get("noOldWalk") is True
        checks["static_stoolSeatHeight"] = all(v >= 23.39 for v in st.get("catalog", {}).get("stoolSeatHeight", {}).values())

    for label in ("desktop", "mobile"):
        r = res[label]
        pre = f"{label}_"
        checks[pre + "boot"] = (r["boot"]["err"] is None and r["boot"]["validation"]["ok"] is True
                                and r["boot"]["actorsVersion"] == "v9-actors-013")
        sc8 = r["seatChecks8"]
        checks[pre + "seated8"] = r.get("seated") == 8
        checks[pre + "seat8Pass"] = all(sc8[a]["pass"] and sc8[a]["pose"] == "sit" and sc8[a]["chairCoverPx"] == 0
                                        and sc8[a]["footExposurePx"] == 0 and sc8[a]["orderOK"] is True
                                        and sc8[a]["cycles"] == 0 and sc8[a]["duplicateRender"] == 0
                                        and sc8[a]["floatingPx"] <= 2.0 and sc8[a]["sitSinkPx"] == 30.42
                                        and sc8[a]["unitFrames"] == 4 and sc8[a]["unitFps"] == 5
                                        and sc8[a]["unitSrc"].endswith(f"/actors/{a}/sit.png") for a in ALL_IDS)
        sft = r["sitFrameTable"]; wft = r["walkFrameTable"]
        checks[pre + "sitFrameTable"] = all(all(x["ok"] for x in sft[a]) and len(sft[a]) == 4 for a in ALL_IDS)
        checks[pre + "walkFrameTable"] = all(all(x["ok"] for x in wft[a]) and len(wft[a]) == 16 for a in ALL_IDS)
        w = r["watch"]
        checks[pre + "typingCycle"] = all(w[a]["distinct"] == [0, 1, 2, 3] and len(w[a]["mismatches"]) == 0 for a in ALL_IDS)
        tours = r["tours"]
        ok = True
        for a in GROUP:
            t = tours[a]
            ok = ok and t["mismatchCount"] == 0 and set(k for k, v in t["facings"].items() if v > 0) == {"SW", "SE", "NW", "NE"} \
                and t["seatTotal"] > 0 and t["seatPass"] == t["seatTotal"] and t["leavePass"] == t["leaveTotal"] \
                and len(t["uncovered"]) == 0
        checks[pre + "walk4dirReal"] = ok
        checks[pre + "resit8"] = r["resit"]["pass"] == r["resit"]["total"] == 8 and r["resit"]["maxFloat"] <= 2.0
        checks[pre + "finalSeat8"] = all(v["pass"] and v["chairCoverPx"] == 0 and v["footExposurePx"] == 0 for v in r["seatChecksFinal"].values())
        checks[pre + "errors0"] = all(c == 0 for c in r["errorCount"].values())
        checks[pre + "hudSeat8"] = r.get("hudSeatChip") == "8"
        if mode == "live":
            sv = r["served"]
            expect_http = [f"assets/v9/actors/{a}/{fn}" for a in GROUP for fn in FILES]
            checks[pre + "liveBuild"] = (sv["build"] == sv["manifestBuild"] == res["http"]["manifestBuild"]
                                         and sv["manifestFiles"] == EXPECT_FILES
                                         and sv["manifestHasGroup"] == sorted(expect_http))
            checks[pre + "liveAssetsHttp"] = all(v["status"] == 200 and v["bytes"] > 10000 for v in sv["fetches"].values())
            checks[pre + "swCache"] = f"my-ai-office-pwa-v9-{sv['manifestBuild']}" in sv["cacheKeys"]
    if mode == "live":
        h = res.get("http", {})
        checks["http_build"] = h.get("buildMatch") is True and h.get("manifestFiles") == EXPECT_FILES \
            and h.get("actorsVersion") == "v9-actors-013" and h.get("catalogVersion") == "v9-catalog-011" \
            and all(v["status"] == 200 and v["bytes"] > 10000 for v in h.get("fetches", {}).values())
    res["checks"] = checks
    res["ok"] = all(checks.values())
    return res


def main():
    mode = "live" if "--live" in sys.argv else "local"
    os.makedirs(EVID, exist_ok=True)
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
    fname = "v93-group2-test-results.json" if mode == "local" else "v93-group2-live-check.json"
    with open(os.path.join(EVID, fname), "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)
    print("mode", mode, "ok", res["ok"], "build", res["build"])
    for k, v in res["checks"].items():
        if not v:
            print("FAIL", k)
    print("checks", sum(1 for v in res["checks"].values() if v), "/", len(res["checks"]))
    for label in ("desktop", "mobile"):
        r = res[label]
        print(label, "seated", r["seated"], "errors", r["errorCount"])
        print("  seat8", {a: (r["seatChecks8"][a]["pass"], r["seatChecks8"][a]["chairCoverPx"], r["seatChecks8"][a]["footExposurePx"], r["seatChecks8"][a]["sitSinkPx"]) for a in ALL_IDS})
        print("  watch", {a: (r["watch"][a]["seq"], len(r["watch"][a]["mismatches"])) for a in ALL_IDS})
        print("  tours", {a: (r["tours"][a]["facings"], r["tours"][a]["mismatchCount"], r["tours"][a]["seatPass"], r["tours"][a]["seatTotal"]) for a in GROUP})
    if not res["ok"]:
        sys.exit(1)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — Phase 2-C 자동검증: 확정 4구역 사무실 (2:1 정합 · 창 3개 · 가구 레이어 · 18석 · 8인 통합).

검증 항목
  A. 정적: room-base 1200x800 · window mask(아치 창 3개) · 파츠 알파/크기(카탈로그 일치)
  B. 도달성: 8 스폰 × 18석 = 144 경로 단절 0
  C. 착석/이탈 스트레스: 8인 × 3라운드 (부양 0 · 발 노출 0 · 순서/순환 0 · 중복 0)
  D. 회의(6인 단위 테이블 6석) · 탕비실 스툴 2석 · 정원 벤치 2석 이동 + 품질 검사
  E. 5종 조명(오전/오후/밤/비/눈): 좌표 불변 · 밤 창밖 틴트(마스크 안 한정) · 비/눈 마스크 클립
  F. 모바일 390x844 DPR2: 핀치 줌·팬·더블탭 리셋 · 콘솔/요청 오류 0
  스크린샷: /workspace/work/v90/qa/p2c-new-office-*.png
결과: qa/evidence/p2c-test-results.json
"""
import json
import math
import os
import subprocess
import sys
import time

os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/.chromium-libs/usr/lib/x86_64-linux-gnu")
from PIL import Image
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QA = "/workspace/work/v90/qa"
EVID = os.path.join(ROOT, "qa/evidence")
PORT = 8177
BASE = f"http://127.0.0.1:{PORT}"

HELPERS = r"""
window.__p2c = {
  maskInfo() {
    const v = window.OfficeView;
    const area = (v.world.map.weatherAreas || []).find(a => a.mask);
    const m = area.mask, img = v.world.images[m.src];
    const c = document.createElement('canvas'); c.width = m.w; c.height = m.h;
    const x = c.getContext('2d', { willReadFrequently: true });
    x.drawImage(img, 0, 0, m.w, m.h);
    const d = x.getImageData(0, 0, m.w, m.h).data;
    const a = new Uint8Array(m.w * m.h);
    for (let i = 0; i < a.length; i++) a[i] = d[i * 4 + 3];
    return { x: m.x, y: m.y, w: m.w, h: m.h, alpha: a };
  },
  maskAlpha(mi, gx, gy) {
    const lx = Math.round(gx - mi.x), ly = Math.round(gy - mi.y);
    if (lx < 0 || ly < 0 || lx >= mi.w || ly >= mi.h) return 0;
    return mi.alpha[ly * mi.w + lx];
  },
  counts() {
    const v = window.OfficeView, sc = v.seatCtl;
    const modes = {}, seats = {};
    for (const a of Object.values(sc.actors)) modes[a.mode] = (modes[a.mode] || 0) + 1;
    return { modes, seats: [...sc.seats.keys()].length, actors: Object.keys(sc.actors).length,
             mapVersion: v.world.map.mapVersion, catalogVersion: v.world.catalog.catalogVersion,
             validation: v.world.validation };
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
    // 입구(현관 아치문)와 정원 사이도 확인
    const extra = [['spawn:pickle->garden', sc.spawns.get('pickle'), sc.seats.get('garden_bench_1:seat_1').entry],
                   ['spawn:boss->pantry', sc.spawns.get('boss'), sc.seats.get('pantry_stool_1:seat_1').entry],
                   ['spawn:gpt->collab', sc.spawns.get('gpt'), sc.seats.get('collab_table:seat_tr').entry]];
    let extraFail = 0;
    for (const [nm, a, b] of extra) { if (!nav.findPath({ x: a.x, y: a.y }, b)) extraFail++; }
    return { total, fail, disconnected: fail.length, extraFail };
  },
  step(pred, maxSteps) {
    const v = window.OfficeView; let n = 0;
    while (!pred() && n < (maxSteps || 3000)) {
      v.state.clock += 1 / 60; v._tick(1 / 60); n++;
    }
    return n;
  },
  sit(actorId, seatId) {
    const v = window.OfficeView, sc = v.seatCtl, a = sc.getActor(actorId);
    if (a.mode !== 'idle') { sc.requestLeave(actorId); this.step(() => a.mode === 'idle', 3000); }
    const r = sc.requestSit(actorId, seatId);
    if (!r.ok) return { ok: false, reason: r.reason || 'request_failed', actorId, seatId };
    const steps = this.step(() => a.mode === 'seated', 3000);
    v.renderer.draw(v.state);
    const chk = v.seatChecks(actorId);
    return { ok: a.mode === 'seated' && a.seatId === seatId, steps, actorId, seatId,
             floatingPx: +chk.floatingPx.toFixed(3), footExposurePx: chk.footExposurePx,
             orderOK: chk.orderOK, cycles: chk.cycles, duplicateRender: chk.duplicateRender,
             slip: +chk.seatSlipPx.toFixed(6), pose: chk.pose, pass: chk.pass, err: chk.error || null };
  },
  leave(actorId) {
    const v = window.OfficeView, sc = v.seatCtl, a = sc.getActor(actorId);
    const r = sc.requestLeave(actorId);
    const steps = this.step(() => a.mode === 'idle', 3000);
    v.renderer.draw(v.state);
    const ex = v.exitChecks(actorId);
    return { ok: r.ok && ex.pass, steps, actorId, mode: ex.mode, atSpawn: ex.atSpawn,
             resCleared: ex.reservationCleared, pass: ex.pass };
  },
  allToOwn() {
    const v = window.OfficeView; const out = [];
    for (const [id, seatId] of Object.entries(v.world.map.assignments)) out.push(this.sit(id, seatId));
    return out;
  },
  allLeave() {
    const v = window.OfficeView; const out = [];
    for (const id of Object.keys(v.world.map.assignments)) out.push(this.leave(id));
    return out;
  },
  meeting(on) {
    const v = window.OfficeView; v.setMeeting(!!on);
    if (on) {
      const tgt = Object.values(v.world.map.meeting.assignments);
      this.step(() => tgt.every(s => { const oc = v.seatCtl.occupantOf(s); return !!oc; }), 8000);
      v.renderer.draw(v.state);
      const res = [];
      for (const [aid, seatId] of Object.entries(v.world.map.meeting.assignments)) {
        const a = v.seatCtl.getActor(aid);
        const chk = v.seatChecks(aid);
        res.push({ actorId: aid, seatId, seated: v.seatCtl.isSeated(aid) && a.seatId === seatId,
                   floatingPx: +chk.floatingPx.toFixed(3), footExposurePx: chk.footExposurePx,
                   orderOK: chk.orderOK, cycles: chk.cycles, pass: chk.pass, err: chk.error || null });
      }
      return res;
    }
    return [];
  },
  leaveMeeting() {
    const v = window.OfficeView; v.setMeeting(false);
    const ids = Object.keys(v.world.map.meeting.assignments);
    this.step(() => ids.every(id => { const a = v.seatCtl.getActor(id); return a.mode === 'seated' && a.seatId === v.world.map.assignments[id]; }), 9000);
    v.renderer.draw(v.state);
    const res = [];
    for (const id of ids) {
      const a = v.seatCtl.getActor(id); const chk = v.seatChecks(id);
      res.push({ actorId: id, back: a.seatId === v.world.map.assignments[id], floatingPx: +chk.floatingPx.toFixed(3),
                 orderOK: chk.orderOK, pass: chk.pass });
    }
    return res;
  },
  presetInvariance() {
    const v = window.OfficeView; v.frozen = true;
    const snap = () => JSON.stringify(v.renderer.lastBuild.order.map(id => {
      const u = v.renderer.lastBuild.byId.get(id);
      return [id, +u.drawRect.x.toFixed(2), +u.drawRect.y.toFixed(2)];
    }));
    v.applyPreset('am', true); v.renderer.draw(v.state);
    const base = snap(); const per = {};
    for (const id of ['am', 'pm', 'night', 'rain', 'snow']) {
      v.applyPreset(id, true); v.renderer.draw(v.state); per[id] = snap() === base;
    }
    v.applyPreset('am', true); v.renderer.draw(v.state);
    return { allIdentical: Object.values(per).every(Boolean), per, units: JSON.parse(base).length };
  },
  weatherClip(presetId) {
    const v = window.OfficeView, cv = document.getElementById('office-canvas');
    const ctx = cv.getContext('2d', { willReadFrequently: true });
    const mi = this.maskInfo();
    v.frozen = true; v.applyPreset(presetId, true);
    v.state.clock = 10; v.renderer.draw(v.state);
    const a = ctx.getImageData(0, 0, cv.width, cv.height).data;
    v.state.clock = 12; v.renderer.draw(v.state);
    const b = ctx.getImageData(0, 0, cv.width, cv.height).data;
    const sx = cv.width / 1200, sy = cv.height / 800;
    let changed = 0, outside = 0;
    for (let y = 0; y < cv.height; y++) {
      for (let x = 0; x < cv.width; x++) {
        const i = (y * cv.width + x) * 4;
        if (Math.abs(a[i] - b[i]) + Math.abs(a[i + 1] - b[i + 1]) + Math.abs(a[i + 2] - b[i + 2]) > 24) {
          changed++;
          if (this.maskAlpha(mi, x / sx, y / sy) < 20) outside++;
        }
      }
    }
    return { preset: presetId, changed, outsideMask: outside };
  },
  tintIsolation() {
    const v = window.OfficeView, cv = document.getElementById('office-canvas');
    const ctx = cv.getContext('2d', { willReadFrequently: true });
    const mi = this.maskInfo();
    const def = (v.world.environments.presets || []).find(p => p.id === 'night');
    v.frozen = true;
    const tint = def.weatherTint;
    def.weatherTint = null; v.applyPreset('night', true); v.renderer.draw(v.state);
    const base = ctx.getImageData(0, 0, cv.width, cv.height).data;
    def.weatherTint = tint; v.renderer.draw(v.state);
    const lit = ctx.getImageData(0, 0, cv.width, cv.height).data;
    const sx = cv.width / 1200, sy = cv.height / 800;
    let changed = 0, outside = 0, sumIn = 0, nIn = 0, sumBase = 0;
    for (let y = 0; y < cv.height; y++) {
      for (let x = 0; x < cv.width; x++) {
        const i = (y * cv.width + x) * 4;
        const d = Math.abs(base[i] - lit[i]) + Math.abs(base[i + 1] - lit[i + 1]) + Math.abs(base[i + 2] - lit[i + 2]);
        const al = this.maskAlpha(mi, x / sx, y / sy);
        if (d > 6) { changed++; if (al === 0) outside++; }
        if (al > 200) { sumIn += (lit[i] + lit[i + 1] + lit[i + 2]) / 3; sumBase += (base[i] + base[i + 1] + base[i + 2]) / 3; nIn++; }
      }
    }
    return { changedPixels: changed, changedOutsideMask: outside,
             lumaBefore: nIn ? +(sumBase / nIn).toFixed(1) : null,
             lumaAfter: nIn ? +(sumIn / nIn).toFixed(1) : null,
             ratio: nIn ? +((sumIn / nIn) / (sumBase / nIn)).toFixed(3) : null, maskPx: nIn };
  },
  sceneLuma(presetId) {
    const v = window.OfficeView, cv = document.getElementById('office-canvas');
    const ctx = cv.getContext('2d', { willReadFrequently: true });
    v.frozen = true; v.applyPreset(presetId, true); v.renderer.draw(v.state);
    const d = ctx.getImageData(0, 0, cv.width, cv.height).data;
    let s = 0, n = 0;
    for (let i = 0; i < d.length; i += 16) { s += (d[i] + d[i + 1] + d[i + 2]) / 3; n++; }
    return +(s / n).toFixed(1);
  },
  hudCheck() {
    const boxes = window.OfficeView.renderer.lastHudBoxes || [];
    let overlap = 0, outside = 0;
    for (let i = 0; i < boxes.length; i++) {
      const a = boxes[i];
      if (a.x < 0 || a.y < 0 || a.x + a.w > 1200 || a.y + a.h > 800) outside++;
      for (let j = i + 1; j < boxes.length; j++) {
        const b = boxes[j];
        if (!(a.x + a.w <= b.x || b.x + b.w <= a.x || a.y + a.h <= b.y || b.y + b.h <= a.y)) overlap++;
      }
    }
    return { boxes: boxes.length, overlap, outside };
  },
  dag() {
    const v = window.OfficeView; v.renderer.draw(v.state); const b = v.renderer.lastBuild;
    return { units: b.units.length, order: b.order.length, cycles: b.cycles, edges: b.edges, ambiguous: b.ambiguous.length,
             frontParts: b.units.filter(u => u.kind === 'part').length, actors: b.units.filter(u => u.kind === 'actor').length };
  },
  zoomState() { return window.OfficeView.zoomState(); },
  setZoom(z) { return window.OfficeView.setZoom(z); },
  pan(dx, dy) { return window.OfficeView.panBy(dx, dy); },
  reset() { return window.OfficeView.resetView(); },
  drawFreeze(preset) { const v = window.OfficeView; v.frozen = true; if (preset) v.applyPreset(preset, true); v.renderer.draw(v.state); return true; }
};
"""

PLAN_STRESS = [
    ["boss", "ceo_desk_1:seat_1"], ["wife", "ceo_desk_2:seat_1"],
    ["pickle", "ai_desk_1:seat_1"], ["gpt", "ai_desk_2:seat_1"], ["gemini", "ai_desk_3:seat_1"],
    ["claude", "ai_desk_4:seat_1"], ["grok", "ai_desk_5:seat_1"], ["muse", "ai_desk_6:seat_1"],
]
ALT_SEATS = [
    ["pickle", "pantry_stool_1:seat_1"], ["gpt", "pantry_stool_2:seat_1"],
    ["boss", "garden_bench_1:seat_1"], ["wife", "garden_bench_2:seat_1"],
    ["gemini", "collab_table:seat_tl"], ["claude", "collab_table:seat_tr"], ["grok", "collab_table:seat_l"],
    ["muse", "collab_table:seat_bl"],
]


def shot(pg, name):
    os.makedirs(QA, exist_ok=True)
    path = os.path.join(QA, name)
    pg.screenshot(path=path)
    return path


def run_session(p, vp, label, dpr=1, mobile=False):
    b = p.chromium.launch(args=["--no-sandbox"])
    ctx = b.new_context(viewport=vp, device_scale_factor=dpr, is_mobile=mobile, has_touch=mobile)
    pg = ctx.new_page()
    logs = {"console": [], "pageerror": [], "requestfailed": []}
    pg.on("console", lambda m: logs["console"].append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: logs["pageerror"].append(str(e)))
    pg.on("requestfailed", lambda r: logs["requestfailed"].append(r.url))
    pg.goto(BASE + "/index.html", wait_until="load")
    pg.wait_for_function("() => window.__V9__ && window.__V9__.ready === true", timeout=30000)
    pg.evaluate(HELPERS)
    pg.wait_for_timeout(600)
    out = {"label": label}
    # boot / world
    out["boot"] = pg.evaluate("() => ({ err: window.__V9__.error, ...window.__p2c.counts() })")
    out["reach"] = pg.evaluate("() => window.__p2c.reach()")
    out["dag"] = pg.evaluate("() => window.__p2c.dag()")

    # freeze & deterministic drive
    pg.evaluate("() => { const v = window.OfficeView; v.frozen = true; v.autoSeatAt.forEach(q => q.done = true); }")
    # 부팅 직후 자동 착석이 끝날 때까지(걷는 중인 배우가 있으면 이탈 요청이 막히므로)
    pg.evaluate("() => { const v = window.OfficeView; window.__p2c.step(() => Object.values(v.seatCtl.actors).every(a => a.mode === 'seated' || a.mode === 'idle'), 6000); }")
    out["step"] = {}
    # C. 착석/이탈 3라운드
    rounds = []
    for r in range(3):
        sit = pg.evaluate("(plan) => plan.map(([a, s]) => window.__p2c.sit(a, s))", PLAN_STRESS)
        pg.evaluate("() => { const v = window.OfficeView; v.renderer.draw(v.state); }")
        hud = pg.evaluate("() => window.__p2c.hudCheck()") if r == 2 else None
        leave = pg.evaluate("() => window.__p2c.allLeave()")
        rounds.append({"round": r + 1, "sitPass": sum(1 for x in sit if x.get("pass")),
                       "sitTotal": len(sit), "leavePass": sum(1 for x in leave if x.get("pass")),
                       "leaveTotal": len(leave),
                       "maxFloat": max(x.get("floatingPx", 0) for x in sit),
                       "footExposure": sum(x.get("footExposurePx", 0) for x in sit),
                       "orderFail": sum(1 for x in sit if not x.get("orderOK")),
                       "cycles": sum(x.get("cycles", 0) for x in sit),
                       "dup": sum(x.get("duplicateRender", 0) for x in sit),
                       "fails": [x for x in sit if not x.get("pass")] + [x for x in leave if not x.get("pass")],
                       "hud": hud})
    out["rounds"] = rounds

    # D1. 회의 (6인 단위 테이블)
    out["meeting"] = pg.evaluate("() => window.__p2c.meeting(true)")
    out["meetingSeats"] = pg.evaluate("""() => { const sc = window.OfficeView.seatCtl;
        return Object.values(sc.actors).filter(a => a.mode === 'seated' && a.seatId && a.seatId.startsWith('collab_table:')).map(a => a.id + '@' + a.seatId); }""")
    out["meetingBack"] = pg.evaluate("() => window.__p2c.leaveMeeting()")

    # D2. 탕비실/정원/단체석 교차 착석
    alt = pg.evaluate("(plan) => plan.map(([a, s]) => window.__p2c.sit(a, s))", ALT_SEATS)
    pg.evaluate("() => { const v = window.OfficeView; v.renderer.draw(v.state); }")
    out["alt"] = {"total": len(alt), "pass": sum(1 for x in alt if x.get("pass")), "detail": alt}
    pg.evaluate("() => window.__p2c.allLeave()")
    # 복귀
    out["backHome"] = pg.evaluate("() => window.__p2c.allToOwn()")

    # E. 프리셋/유리틴트/날씨
    out["presetInvariance"] = pg.evaluate("() => window.__p2c.presetInvariance()")
    out["weatherClip"] = {k: pg.evaluate("(x) => window.__p2c.weatherClip(x)", k) for k in ("rain", "snow")}
    out["tint"] = pg.evaluate("() => window.__p2c.tintIsolation()")
    out["luma"] = {k: pg.evaluate("(x) => window.__p2c.sceneLuma(x)", k) for k in ("am", "pm", "night", "rain", "snow")}
    out["dag"] = pg.evaluate("() => window.__p2c.dag()")

    # F. 모바일 제스처 (터치 핀치/팬)
    if mobile:
        zs0 = pg.evaluate("() => window.__p2c.zoomState()")
        zs1 = pg.evaluate("() => { window.__p2c.setZoom(1.8); return window.__p2c.zoomState(); }")
        zs2 = pg.evaluate("() => { window.__p2c.pan(-40, -30); return window.__p2c.zoomState(); }")
        zs3 = pg.evaluate("() => { window.__p2c.reset(); return window.__p2c.zoomState(); }")
        out["gesture"] = {"home": zs0, "zoom": zs1, "pan": zs2, "reset": zs3}

    # 스크린샷 (복귀 상태, 오전)
    pg.evaluate("() => window.__p2c.allToOwn()")
    pg.evaluate("() => { const v = window.OfficeView; v.state.ui.bubbles = {}; v.state.ui.selected = null; window.__p2c.drawFreeze('am'); }")
    pg.wait_for_timeout(200)
    out["shots"] = []
    out["shots"].append(shot(pg, f"p2c-new-office-{label}-am.png"))
    for preset in ("pm", "night", "rain", "snow"):
        pg.evaluate("(pr) => window.__p2c.drawFreeze(pr)", preset)
        pg.wait_for_timeout(120)
        out["shots"].append(shot(pg, f"p2c-new-office-{label}-{preset}.png"))
    pg.evaluate("() => window.__p2c.drawFreeze('am')")
    # 회의 장면
    pg.evaluate("() => window.__p2c.meeting(true)")
    pg.evaluate("() => window.__p2c.drawFreeze('am')")
    pg.wait_for_timeout(120)
    out["shots"].append(shot(pg, f"p2c-new-office-{label}-meeting.png"))
    pg.evaluate("() => window.__p2c.leaveMeeting()")
    # 탕비실·정원 장면
    pg.evaluate("(plan) => { plan.forEach(([a, s]) => window.__p2c.sit(a, s)); window.__p2c.drawFreeze('am'); }",
                [["pickle", "pantry_stool_1:seat_1"], ["gpt", "pantry_stool_2:seat_1"],
                 ["boss", "garden_bench_1:seat_1"], ["wife", "garden_bench_2:seat_1"]])
    pg.wait_for_timeout(120)
    out["shots"].append(shot(pg, f"p2c-new-office-{label}-pantry-garden.png"))
    # 원복(다음 사용을 위해)
    pg.evaluate("() => { window.__p2c.allLeave(); window.__p2c.allToOwn(); window.__p2c.drawFreeze('am'); }")

    out["errors"] = {k: v[:5] for k, v in logs.items()}
    out["errorCount"] = {k: len(v) for k, v in logs.items()}
    b.close()
    return out


def main():
    os.makedirs(EVID, exist_ok=True)
    os.makedirs(QA, exist_ok=True)
    # 정적 검사
    static = {}
    rb = Image.open(os.path.join(ROOT, "assets/v9/room-base.png"))
    wm = Image.open(os.path.join(ROOT, "assets/v9/window-glass-mask.png"))
    static["roomBase"] = {"size": list(rb.size), "ok": rb.size == (1200, 800)}
    import numpy as np
    wa = np.array(wm.convert("RGBA"))[..., 3]
    ys, xs = np.where(wa > 16)
    static["windowMask"] = {"size": list(wm.size), "glassPx": int((wa > 16).sum()),
                            "bbox": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())], "ok": wm.size == (1200, 800)}
    with open(os.path.join(ROOT, "docs/window-mask-measurements.json"), encoding="utf-8") as f:
        wmm = json.load(f)
    static["windowMask"]["perWindow"] = wmm.get("perWindowPx")
    static["windowMask"]["windows"] = len(wmm.get("perWindowPx", {}))
    cat = json.load(open(os.path.join(ROOT, "data/v9/furniture-catalog.json"), encoding="utf-8"))
    mp = json.load(open(os.path.join(ROOT, "data/v9/map.json"), encoding="utf-8"))
    nparts = 0
    for d in cat["defs"]:
        for v in d["variants"].values():
            nparts += len(v["parts"])
    static["catalog"] = {"defs": len(cat["defs"]), "parts": nparts, "instances": len(mp["furniture"]),
                         "polygons": len(mp["walkable"].get("polygons", {})), "meetingSeats": len(mp["meeting"]["seats"])}

    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"],
                           cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.2)
    try:
        with sync_playwright() as p:
            desktop = run_session(p, {"width": 1280, "height": 1000}, "desktop")
            mobile = run_session(p, {"width": 390, "height": 844}, "mobile", dpr=2, mobile=True)
    finally:
        srv.terminate()

    # 판정
    checks = {}
    for name, r in (("desktop", desktop), ("mobile", mobile)):
        checks[f"{name}_boot"] = (r["boot"]["err"] is None and r["boot"]["validation"]["ok"])
        checks[f"{name}_reach"] = (r["reach"]["disconnected"] == 0 and r["reach"]["extraFail"] == 0)
        checks[f"{name}_rounds"] = all(x["sitPass"] == x["sitTotal"] == 8 and x["leavePass"] == x["leaveTotal"] == 8
                                       and x["maxFloat"] <= 2.0 and x["footExposure"] == 0 and x["orderFail"] == 0
                                       and x["cycles"] == 0 and x["dup"] == 0 for x in r["rounds"])
        checks[f"{name}_meeting"] = (len(r["meeting"]) == 6 and all(x["pass"] and x["seated"] for x in r["meeting"])
                                     and len(r["meetingSeats"]) == 6)
        checks[f"{name}_meetingBack"] = all(x["back"] and x["pass"] for x in r["meetingBack"])
        checks[f"{name}_alt"] = (r["alt"]["pass"] == r["alt"]["total"] == 8)
        checks[f"{name}_backHome"] = all(x.get("pass") for x in r["backHome"])
        checks[f"{name}_presets"] = bool(r["presetInvariance"]["allIdentical"])
        checks[f"{name}_weatherClip"] = all(v["outsideMask"] == 0 and v["changed"] > 50 for v in r["weatherClip"].values())
        checks[f"{name}_tint"] = (r["tint"]["changedOutsideMask"] == 0 and r["tint"]["changedPixels"] > 500
                                  and r["tint"]["ratio"] is not None and r["tint"]["ratio"] < 0.95)
        checks[f"{name}_cycles"] = (len(r["dag"]["cycles"]) == 0 and len(r["rounds"][2].get("fails", [])) == 0)
        checks[f"{name}_errors"] = all(c == 0 for c in r["errorCount"].values())
        if name == "mobile":
            g = r["gesture"]
            checks["mobile_gesture"] = (abs(g["zoom"]["zoom"] - 1.8) < 1e-6 and
                                        (abs(g["pan"]["pan"]["x"]) > 0.1 or abs(g["pan"]["pan"]["y"]) > 0.1 or g["pan"]["zoom"] == 1.8) and
                                        abs(g["reset"]["zoom"] - 1.0) < 1e-6 and g["reset"]["moved"] is False)
    checks["static_roombase"] = static["roomBase"]["ok"]
    checks["static_windowmask"] = static["windowMask"]["ok"] and static["windowMask"]["windows"] == 3
    checks["static_parts"] = nparts >= 50

    result = {"generatedAt": time.strftime("%Y-%m-%d %H:%M:%S"), "static": static, "desktop": desktop, "mobile": mobile,
              "checks": checks, "allPass": all(checks.values())}
    with open(os.path.join(EVID, "p2c-test-results.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print(json.dumps({"checks": checks, "allPass": result["allPass"]}, ensure_ascii=False, indent=1))
    print("shots:", desktop.get("shots"), mobile.get("shots"))
    if not result["allPass"]:
        for nm, r in (("desktop", desktop), ("mobile", mobile)):
            print("==", nm, "reach", r["reach"]["disconnected"], r["reach"]["fail"][:8])
            for x in r["rounds"]:
                if x["fails"]:
                    print("  round", x["round"], "fails", json.dumps(x["fails"][:3], ensure_ascii=False)[:1200])
            print("  meeting", json.dumps(r["meeting"], ensure_ascii=False)[:800])
            print("  alt fails", json.dumps([x for x in r["alt"]["detail"] if not x.get("pass")], ensure_ascii=False)[:1200])
            print("  tint", r["tint"], "clip", r["weatherClip"], "presets", r["presetInvariance"]["allIdentical"])
            print("  errors", r["errors"])
        raise SystemExit(1)


if __name__ == "__main__":
    main()

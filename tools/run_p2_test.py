#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — Phase 2-B P2 시각 다듬기 자동검증 (4건).

Covers the four P2 items of the D7 Phase-2 brief:
  P2-2 책상 상판 X자   : assets/v9/furniture/desk-{a,b}/desk-top.png — 얼굴 불투명,
                        스크래치(고주파 엣지) 0, 실루엣·코너(투영 락) 불변
  P2-3 창살 깊이        : 비/눈 파티클 변화 픽셀이 전부 창유리 마스크 안 (창살 0px)
  P2-4 밤 창밖 틴트     : night에서 마스크 안만 어두워지고 마스크 밖 변화 0px
  P2-7 접지 그림자(AO)  : AO on/off 차이가 바닥에만 생기고 가구 불투명 픽셀 변화 0px
회귀: 5종 조명 좌표 불변 · 8인 착석/이탈 3라운드 · HUD 겹침 0 · 콘솔/요청 오류 0/0/0
      데스크톱 1280x1000 + 모바일 390x844 DPR2

Output: qa/evidence/p2-test-results.json, qa/evidence/p2-*.png
"""
import base64
import json
import math
import os
import subprocess
import sys
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/.chromium-libs/usr/lib/x86_64-linux-gnu")
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVID = os.path.join(ROOT, "qa/evidence")
PORT = 8166
BASE = f"http://127.0.0.1:{PORT}"

TOP_FACE = [(144.0, 142.0), (208.0, 174.0), (176.0, 190.0), (112.0, 158.0)]  # T, R, B, L
TOP_CORNERS = {"T": TOP_FACE[0], "R": TOP_FACE[1], "B": TOP_FACE[2], "L": TOP_FACE[3]}


# ---------------------------------------------------------------- static checks
def alpha_bbox(arr):
    ys, xs = np.where(arr[..., 3] > 16)
    return [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]


def face_mask(erode=3):
    m = Image.new("L", (320, 256), 0)
    ImageDraw.Draw(m).polygon([(int(x), int(y)) for x, y in TOP_FACE], fill=255)
    k = 2 * erode + 1
    return np.array(m.filter(ImageFilter.MinFilter(k))).astype(float) / 255


# top-face colour family per palette (same idea as tools/verify_geometry.py §3)
FACE_BAND = {
    "a": lambda r, g, b: (r > 228) & (g > 185) & (g < 235) & (b > 125) & (b < 190),
    "b": lambda r, g, b: (r > 190) & (r < 228) & (g > 138) & (g < 182) & (b > 82) & (b < 128),
}


def desk_top_check(key):
    path = os.path.join(ROOT, f"assets/v9/furniture/desk-{key}/desk-top.png")
    im = Image.open(path).convert("RGBA")
    a = np.array(im).astype(float)
    sel = face_mask() > 0.5
    rgb = a[..., :3]
    # high-frequency energy inside the face (the old scratch strokes)
    g = np.zeros(rgb.shape[:2], np.float32)
    g[1:-1, 1:-1] = np.abs(4 * a[1:-1, 1:-1, 1] - a[:-2, 1:-1, 1] - a[2:, 1:-1, 1]
                           - a[1:-1, :-2, 1] - a[1:-1, 2:, 1])
    strong = int(((g > 26) & sel).sum())
    holes = int((a[sel][:, 3] < 250).sum())
    # corner measurement (same idea as tools/verify_geometry.py §3)
    alpha_ok = a[..., 3] > 128
    topband = FACE_BAND[key](rgb[..., 0], rgb[..., 1], rgb[..., 2]) & alpha_ok
    Hh, Ww = alpha_ok.shape

    def sample(x, y, colour=False):
        xi, yi = int(round(x)), int(round(y))
        if not (0 <= xi < Ww and 0 <= yi < Hh):
            return False
        return bool(topband[yi, xi]) if colour else bool(alpha_ok[yi, xi])

    def fitline(pts):
        x = pts[:, 0]
        y = pts[:, 1]
        A = np.vstack([x, np.ones_like(x)]).T
        return np.linalg.lstsq(A, y, rcond=None)[0]

    def inter(l1, l2):
        m1, b1 = l1
        m2, b2 = l2
        x = (b2 - b1) / (m1 - m2) if m1 != m2 else float("nan")
        return (x, m1 * x + b1)

    centroid = (176.0, 166.0)
    lines = {}
    slopes = {}
    for name, (ka, kb) in {"TR": ("T", "R"), "BR": ("R", "B"), "BL": ("B", "L"), "TL": ("L", "T")}.items():
        p0, p1 = np.array(TOP_CORNERS[ka]), np.array(TOP_CORNERS[kb])
        d = p1 - p0
        L = np.linalg.norm(d)
        n = np.array([d[1], -d[0]]) / L
        if np.dot(n, (p0 + p1) / 2 - np.array(centroid)) < 0:
            n = -n
        pts = []
        colour_edge = name in ("BR", "BL")   # 위쪽 두 변은 실루엣, 아래 두 변은 상판 색 경계
        for t in np.linspace(0.16, 0.84, 33):
            base = p0 + t * d
            prev = None
            bnd = None
            for s in np.arange(-4.0, 4.001, 0.25):
                q = base + n * s
                inside = sample(q[0], q[1], colour_edge)
                if prev is True and not inside:
                    bnd = s - 0.125
                    break
                prev = inside
            if bnd is not None and -3.8 < bnd < 3.8:
                pts.append(base + n * bnd)
        if len(pts) >= 8:
            pts = np.array(pts)
            m_, b_ = fitline(pts)
            res = np.abs(pts[:, 1] - (m_ * pts[:, 0] + b_)) / math.sqrt(1 + m_ * m_)
            keep = pts[res <= 1.2]
            if len(keep) >= 8:
                pts = keep
                m_, b_ = fitline(pts)
            lines[name] = (m_, b_)
            slopes[name] = round(float(m_), 4)
    corners = {}
    if len(lines) == 4:
        corners = {"L": inter(lines["BL"], lines["TL"]), "T": inter(lines["TL"], lines["TR"]),
                   "R": inter(lines["TR"], lines["BR"]), "B": inter(lines["BR"], lines["BL"])}
    err = {k: round(float(math.hypot(corners[k][0] - TOP_CORNERS[k][0], corners[k][1] - TOP_CORNERS[k][1])), 2)
           for k in corners}
    return {
        "path": f"assets/v9/furniture/desk-{key}/desk-top.png",
        "size": list(im.size),
        "alphaBbox": alpha_bbox(a),
        "faceOpaqueHoles": holes,
        "strongEdgePxInFace": strong,
        "faceMeanRgb": [round(float(v), 1) for v in rgb[sel].mean(axis=0)],
        "cornersMeasured": {k: [round(v[0], 2), round(v[1], 2)] for k, v in corners.items()},
        "cornerErrorPx": err,
        "maxCornerErrorPx": max(err.values()) if err else None,
        "slopes": slopes,
        "slopePass": all(abs(abs(v) - 0.5) <= 0.03 for v in slopes.values()) if slopes else False,
        "pass": bool(holes == 0 and strong == 0 and err and max(err.values()) <= 1.5
                     and all(abs(abs(v) - 0.5) <= 0.03 for v in slopes.values())),
    }


def window_mask_check():
    mask_path = os.path.join(ROOT, "assets/v9/window-glass-mask.png")
    mp = json.load(open(os.path.join(ROOT, "data/v9/map.json"), encoding="utf-8"))
    area = [a for a in mp.get("weatherAreas", []) if a.get("mask")][0]
    m = area["mask"]
    im = Image.open(mask_path).convert("RGBA")
    a = np.array(im)
    alpha = a[..., 3]
    inside = alpha > 128
    # mullion pixels: cream plate pixels inside the pane bbox that the mask keeps clear
    room = np.array(Image.open(os.path.join(ROOT, "assets/v9/room-base.png")).convert("RGB")).astype(int)
    crop = room[m["y"]:m["y"] + m["h"], m["x"]:m["x"] + m["w"]]
    cream = (crop[..., 0] > 235) & (crop[..., 2] < crop[..., 0] - 12)
    ys, xs = np.where(inside)
    bbox = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
    bboxm = np.zeros(inside.shape, bool)
    bboxm[bbox[1]:bbox[3] + 1, bbox[0]:bbox[2] + 1] = True
    mullion_in_bbox = int((bboxm & ~inside & cream).sum())
    return {
        "mask": m, "size": list(im.size),
        "sizeMatchesMap": list(im.size) == [m["w"], m["h"]],
        "glassPixels": int(inside.sum()),
        "mullionPixelsKeptClear": mullion_in_bbox,
        "polygonCoversMask": _poly_cover(area.get("polygon", []), m, inside),
        "pass": bool(list(im.size) == [m["w"], m["h"]] and inside.sum() > 9000 and mullion_in_bbox > 2000),
    }


def _poly_cover(poly, m, inside):
    if not poly:
        return None
    pm = Image.new("L", (m["w"], m["h"]), 0)
    ImageDraw.Draw(pm).polygon([(x - m["x"], y - m["y"]) for x, y in poly], fill=255)
    p = np.array(pm) > 128
    return {"glassInsidePolygonRatio": round(float((p & inside).sum()) / float(inside.sum()), 3),
            "nonGlassInsidePolygonPx": int((p & ~inside).sum())}


# ---------------------------------------------------------------- page helpers
PAGE_HELPERS = r"""
window.__p2 = {
  /* mask alpha sampler over the window mask image */
  maskInfo() {
    const v = window.OfficeView;
    const area = (v.world.map.weatherAreas || []).find(a => a.mask)[0] || (v.world.map.weatherAreas || [])[0];
    const m = area.mask;
    if (!this._m || this._m !== m) {
      const c = document.createElement('canvas');
      c.width = m.w; c.height = m.h;
      const x = c.getContext('2d', { willReadFrequently: true });
      x.drawImage(v.world.images[m.src], 0, 0);
      this._m = m; this._mc = c; this._mx = x;
      this._md = x.getImageData(0, 0, m.w, m.h).data;
    }
    return { m, data: this._md };
  },
  maskAlpha(mi, px, py) {
    const x = Math.round(px - mi.m.x), y = Math.round(py - mi.m.y);
    if (x < 0 || y < 0 || x >= mi.m.w || y >= mi.m.h) return 0;
    return mi.data[(y * mi.m.w + x) * 4 + 3];
  },

  /* particles: pixels that change between two clock values must sit on glass */
  weatherClip(presetId) {
    const v = window.OfficeView, cv = document.getElementById('office-canvas');
    const ctx = cv.getContext('2d', { willReadFrequently: true });
    const sx = cv.width / 1200, sy = cv.height / 800;
    const mi = this.maskInfo();
    v.frozen = true; v.applyPreset(presetId, true);
    v.state.clock = 10; v.renderer.draw(v.state);
    const a = ctx.getImageData(0, 0, cv.width, cv.height).data;
    v.state.clock = 12; v.renderer.draw(v.state);
    const b = ctx.getImageData(0, 0, cv.width, cv.height).data;
    let changed = 0, onMullion = 0, outsideMask = 0, box = [1e9, 1e9, -1e9, -1e9];
    let minA = 255, sumAlpha = 0;
    for (let y = 0; y < cv.height; y += 1) {
      for (let x = 0; x < cv.width; x += 1) {
        const i = (y * cv.width + x) * 4;
        if (Math.abs(a[i] - b[i]) + Math.abs(a[i + 1] - b[i + 1]) + Math.abs(a[i + 2] - b[i + 2]) > 24) {
          changed++;
          const alpha = this.maskAlpha(mi, x / sx, y / sy);
          sumAlpha += alpha; if (alpha < minA) minA = alpha;
          if (alpha < 20) { outsideMask++; if (alpha === 0) onMullion++; }
          const gx = x / sx, gy = y / sy;
          box[0] = Math.min(box[0], gx); box[1] = Math.min(box[1], gy);
          box[2] = Math.max(box[2], gx); box[3] = Math.max(box[3], gy);
        }
      }
    }
    return { preset: presetId, changed, outsideMask, onClearGlassEdgeOnly: onMullion,
             minMaskAlphaAtChange: minA, meanMaskAlphaAtChange: changed ? +(sumAlpha / changed).toFixed(1) : null,
             bboxLogical: changed ? box.map(v2 => Math.round(v2)) : null };
  },

  /* night: the difference the glass tint makes must stay inside the mask */
  tintIsolation() {
    const v = window.OfficeView, cv = document.getElementById('office-canvas');
    const ctx = cv.getContext('2d', { willReadFrequently: true });
    const sx = cv.width / 1200, sy = cv.height / 800;
    const mi = this.maskInfo();
    const def = (v.world.environments.presets || []).find(p => p.id === 'night');
    v.frozen = true;
    const tint = def.weatherTint;
    def.weatherTint = null; v.applyPreset('night', true); v.renderer.draw(v.state);
    const base = ctx.getImageData(0, 0, cv.width, cv.height).data;
    def.weatherTint = tint; v.renderer.draw(v.state);
    const lit = ctx.getImageData(0, 0, cv.width, cv.height).data;
    let changed = 0, outside = 0, softEdge = 0, softMax = 0, sumIn = 0, nIn = 0, sumBaseIn = 0;
    for (let y = 0; y < cv.height; y += 1) {
      for (let x = 0; x < cv.width; x += 1) {
        const i = (y * cv.width + x) * 4;
        const d = Math.abs(base[i] - lit[i]) + Math.abs(base[i + 1] - lit[i + 1]) + Math.abs(base[i + 2] - lit[i + 2]);
        const alpha = this.maskAlpha(mi, x / sx, y / sy);
        if (d > 6) {
          changed++;
          if (alpha === 0) outside++;          // 완전히 마스크 밖: 절대 변하면 안 됨
          else if (alpha < 20) { softEdge++; if (d > softMax) softMax = d; }  // 마스크 소프트 경계
        }
        if (alpha > 200) {
          sumIn += (lit[i] + lit[i + 1] + lit[i + 2]) / 3;
          sumBaseIn += (base[i] + base[i + 1] + base[i + 2]) / 3;
          nIn++;
        }
      }
    }
    const inside = nIn ? +(sumIn / nIn).toFixed(1) : null;
    const before = nIn ? +(sumBaseIn / nIn).toFixed(1) : null;
    return { changedPixels: changed, changedOutsideMask: outside, changedOnSoftMaskEdge: softEdge,
             maxDeltaOnSoftEdge: softMax,
             glassLumaBeforeTint: before, glassLumaAfterTint: inside,
             glassLumaRatio: (before && inside) ? +(inside / before).toFixed(3) : null, pixels: nIn };
  },

  /* window luma of the whole scene for the report */
  sceneLuma(presetId) {
    const v = window.OfficeView, cv = document.getElementById('office-canvas');
    const ctx = cv.getContext('2d', { willReadFrequently: true });
    v.frozen = true; v.applyPreset(presetId, true); v.renderer.draw(v.state);
    const d = ctx.getImageData(0, 0, cv.width, cv.height).data;
    let s = 0, n = 0;
    for (let i = 0; i < d.length; i += 16) { s += (d[i] + d[i + 1] + d[i + 2]) / 3; n++; }
    return +(s / n).toFixed(1);
  },

  /* AO: difference between aoEnabled on/off, and whether it touches furniture pixels */
  aoCheck() {
    const v = window.OfficeView, cv = document.getElementById('office-canvas');
    const ctx = cv.getContext('2d', { willReadFrequently: true });
    const r = v.renderer;
    v.frozen = true; v.applyPreset('am', true);
    r.aoEnabled = false; r.draw(v.state);
    const built = r.lastBuild;
    const furn = r.renderLayerCanvas(v.state, u => u.kind === 'part');
    const fx = furn.getContext('2d', { willReadFrequently: true });
    const fd = fx.getImageData(0, 0, cv.width, cv.height).data;
    const a = ctx.getImageData(0, 0, cv.width, cv.height).data;
    const info = r.lastShadowInfo;
    r.aoEnabled = true; r.draw(v.state);
    const b = ctx.getImageData(0, 0, cv.width, cv.height).data;
    let darker = 0, onFurniture = 0, sumDelta = 0, maxDelta = 0, furnitureAlpha255 = 0;
    for (let i = 0; i < a.length; i += 4) {
      if (fd[i + 3] === 255) furnitureAlpha255++;
      const d = (a[i] + a[i + 1] + a[i + 2]) - (b[i] + b[i + 1] + b[i + 2]);
      if (d > 8) {
        darker++; sumDelta += d / 3; if (d / 3 > maxDelta) maxDelta = d / 3;
        if (fd[i + 3] >= 255) onFurniture++;
      }
    }
    return { aoEllipses: { legs: (r.lastShadowInfo || {}).legs, seats: (r.lastShadowInfo || {}).seats, actors: (r.lastShadowInfo || {}).actors },
             furnitureParts: built.units.filter(u => u.kind === 'part').length,
             furnitureOpaquePixels: furnitureAlpha255,
             darkerPixels: darker, darkerOnOpaqueFurniture: onFurniture,
             meanDarkening: darker ? +(sumDelta / darker).toFixed(2) : 0, maxDarkening: +maxDelta.toFixed(1) };
  },

  /* 5 presets -> identical unit rectangles */
  presetInvariance() {
    const v = window.OfficeView;
    const snap = () => JSON.stringify(v.renderer.lastBuild.order.map(id => {
      const u = v.renderer.lastBuild.byId.get(id);
      return [id, +u.drawRect.x.toFixed(2), +u.drawRect.y.toFixed(2), +u.drawRect.w.toFixed(2), +u.drawRect.h.toFixed(2)];
    }));
    v.frozen = true; v.renderer.draw(v.state);
    const base = snap();
    const per = {};
    for (const id of ['am', 'pm', 'night', 'rain', 'snow']) { v.applyPreset(id, true); v.renderer.draw(v.state); per[id] = snap() === base; }
    v.applyPreset('am', true); v.renderer.draw(v.state);
    return { allIdentical: Object.values(per).every(Boolean), per, units: JSON.parse(base).length };
  },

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

  async seatRound() {
    const v = window.OfficeView, sc = v.seatCtl;
    const ids = v.world.actors.actors.map(a => a.id);
    v.frozen = false;
    // 부팅 직후 settling 중인 배우가 있으면 leaveSeat가 먹지 않는다 → 먼저 전원 착석을 기다린다
    await this.waitUntil(() => ids.every(id => sc.getActor(id).mode === 'seated'), 20000);
    for (const id of ids) if (sc.getActor(id).mode !== 'idle') v.leaveSeat(id);
    const left = await this.waitUntil(() => ids.every(id => sc.getActor(id).mode === 'idle'), 24000);
    for (const id of ids) v.goSeat(id);
    const sat = await this.waitUntil(() => ids.every(id => sc.getActor(id).mode === 'seated'), 20000);
    v.renderer.draw(v.state);
    const built = v.renderer.lastBuild;
    const out = { left: left.ok, sat: sat.ok, ms: left.ms + sat.ms, floatingMax: 0, slipMax: 0,
                  duplicate: 0, orderFail: 0, cycles: built.cycles.length, seated: 0, poseFail: [] };
    for (const [id, seatId] of Object.entries(v.world.map.assignments)) {
      const a = sc.getActor(id), seat = sc.getSeat(seatId);
      const u = built.byId.get('actor:' + id);
      const def = v.world.actors.actors.find(x => x.id === id);
      if (a.mode === 'seated' && a.seatId === seatId) out.seated++;
      if (!u || !seat) { out.poseFail.push(id + ':missing'); continue; }
      const ax = u.drawRect.x + u.pose.anchor[0] * def.scale;
      const ay = u.drawRect.y + u.pose.anchor[1] * def.scale;
      out.floatingMax = Math.max(out.floatingMax, +Math.hypot(ax - seat.contact.x, ay - seat.contact.y).toFixed(3));
      out.slipMax = Math.max(out.slipMax, +Math.hypot(a.x - seat.ground.x, a.y - seat.ground.y).toFixed(6));
      out.duplicate += built.units.filter(x => x.kind === 'actor' && x.actorId === id).length - 1;
      const inst = seat.furnitureId;
      const idx = (k) => built.orderIndex.get(k);
      const ok = idx(inst + ':chair-back') < idx('actor:' + id) && idx('actor:' + id) < idx(inst + ':desk-top')
        && idx(inst + ':desk-top') < idx(inst + ':monitor');
      if (!ok) out.orderFail++;
      if (u.poseId !== 'sit') out.poseFail.push(id + ':' + u.poseId);
    }
    return out;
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
  }
};
"""


def run_session(p, args, label, shot_prefix):
    out = {}
    b = p.chromium.launch(args=["--no-sandbox"])
    ctx = b.new_context(viewport=args["viewport"], device_scale_factor=args.get("dpr", 1),
                        is_mobile=args.get("mobile", False), has_touch=args.get("mobile", False))
    page = ctx.new_page()
    errs = {"console": [], "page": [], "request": []}
    page.on("console", lambda m: errs["console"].append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errs["page"].append(str(e)))
    page.on("requestfailed", lambda r: errs["request"].append(r.url + " :: " + (r.failure or "")))
    page.on("response", lambda r: errs["request"].append(f"{r.url} :: HTTP {r.status}") if r.status >= 400 else None)
    page.add_init_script(f"window.__P2INFO__ = {json.dumps(label)};")
    page.goto(f"{BASE}/index.html", wait_until="load")
    page.wait_for_function("window.__V9__ && window.__V9__.ready===true", timeout=45000)
    page.evaluate(PAGE_HELPERS)
    page.wait_for_timeout(2600)

    out["boot"] = page.evaluate("""() => {
      const v = window.OfficeView;
      return { ready: !!v.ready, mapVersion: v.world.map.mapVersion,
               catalogVersion: v.world.catalog.catalogVersion,
               presets: v.world.environments.presets.map(p => p.id),
               validation: v.world.validation && v.world.validation.ok,
               mask: (v.world.map.weatherAreas[0] || {}).mask || null };
    }""")
    out["presets"] = page.evaluate("() => window.__p2.presetInvariance()")
    out["weatherClip"] = {p_: page.evaluate("(x) => window.__p2.weatherClip(x)", p_) for p_ in ("rain", "snow")}
    out["tint"] = page.evaluate("() => window.__p2.tintIsolation()")
    out["ao"] = page.evaluate("() => window.__p2.aoCheck()")
    out["luma"] = {p_: page.evaluate("(x) => window.__p2.sceneLuma(x)", p_) for p_ in ("am", "pm", "night", "rain", "snow")}
    out["rounds"] = []
    for i in range(3):
        r = page.evaluate("() => window.__p2.seatRound()")
        r["hud"] = page.evaluate("() => window.__p2.hudCheck()")
        out["rounds"].append(r)
    for preset in ("am", "night", "rain", "snow"):
        page.evaluate("""(p)=>{const v=window.OfficeView; v.frozen=true; v.applyPreset(p,true);
            v.state.clock=3; v.renderer.draw(v.state);}""", preset)
        page.locator("#office-canvas").screenshot(path=os.path.join(EVID, f"{shot_prefix}-{preset}.png"))
    out["errors"] = {k: v for k, v in errs.items()}
    b.close()
    return out


def judge(res_desktop, res_mobile):
    d = res_desktop
    checks = {}
    checks["boot_validation"] = bool(d["boot"].get("validation"))
    checks["mask_loaded"] = bool(d["boot"].get("mask"))
    checks["preset_coords_invariant"] = bool(d["presets"]["allIdentical"])
    checks["rain_glass_only"] = d["weatherClip"]["rain"]["changed"] > 0 and d["weatherClip"]["rain"]["outsideMask"] == 0
    checks["snow_glass_only"] = d["weatherClip"]["snow"]["changed"] > 0 and d["weatherClip"]["snow"]["outsideMask"] == 0
    checks["night_tint_inside_only"] = d["tint"]["changedOutsideMask"] == 0 and d["tint"]["changedPixels"] > 2000
    checks["night_tint_no_soft_edge_bleed"] = d["tint"]["maxDeltaOnSoftEdge"] <= 60
    checks["night_glass_darkened"] = (d["tint"]["glassLumaRatio"] or 1) <= 0.62
    checks["ao_on_floor_only"] = d["ao"]["darkerPixels"] > 500 and d["ao"]["darkerOnOpaqueFurniture"] == 0
    checks["seat_rounds"] = all(r["seated"] == 8 and r["floatingMax"] <= 0.01 and r["duplicate"] == 0
                                and r["orderFail"] == 0 and r["slipMax"] <= 1e-4 and not r["poseFail"] for r in d["rounds"])
    checks["hud"] = all(r["hud"]["overlap"] == 0 and r["hud"]["outside"] == 0 for r in d["rounds"])
    checks["errors_zero_desktop"] = all(len(v) == 0 for v in d["errors"].values())
    checks["mobile_boot"] = bool(res_mobile["boot"].get("validation"))
    checks["errors_zero_mobile"] = all(len(v) == 0 for v in res_mobile["errors"].values())
    checks["mobile_presets"] = bool(res_mobile["presets"]["allIdentical"])
    return checks


def main():
    os.makedirs(EVID, exist_ok=True)
    static = {"deskTop": {k: desk_top_check(k) for k in ("a", "b")}, "windowMask": window_mask_check()}
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"],
                           cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.2)
    try:
        with sync_playwright() as p:
            desktop = run_session(p, {"viewport": {"width": 1280, "height": 1000}}, "desktop", "p2-desktop")
            mobile = run_session(p, {"viewport": {"width": 390, "height": 844}, "dpr": 2, "mobile": True},
                                 "mobile", "p2-mobile")
    finally:
        srv.terminate()
    checks = judge(desktop, mobile)
    checks["desk_top_a"] = static["deskTop"]["a"]["pass"]
    checks["desk_top_b"] = static["deskTop"]["b"]["pass"]
    checks["window_mask"] = static["windowMask"]["pass"]
    result = {"generatedAt": time.strftime("%Y-%m-%d %H:%M:%S"), "static": static,
              "desktop": desktop, "mobile": mobile, "checks": checks,
              "allPass": all(checks.values())}
    with open(os.path.join(EVID, "p2-test-results.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps({"checks": checks, "allPass": result["allPass"]}, ensure_ascii=False, indent=1))
    if not result["allPass"]:
        print(json.dumps({"static": static, "clip": desktop["weatherClip"], "tint": desktop["tint"],
                          "ao": desktop["ao"], "rounds": desktop["rounds"],
                          "errors": desktop["errors"]}, ensure_ascii=False, indent=1)[:6000])
        raise SystemExit(1)


if __name__ == "__main__":
    main()

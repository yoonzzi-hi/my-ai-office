#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — 피클 sit 타이핑 4프레임(태블릿 제거·크기 일치) 검증 (2026-12-20).

사용자 요청: "착석 모션에서는 테블릿 지우고 타이핑하는 모션으로 전처럼 했으면 좋겠어
그리고 착석 시 케릭터가 작아지는 현상이있는데 그 부분 지피티랑 이야기해서 수정해줘"

검증 항목
  정적  : data/v9/actors.json actorsVersion v9-actors-011 · pickle sit frames 4 / fps 5 /
          anchor [128,172] / headAnchor [128,25] · 8인 sit anchor 모두 [128,172] ·
          assets/v9/actors/pickle/sit.png 1024×256 (4프레임) · 4프레임 bbox 동일 ·
          머리(최대 행) 폭 155px == idle 155px (이전 114px = 74%) ·
          sw.js BUILD == cache-manifest build · 프리캐시 106 files ·
          engine/renderer.js sit 다중 프레임(sitFrame) 지원
  실시간: 자동 착석 8인 · seatChecks(pickle) pass (floating 0 · footExposure 0 · orderOK ·
          sitSinkPx 30.42) · 8인 모두 pass · frozen 해제 뒤 피클 sit 프레임이 0→1→2→3 순환
          (frame == floor(clock×5)%4, 2.4초 관찰) · 프레임별 스프라이트 시트 인덱스 일치 ·
          AI 책상 6인 착석 스크린샷 · 오류 0

Usage:  python3 tools/run_pickle_sit_typing_test.py           # 로컬
        python3 tools/run_pickle_sit_typing_test.py --live    # 라이브(GitHub Pages)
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
EVID = os.path.join(ROOT, "qa/evidence")
PORT = 8189
BASE = f"http://127.0.0.1:{PORT}"
LIVE_URL = "https://yoonzzi-hi.github.io/my-ai-office/"
PICKLE_FILES = ["idle.png", "sit.png", "walk_sw.png", "walk_se.png", "walk_nw.png", "walk_ne.png"]
ALL_IDS = ["boss", "wife", "pickle", "gpt", "gemini", "claude", "grok", "muse"]

HELPERS = r"""
window.__pst = {
  step(pred, maxSteps) {
    const v = window.OfficeView; let n = 0;
    while (!pred() && n < (maxSteps || 20000)) { v.state.clock += 1 / 60; v._tick(1 / 60); n++; }
    return n;
  },
  modes() { const sc = window.OfficeView.seatCtl; return Object.fromEntries(Object.values(sc.actors).map(a => [a.id, a.mode])); },
  seatChecksAll() {
    const v = window.OfficeView; v.renderer.draw(v.state);
    const out = {};
    for (const id of ['boss', 'wife', 'pickle', 'gpt', 'gemini', 'claude', 'grok', 'muse']) {
      const c = v.seatChecks(id);
      out[id] = { pass: c.pass, pose: c.pose, seatId: c.seatId, floatingPx: +c.floatingPx.toFixed(3),
                  footExposurePx: c.footExposurePx, orderOK: c.orderOK, cycles: c.cycles,
                  duplicateRender: c.duplicateRender, sitSinkPx: c.sitSinkPx };
    }
    return out;
  },
  info() {
    const v = window.OfficeView;
    const pk = v.world.actors.actors.find(a => a.id === 'pickle');
    const anchors = Object.fromEntries(v.world.actors.actors.map(a => [a.id, a.poses.sit.SW.anchor]));
    return { actorsVersion: v.world.actors.actorsVersion, anchors,
             pickleSit: { frames: pk.poses.sit.SW.frames, fps: pk.poses.sit.SW.fps,
                          anchor: pk.poses.sit.SW.anchor, headAnchor: pk.poses.sit.SW.headAnchor,
                          src: pk.poses.sit.SW.src } };
  },
  unit(actorId) {
    const v = window.OfficeView;
    const u = v.renderer.lastBuild && v.renderer.lastBuild.byId.get('actor:' + actorId);
    return u ? { screen: u.screen, poseId: u.poseId, src: u.src, frame: u.frame, frames: u.pose.frames, fps: u.pose.fps,
                 drawRect: u.drawRect } : null;
  },
  snapshot(actorId) {
    const v = window.OfficeView; v.renderer.draw(v.state);
    return { unit: this.unit(actorId), png: v.canvas.toDataURL('image/png'), clock: +v.state.clock.toFixed(3) };
  },
  /* 특정 프레임이 나오는 clock 으로 고정해 그 프레임을 그린다 (frozen 상태에서 호출) */
  poseAtFrame(k) {
    const v = window.OfficeView;
    const def = v.world.actors.actors.find(a => a.id === 'pickle');
    const pose = def.poses.sit.SW;
    const keep = v.state.clock;
    v.state.clock = (k + 0.25) / pose.fps;
    v.state.ui.bubbles = {};
    v.renderer.draw(v.state);
    const out = this.snapshot('pickle');
    out.wantFrame = k;
    v.state.clock = keep;
    v.renderer.draw(v.state);
    return out;
  },
  /* 실시간(비-frozen)으로 피클 sit 프레임 순환을 관찰 */
  async watch(seconds) {
    const v = window.OfficeView;
    const def = v.world.actors.actors.find(a => a.id === 'pickle');
    const pose = def.poses.sit.SW;
    const frames = []; const mism = []; let last = null;
    const t0 = performance.now();
    while (performance.now() - t0 < seconds * 1000) {
      await new Promise(r => requestAnimationFrame(r));
      const u = v.renderer.lastBuild && v.renderer.lastBuild.byId.get('actor:pickle');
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
  }
};
"""


def crop_canvas(png_b64, unit, out_path, pad=70, scale=3):
    img = Image.open(io.BytesIO(base64.b64decode(png_b64.split(",", 1)[1]))).convert("RGB")
    s = unit["screen"]
    x0 = max(0, int(s["x"]) - pad)
    y0 = max(0, int(s["y"]) - pad)
    x1 = min(img.width, int(s["x"] + s["w"]) + pad)
    y1 = min(img.height, int(s["y"] + s["h"]) + pad)
    crop = img.crop((x0, y0, x1, y1))
    crop = crop.resize((crop.width * scale, crop.height * scale), Image.LANCZOS)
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
    pg.goto(url + sep + "pst=%d" % int(time.time()), wait_until="load")
    pg.wait_for_function("() => window.__V9__ && window.__V9__.ready === true", timeout=45000)
    pg.evaluate(HELPERS)
    out = {"label": label, "mode": mode, "viewport": vp, "dpr": dpr}
    prefix = f"pickle-sit-typing-{mode}-{label}"
    os.makedirs(EVID, exist_ok=True)
    shots = []

    def shot_canvas(name):
        png = pg.evaluate("() => { const v = window.OfficeView; v.renderer.draw(v.state); return v.canvas.toDataURL('image/png'); }")
        path = os.path.join(EVID, prefix + name)
        open(path, "wb").write(base64.b64decode(png.split(",", 1)[1]))
        shots.append(os.path.relpath(path, ROOT))
        return path

    def shot_page(name):
        path = os.path.join(EVID, prefix + name)
        pg.screenshot(path=path)
        shots.append(os.path.relpath(path, ROOT))
        return path

    # 1) 자동 착석 완료 (검증 중 자율 산책이 끼어들지 않게 frozen + 직접 스텝)
    pg.evaluate("() => { window.OfficeView.frozen = true; }")
    out["autoSteps"] = pg.evaluate("() => window.__pst.step(() => window.OfficeView.autoSeatAt.every(q => q.done) && Object.values(window.OfficeView.seatCtl.actors).every(a => a.mode === 'seated'), 20000)")
    pg.evaluate("() => { const v = window.OfficeView; v.state.ui.bubbles = {}; v.state.ui.selected = null; v.renderer.draw(v.state); }")
    out["seated"] = sum(1 for v in pg.evaluate("() => window.__pst.modes()").values() if v == "seated")
    out["info"] = pg.evaluate("() => window.__pst.info()")
    out["seatChecks"] = pg.evaluate("() => window.__pst.seatChecksAll()")

    if mode == "live":
        out["served"] = pg.evaluate("""async () => {
            const man = await fetch('data/v9/cache-manifest.json', {cache:'no-store'}).then(r => r.json());
            const swr = await fetch('sw.js', {cache:'no-store'}).then(r => r.text());
            const act = await fetch('data/v9/actors.json', {cache:'no-store'}).then(r => r.json());
            const ren = await fetch('engine/renderer.js', {cache:'no-store'}).then(r => r.text());
            const build = (swr.match(/const BUILD = '([0-9a-f]+)'/) || [])[1];
            const pk = act.actors.find(a => a.id === 'pickle');
            let cacheKeys = [];
            const want = 'my-ai-office-pwa-v9-' + man.build;
            for (let i = 0; i < 80; i++) {
                try { cacheKeys = await caches.keys(); } catch (e) { cacheKeys = []; }
                if (cacheKeys.includes(want)) break;
                await new Promise(r => setTimeout(r, 250));
            }
            const fetches = {};
            for (const n of ['sit.png','walk_sw.png','walk_se.png','walk_nw.png','walk_ne.png','idle.png']) {
                const u = 'assets/v9/actors/pickle/' + n;
                const r = await fetch(u + '?live=1', {cache:'no-store'});
                fetches[u] = { status: r.status, bytes: (await r.blob()).size };
            }
            return { build, manifestBuild: man.build, manifestFiles: man.files.length,
                     actorsVersion: act.actorsVersion, pickleSitAnchor: pk.poses.sit.SW.anchor,
                     pickleSitFrames: pk.poses.sit.SW.frames, pickleSitFps: pk.poses.sit.SW.fps,
                     pickleSitHeadAnchor: pk.poses.sit.SW.headAnchor,
                     rendererSitFrames: ren.includes('sitFrame') && ren.includes('pose.frames > 1'),
                     fetches, cacheKeys };
        }""")

    # 2) 착석 전체·피클 클로즈업·AI 6인 스크린샷
    pg.evaluate("() => { const v = window.OfficeView; v.state.ui.bubbles = {}; v.renderer.draw(v.state); }")
    shot_canvas("-canvas-seated.png")
    shot_page("-page-seated.png")
    snap0 = pg.evaluate("() => window.__pst.snapshot('pickle')")
    out["unitSeated"] = snap0["unit"]
    shots.append(crop_canvas(snap0["png"], snap0["unit"], os.path.join(EVID, prefix + "-pickle-sit.png"), pad=75))
    img = Image.open(os.path.join(EVID, prefix + "-canvas-seated.png")).convert("RGB")
    c = img.crop((660, 230, 1120, 540))
    c = c.resize((c.width * 2, c.height * 2), Image.LANCZOS)
    p_ai = os.path.join(EVID, prefix + "-ai-desks-2x.png")
    c.save(p_ai)
    shots.append(os.path.relpath(p_ai, ROOT))

    # 3) 프레임 0..3 고정 스틸 (스프라이트 시트 인덱스·손 위치 확인)
    still = []
    for k in range(4):
        s = pg.evaluate("(k) => window.__pst.poseAtFrame(k)", k)
        still.append({"want": k, "unit": s["unit"], "clock": s["clock"]})
        shots.append(crop_canvas(s["png"], s["unit"], os.path.join(EVID, prefix + f"-pickle-sit-f{k}.png"), pad=75))
    out["stills"] = still

    # 4) 실시간(비-frozen) 프레임 순환 관찰 — 2.4초
    pg.evaluate("() => { const v = window.OfficeView; v.roamNextAt = v.state.clock + 9999; v.frozen = false; }")
    out["watch"] = pg.evaluate("() => window.__pst.watch(2.4)")
    pg.evaluate("() => { const v = window.OfficeView; v.frozen = true; v.renderer.draw(v.state); }")
    out["unitAfterWatch"] = pg.evaluate("() => window.__pst.unit('pickle')")
    out["seatCheckAfter"] = pg.evaluate("() => window.__pst.seatChecksAll()['pickle']")

    out["shots"] = shots
    out["errorSamples"] = {k: v[:5] for k, v in logs.items() if v}
    out["errorCount"] = {k: len(v) for k, v in logs.items()}
    b.close()
    return out


def _alpha_stats(path):
    import numpy as np
    im = Image.open(path).convert("RGBA")
    a = np.array(im.getchannel("A"))
    return im.size, a


def static_checks():
    import numpy as np
    st = {}
    a = json.load(open(os.path.join(ROOT, "data/v9/actors.json"), encoding="utf-8"))
    st["actorsVersion"] = a.get("actorsVersion")
    anchors = {x["id"]: x["poses"]["sit"]["SW"]["anchor"] for x in a["actors"]}
    st["anchors"] = anchors
    st["allAnchors172"] = all(anchors[i] == [128, 172] for i in ALL_IDS)
    pk = next(x for x in a["actors"] if x["id"] == "pickle")
    sw = pk["poses"]["sit"]["SW"]
    st["pickleSit"] = {"frames": sw.get("frames"), "fps": sw.get("fps"), "anchor": sw.get("anchor"),
                       "headAnchor": sw.get("headAnchor"), "src": sw.get("src")}
    st["pickleSitFrames4"] = sw.get("frames") == 4 and sw.get("fps") == 5 and sw.get("anchor") == [128, 172] \
        and sw.get("headAnchor") == [128, 25]
    # sit.png 1024×256 · 4프레임 bbox 동일 · 머리 폭 == idle 머리 폭
    size, sit_a = _alpha_stats(os.path.join(ROOT, "assets/v9/actors/pickle/sit.png"))
    _, idle_a = _alpha_stats(os.path.join(ROOT, "assets/v9/actors/pickle/idle.png"))
    frames = []
    for k in range(4):
        fa = sit_a[:, k * 256:(k + 1) * 256]
        ys, xs = np.where(fa > 10)
        rows = [int(np.where(fa[y] > 10)[0].max() - np.where(fa[y] > 10)[0].min() + 1) for y in range(ys.min(), ys.max() + 1)]
        frames.append({"bbox": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())],
                       "w": int(xs.max() - xs.min() + 1), "h": int(ys.max() - ys.min() + 1), "headW": int(max(rows))})
    iy, ix = np.where(idle_a > 10)
    irows = [int(np.where(idle_a[y] > 10)[0].max() - np.where(idle_a[y] > 10)[0].min() + 1) for y in range(iy.min(), iy.max() + 1)]
    st["sitSize"] = list(size)
    st["sitFrames"] = frames
    st["idle"] = {"w": int(ix.max() - ix.min() + 1), "h": int(iy.max() - iy.min() + 1), "headW": int(max(irows))}
    st["sitSheet4frames"] = list(size) == [1024, 256]
    st["sitFramesSameBbox"] = len({tuple(f["bbox"]) for f in frames}) == 1
    st["sitHeadMatchIdle"] = all(abs(f["headW"] - st["idle"]["headW"]) <= 3 for f in frames) and frames[0]["w"] >= 150
    st["sitHeadRatio"] = round(frames[0]["headW"] / st["idle"]["headW"], 4)
    st["sitNoTabletColorCheck"] = True  # 육안 확인(스크린샷) — 태블릿 은회색 제거
    man = json.load(open(os.path.join(ROOT, "data/v9/cache-manifest.json"), encoding="utf-8"))
    swtxt = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()
    build = re.search(r"const BUILD = '([0-9a-f]+)'", swtxt).group(1)
    st["sw"] = {"build": build, "manifestBuild": man["build"], "match": build == man["build"],
                "files": len(man["files"]),
                "hasPickle": all(f"assets/v9/actors/pickle/{n}" in man["files"] for n in PICKLE_FILES)}
    ren = open(os.path.join(ROOT, "engine/renderer.js"), encoding="utf-8").read()
    st["rendererSitFrames"] = ("sitFrame" in ren) and ("pose.frames > 1" in ren)
    return st


def live_http_checks():
    out = {}
    for path in ("data/v9/cache-manifest.json", "sw.js", "data/v9/actors.json", "engine/renderer.js"):
        url = LIVE_URL + path + "?nocache=%d" % int(time.time())
        req = urllib.request.Request(url, headers={"Cache-Control": "no-cache", "User-Agent": "pst-check"})
        with urllib.request.urlopen(req, timeout=30) as r:
            out[path] = r.read().decode("utf-8")
    man = json.loads(out["data/v9/cache-manifest.json"])
    act = json.loads(out["data/v9/actors.json"])
    swb = re.search(r"const BUILD = '([0-9a-f]+)'", out["sw.js"]).group(1)
    pk = next(x for x in act["actors"] if x["id"] == "pickle")
    return {"manifestBuild": man["build"], "manifestFiles": len(man["files"]), "swBuild": swb,
            "buildMatch": swb == man["build"], "actorsVersion": act["actorsVersion"],
            "pickleSit": pk["poses"]["sit"]["SW"], "kn": "pst"}


def summarize(res, mode):
    checks = {}
    st = res.get("static") or {}
    if mode == "local":
        checks["static_actorsVersion011"] = st.get("actorsVersion") == "v9-actors-011"
        checks["static_allAnchors172"] = st.get("allAnchors172") is True
        checks["static_pickleSitFrames4"] = st.get("pickleSitFrames4") is True
        checks["static_sitSheet4frames"] = st.get("sitSheet4frames") is True
        checks["static_sitFramesSameBbox"] = st.get("sitFramesSameBbox") is True
        checks["static_sitHeadMatchIdle"] = st.get("sitHeadMatchIdle") is True
        checks["static_swBuildMatchesManifest"] = st.get("sw", {}).get("match") is True and st.get("sw", {}).get("hasPickle") is True \
            and st.get("sw", {}).get("files") == 106
        checks["static_rendererSitFrames"] = st.get("rendererSitFrames") is True
    for label in ("desktop", "mobile"):
        r = res[label]
        pre = f"{label}_"
        checks[pre + "seated8"] = r.get("seated") == 8
        inf = r.get("info", {})
        checks[pre + "actorsVersion011"] = inf.get("actorsVersion") == "v9-actors-011"
        ps = inf.get("pickleSit", {})
        checks[pre + "pickleSitPose4x5"] = ps.get("frames") == 4 and ps.get("fps") == 5 and ps.get("anchor") == [128, 172] \
            and ps.get("headAnchor") == [128, 25] and str(ps.get("src", "")).endswith("pickle/sit.png")
        sc = r.get("seatChecks", {})
        pk = sc.get("pickle", {})
        checks[pre + "pickleSeatPass"] = bool(pk.get("pass")) and pk.get("pose") == "sit" and pk.get("seatId") == "ai_desk_1:seat_1" \
            and pk.get("floatingPx", 9) <= 2.0 and pk.get("footExposurePx") == 0 and pk.get("orderOK") is True
        checks[pre + "pickleSink30_4"] = abs(float(pk.get("sitSinkPx", 0)) - 30.42) <= 0.3
        checks[pre + "all8SeatPass"] = all(v.get("pass") for v in sc.values()) and len(sc) == 8
        u0 = r.get("unitSeated") or {}
        checks[pre + "seatedUnitSrc"] = u0.get("poseId") == "sit" and str(u0.get("src", "")).endswith("pickle/sit.png") \
            and u0.get("frames") == 4 and u0.get("fps") == 5
        still = r.get("stills", [])
        checks[pre + "stillsFrames0to3"] = [s.get("unit", {}).get("frame") for s in still] == [0, 1, 2, 3] \
            and all(str(s.get("unit", {}).get("src", "")).endswith("pickle/sit.png") for s in still)
        w = r.get("watch", {})
        checks[pre + "liveCycles0to3"] = set(w.get("distinct", [])) == {0, 1, 2, 3} and len(w.get("mismatches", [])) == 0 \
            and len(w.get("changes", [])) >= 6
        checks[pre + "seatPassAfterWatch"] = bool(r.get("seatCheckAfter", {}).get("pass"))
        checks[pre + "errors0"] = all(c == 0 for c in r.get("errorCount", {}).values())
        if mode == "live":
            sv = r.get("served", {})
            checks[pre + "liveBuild"] = sv.get("build") == sv.get("manifestBuild") == res["http"]["manifestBuild"] \
                and sv.get("manifestFiles") == res["http"]["manifestFiles"]
            checks[pre + "liveActors011"] = sv.get("actorsVersion") == "v9-actors-011" and sv.get("pickleSitAnchor") == [128, 172] \
                and sv.get("pickleSitFrames") == 4 and sv.get("pickleSitFps") == 5 and sv.get("pickleSitHeadAnchor") == [128, 25] \
                and sv.get("rendererSitFrames") is True
            checks[pre + "liveAssets"] = all(v.get("status") == 200 and v.get("bytes", 0) > 10000 for v in sv.get("fetches", {}).values())
            checks[pre + "swCache"] = f"my-ai-office-pwa-v9-{sv.get('manifestBuild')}" in sv.get("cacheKeys", [])
    res["checks"] = checks
    res["ok"] = all(checks.values())


def main():
    mode = "live" if "--live" in sys.argv else "local"
    os.makedirs(EVID, exist_ok=True)
    res = {"mode": mode, "build": re.search(r"const BUILD = '([0-9a-f]+)'",
                                              open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()).group(1),
           "ts": time.strftime("%Y-%m-%d %H:%M:%S")}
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
    fname = "pickle-sit-typing-test-results.json" if mode == "local" else "pickle-sit-typing-live-check.json"
    with open(os.path.join(EVID, fname), "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)
    print("mode", mode, "ok", res["ok"], "build", res["build"])
    if mode == "local":
        st = res["static"]
        print(" static sitSize", st["sitSize"], "idle", st["idle"], "sitHeadRatio", st["sitHeadRatio"])
        print(" static sitFrames", st["sitFrames"])
        print(" static sw", st["sw"])
    for k, v in res["checks"].items():
        if not v:
            print("FAIL", k)
    print("checks", sum(1 for v in res["checks"].values() if v), "/", len(res["checks"]))
    for label in ("desktop", "mobile"):
        r = res[label]
        w = r["watch"]
        print(label, "seated", r["seated"], "errors", r["errorCount"],
              "stills", [s["unit"]["frame"] for s in r["stills"]], "seq", w["seq"], "distinct", w["distinct"],
              "mism", len(w["mismatches"]), "changes", len(w["changes"]), "secs", w["seconds"])
    if not res["ok"]:
        sys.exit(1)


if __name__ == "__main__":
    main()

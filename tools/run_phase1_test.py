#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — D3 Phase 1 lab automated run (headless Chromium).

Runs lab/phase1.html over a local HTTP server and checks:
  - console errors 0 / page errors 0 / failed requests 0
  - no legacy or external request (GAS, chars/, bg-*.jpg, v4/ ...)
  - 20x sit/leave auto test: all PASS (floating 0, foot exposure 0, duplicate render 0,
    DAG cycle 0, order chair->actor->desk-top->monitor, occupancy conflict blocked)
  - desktop (1280x900) and mobile (390x844) viewports
Captures evidence screenshots into qa/evidence/.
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
PORT = 8137
BASE = f"http://127.0.0.1:{PORT}"
URL = f"{BASE}/lab/phase1.html"
CHROMIUM_LIBS = "/workspace/.chromium-libs/usr/lib/x86_64-linux-gnu"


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
    head, b64 = data_url.split(",", 1)
    with open(path, "wb") as f:
        f.write(base64.b64decode(b64))
    return os.path.getsize(path)


def main():
    env = dict(os.environ)
    prev = env.get("LD_LIBRARY_PATH", "")
    env["LD_LIBRARY_PATH"] = CHROMIUM_LIBS + (":" + prev if prev else "")
    os.environ["LD_LIBRARY_PATH"] = env["LD_LIBRARY_PATH"]

    server = subprocess.Popen(
        [sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"],
        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    result = {"url": URL, "screenshots": {}, "desktop": {}, "mobile": {}}
    try:
        if not wait_port(PORT):
            raise RuntimeError("local http server did not start")

        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox"])

            # ============ DESKTOP ============
            ctx = browser.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=1)
            page = ctx.new_page()
            console = []
            page_errors = []
            requests = []
            failed = []
            page.on("console", lambda m: console.append({"type": m.type, "text": m.text}))
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            page.on("request", lambda r: requests.append(r.url))
            page.on("requestfailed", lambda r: failed.append({"url": r.url, "err": r.failure}))

            page.goto(URL, wait_until="load")
            page.wait_for_function("window.__PHASE1__ && window.__PHASE1__.ready === true", timeout=20000)

            state_summary = page.evaluate("() => window.__PHASE1__.getStateSummary()")

            # --- 20x sit/leave automated test ---
            desktop_test = page.evaluate("async () => await window.__PHASE1__.runSitLeaveTest(20, {verbose: true})")

            # --- screenshots (deterministic poses) ---
            def shot(name, opts, crop=None):
                page.evaluate("(o) => window.__PHASE1__.poseForShot(o)", opts)
                if crop:
                    url = page.evaluate("(c) => window.__PHASE1__.snapshotCrop(c[0],c[1],c[2],c[3],c[4])", crop)
                else:
                    url = page.evaluate("() => window.__PHASE1__.snapshotCanvas()")
                path = os.path.join(EVID, name)
                size = save_data_url(url, path)
                result["screenshots"][name] = {"path": os.path.relpath(path, ROOT), "bytes": size}
                return path

            base_dbg = {"grid": False, "anchors": False, "bounds": False, "seat": False, "probe": None}
            shot("01-idle.png", {"pose": "idle", "preset": "am", "clock": 0.0, "debug": base_dbg})
            shot("02-walk.png", {"pose": "walk", "preset": "am", "clock": 0.0, "x": 7.8, "y": 6.15, "walkTime": 0.26, "debug": base_dbg})
            shot("03-sit.png", {"pose": "sit", "preset": "am", "clock": 0.0, "debug": base_dbg})
            shot("04-night.png", {"pose": "sit", "preset": "night", "clock": 0.0, "debug": base_dbg})
            shot("05-rain.png", {"pose": "sit", "preset": "rain", "clock": 1.3, "debug": base_dbg})
            shot("05b-snow.png", {"pose": "sit", "preset": "snow", "clock": 1.7, "debug": base_dbg})
            shot("05c-pm.png", {"pose": "sit", "preset": "pm", "clock": 0.0, "debug": base_dbg})
            shot("06-sit-zoom.png", {"pose": "sit", "preset": "am", "clock": 0.0, "debug": base_dbg}, crop=[480, 250, 290, 230, 3])
            shot("07-debug-overlay.png", {"pose": "sit", "preset": "am", "clock": 0.0,
                                          "debug": {"grid": True, "anchors": True, "bounds": True, "seat": True, "probe": {"x": 600, "y": 400}}})

            # page-level UI screenshot (desktop)
            page.evaluate("(o) => window.__PHASE1__.poseForShot(o)", {"pose": "sit", "preset": "am", "clock": 0.0,
                         "debug": {"grid": False, "anchors": False, "bounds": False, "seat": False, "probe": None}})
            page.screenshot(path=os.path.join(EVID, "09-desktop-page.png"), full_page=False)

            # --- preset coordinate invariance: identical unit drawRects across 5 presets ---
            coord_check = page.evaluate("""() => {
                const P = window.__PHASE1__;
                P.poseForShot({pose:'sit', preset:'am', clock:0, debug:{grid:false,anchors:false,bounds:false,seat:false,probe:null}});
                const snap = () => {
                    const b = P.renderer.lastBuild;
                    return JSON.stringify(b.order.map(id => { const u = b.byId.get(id); return [id, u.drawRect.x, u.drawRect.y, u.drawRect.w, u.drawRect.h]; }));
                };
                const base = snap();
                const out = {};
                for (const id of ['am','pm','night','rain','snow']) {
                    P.setPreset(id);
                    const cur = snap();
                    out[id] = (cur === base);
                }
                P.setPreset('am');
                return { allIdentical: Object.values(out).every(Boolean), perPreset: out, base };
            }""")

            # --- request audit ---
            uniq = sorted(set(requests))
            external = [u for u in uniq if not u.startswith(BASE + "/")]
            legacy = [u for u in uniq if any(k in u for k in ["/chars/", "bg-am", "bg-pm", "bg-night", "bg-rain", "bg-snow",
                                                              "/v4/", "gas-adapter", "googleapis", "script.google", "m.a.i.l"])]
            missing = [u for u in uniq if u.endswith("favicon.ico")]
            result["desktop"] = {
                "test": desktop_test,
                "presetCoordInvariance": coord_check,
                "stateSummary": state_summary,
                "console": console,
                "consoleErrors": [c for c in console if c["type"] == "error"],
                "pageErrors": page_errors,
                "failedRequests": failed,
                "requestCount": len(requests),
                "uniqueRequests": uniq,
                "externalRequests": external,
                "legacyRequests": legacy,
                "faviconOnly": missing,
            }
            ctx.close()

            # ============ MOBILE 390x844 ============
            mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                       is_mobile=True, has_touch=True)
            mpage = mctx.new_page()
            mconsole, merr, mreq, mfail = [], [], [], []
            mpage.on("console", lambda m: mconsole.append({"type": m.type, "text": m.text}))
            mpage.on("pageerror", lambda e: merr.append(str(e)))
            mpage.on("request", lambda r: mreq.append(r.url))
            mpage.on("requestfailed", lambda r: mfail.append({"url": r.url, "err": r.failure}))
            mpage.goto(URL, wait_until="load")
            mpage.wait_for_function("window.__PHASE1__ && window.__PHASE1__.ready === true", timeout=20000)
            mtest = mpage.evaluate("async () => await window.__PHASE1__.runSitLeaveTest(20, {verbose: true})")
            layout = mpage.evaluate("""() => {
                const c = document.getElementById('stage').getBoundingClientRect();
                const p = document.getElementById('panel').getBoundingClientRect();
                return { vw: window.innerWidth, vh: window.innerHeight,
                         canvas: {x: c.x, y: c.y, w: c.width, h: c.height},
                         panel: {x: p.x, y: p.y, w: p.width, h: p.height},
                         scrollW: document.documentElement.scrollWidth,
                         panelBelowCanvas: p.top >= c.bottom - 1,
                         canvasFits: c.right <= window.innerWidth + 0.5 && c.left >= -0.5 };
            }""")
            mpage.evaluate("(o) => window.__PHASE1__.poseForShot(o)", {"pose": "sit", "preset": "am", "clock": 0.0,
                           "debug": {"grid": False, "anchors": False, "bounds": False, "seat": False, "probe": None}})
            mpage.screenshot(path=os.path.join(EVID, "08-mobile-390x844.png"), full_page=False)
            msnap = mpage.evaluate("() => { window.__PHASE1__.poseForShot({pose:'sit', preset:'am', clock:0}); return window.__PHASE1__.snapshotCanvas(); }")
            save_data_url(msnap, os.path.join(EVID, "08b-mobile-canvas-1200x800.png"))
            result["mobile"] = {
                "test": mtest, "layout": layout, "console": mconsole,
                "consoleErrors": [c for c in mconsole if c["type"] == "error"],
                "pageErrors": merr, "failedRequests": mfail,
                "uniqueRequests": sorted(set(mreq)),
            }
            mctx.close()
            browser.close()

        result["summary"] = {
            "desktopPass": bool(result["desktop"]["test"]["allPass"]),
            "mobilePass": bool(result["mobile"]["test"]["allPass"]),
            "desktopConsoleErrors": len(result["desktop"]["consoleErrors"]),
            "mobileConsoleErrors": len(result["mobile"]["consoleErrors"]),
            "desktopPageErrors": len(result["desktop"]["pageErrors"]),
            "mobilePageErrors": len(result["mobile"]["pageErrors"]),
            "externalRequests": result["desktop"]["externalRequests"],
            "legacyRequests": result["desktop"]["legacyRequests"],
            "failedRequests": len(result["desktop"]["failedRequests"]) + len(result["mobile"]["failedRequests"]),
        }
        result["summary"]["allOk"] = (
            result["summary"]["desktopPass"] and result["summary"]["mobilePass"]
            and result["summary"]["desktopConsoleErrors"] == 0 and result["summary"]["mobileConsoleErrors"] == 0
            and result["summary"]["desktopPageErrors"] == 0 and result["summary"]["mobilePageErrors"] == 0
            and not result["summary"]["externalRequests"] and not result["summary"]["legacyRequests"]
            and result["summary"]["failedRequests"] == 0
        )
        out = os.path.join(EVID, "phase1-test-results.json")
        with open(out, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)

        print("=== SUMMARY ===")
        print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
        print("desktop test:", {k: desktop_test[k] for k in ("cycles", "passCount", "failCount", "allPass", "aggregate", "durationMs")})
        print("mobile test :", {k: mtest[k] for k in ("cycles", "passCount", "failCount", "allPass", "aggregate", "durationMs")})
        print("occupancy   :", json.dumps(desktop_test["occupancy"], ensure_ascii=False))
        print("order       :", desktop_test["order"])
        print("requests    :", len(uniq), "unique;", "external", len(external), "legacy", len(legacy))
        print("screenshots :", {k: v["path"] for k, v in result["screenshots"].items()})
        print("wrote", out)
    finally:
        server.terminate()
        try:
            server.wait(timeout=3)
        except Exception:
            server.kill()

    if not result["summary"]["allOk"]:
        sys.exit(1)


if __name__ == "__main__":
    main()

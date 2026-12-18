#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — draw-time probe.

Measures the real cost of Renderer.draw (not the rAF interval) on a page that
already runs the normal animation loop, plus how much of it is the static part
(shadows) and the per-frame garbage. Used to judge the optimisation items
before/after a change.

Output: qa/evidence/draw-probe.json (and a short table on stdout)
"""
import json
import os
import socket
import subprocess
import sys
import time

os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/.chromium-libs/usr/lib/x86_64-linux-gnu")
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVID = os.path.join(ROOT, "qa/evidence")
PORT = 8171
URL = f"http://127.0.0.1:{PORT}/index.html"

HOOK = """
window.__probe = { draw: [], frames: [] };
(() => {
  const wrap = () => {
    const r = window.__V9__.view && window.__V9__.view.renderer;
    if (!r || r.__probed) return false;
    const d = r.draw.bind(r);
    r.draw = (state) => { const t0 = performance.now(); const out = d(state); window.__probe.draw.push(performance.now() - t0); return out; };
    let last = performance.now();
    const tick = () => { const now = performance.now(); window.__probe.frames.push(now - last); last = now; requestAnimationFrame(tick); };
    requestAnimationFrame(tick);
    r.__probed = true;
    return true;
  };
  const iv = setInterval(() => { if (wrap()) clearInterval(iv); }, 50);
})();
"""


def free_port(port):
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def stats(v):
    if not v:
        return {}
    v = sorted(v)
    n = len(v)
    pick = lambda p: round(v[min(n - 1, int(p * n))], 2)
    return {"n": n, "p50": pick(0.5), "p95": pick(0.95), "max": round(v[-1], 2),
            "mean": round(sum(v) / n, 2)}


def run(browser, label, viewport, dsf, mobile):
    ctx = browser.new_context(viewport=viewport, device_scale_factor=dsf,
                              is_mobile=mobile, has_touch=mobile)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)[:200]))
    page.add_init_script(HOOK)
    page.goto(URL, wait_until="load")
    page.wait_for_function("window.__V9__ && window.__V9__.ready === true", timeout=30000)
    page.wait_for_timeout(4500)
    page.evaluate("() => { window.__probe.draw.length = 0; window.__probe.frames.length = 0; }")
    page.wait_for_timeout(5000)
    data = page.evaluate("""() => {
      const p = window.__probe;
      const v = window.__V9__.view;
      const b = v.renderer.lastBuild;
      return {
        draw: p.draw.slice(), frames: p.frames.slice(),
        fps: +v.fps.toFixed(1),
        units: b ? b.units.length : 0,
        shadows: v.renderer.lastShadowInfo,
        heap: (performance.memory ? performance.memory.usedJSHeapSize : 0),
        dom: document.querySelectorAll('*').length,
        canvases: document.querySelectorAll('canvas').length
      };
    }""")
    out = {
        "label": label,
        "drawMs": stats(data["draw"]),
        "frameGapMs": stats(data["frames"]),
        "fps": data["fps"],
        "units": data["units"],
        "shadows": data["shadows"],
        "heapMB": round(data["heap"] / 1048576, 2) if data["heap"] else None,
        "dom": data["dom"],
        "canvases": data["canvases"],
        "errors": errors,
    }
    ctx.close()
    return out


def main():
    if not free_port(PORT):
        print(f"port {PORT} busy")
        return 1
    server = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT)], cwd=ROOT,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.2)
    result = {}
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox"])
            result["desktop"] = run(browser, "desktop", {"width": 1280, "height": 1000}, 1, False)
            result["mobile"] = run(browser, "mobile", {"width": 390, "height": 844}, 2, True)
            browser.close()
    finally:
        server.terminate()
    os.makedirs(EVID, exist_ok=True)
    with open(os.path.join(EVID, "draw-probe.json"), "w") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

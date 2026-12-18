#!/usr/bin/env python3
"""probe: frame gaps while eight actors walk for the first time (B3).

getFrameBounds() rasterises a 256x256 cell with getImageData the first time a
frame is drawn, so the first walk may hitch. This records the frame gaps of
that walk (and of a second walk, when the bounds are cached).

Output: qa/evidence/first-walk-probe.json
"""
import json
import os
import socket
import subprocess
import sys
import time

os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/.chromium-libs/usr/lib/x86_64-linux-gnu")
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = int(os.environ.get("PORT", "8191"))
URL = f"http://127.0.0.1:{PORT}/index.html"

HOOK = """
window.__gaps = [];
(function tick() {
  let last = performance.now();
  const step = () => {
    const now = performance.now();
    window.__gaps.push(now - last);
    last = now;
    requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
})();
"""

JS_WALK = """async (which) => {
  const v = window.__V9__.view;
  window.__gaps.length = 0;
  const ids = v.world.actors.actors.map(a => a.id);
  for (const id of ids) v.leaveSeat(id);
  await new Promise(r => setTimeout(r, 2600));
  const g1 = window.__gaps.slice();
  for (const id of ids) v.goSeat(id);
  await new Promise(r => setTimeout(r, 2600));
  const g2 = window.__gaps.slice();
  return { walk: g1, back: g2 };
}"""


def stats(v):
    v = sorted(v)
    n = len(v)
    if not n:
        return {}
    pick = lambda p: round(v[min(n - 1, int(p * n))], 2)
    return {"n": n, "p50": pick(0.5), "p95": pick(0.95), "max": round(v[-1], 2),
            "over33": sum(1 for x in v if x > 33), "over50": sum(1 for x in v if x > 50)}


def main():
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", PORT))
    except OSError:
        print("port busy")
        return 1
    finally:
        s.close()
    server = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT)], cwd=ROOT,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.2)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(args=["--no-sandbox"])
            ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                is_mobile=True, has_touch=True)
            ctx.add_init_script(HOOK)
            pg = ctx.new_page()
            pg.goto(URL, wait_until="load")
            pg.wait_for_function("window.__V9__ && window.__V9__.ready === true", timeout=30000)
            pg.wait_for_timeout(4500)
            res = pg.evaluate(JS_WALK, "first")
            b.close()
    finally:
        server.terminate()
    out = {"root": ROOT, "firstWalk": stats(res["walk"]), "walkBack": stats(res["back"])}
    os.makedirs(os.path.join(ROOT, "qa/evidence"), exist_ok=True)
    with open(os.path.join(ROOT, "qa/evidence/first-walk-probe.json"), "w") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

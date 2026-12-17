#!/usr/bin/env python3
"""MY AI OFFICE — Phase 2-B P2 evidence shots (before / after 같은 크롭).

Usage:  python3 tools/p2_shots.py <repo-root> <prefix>
        e.g. python3 tools/p2_shots.py . p2-after
             python3 tools/p2_shots.py ../before-v90 p2-before

Freezes the stage (v.frozen) and renders one preset at a time, then copies the
canvas region at Nx so the same crop can be compared between two trees.
"""
import base64
import os
import subprocess
import sys
import time

os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/.chromium-libs/usr/lib/x86_64-linux-gnu")
from playwright.sync_api import sync_playwright  # noqa: E402

PORT = 8164
SHOTS = [
    # name, preset, [x, y, w, h, zoom], pre
    ("desk-a", "am", [598, 300, 104, 94, 6], None),
    ("desk-b", "am", [308, 284, 104, 94, 6], None),
    ("window-rain", "rain", [770, 105, 215, 195, 4], None),
    ("window-snow", "snow", [770, 105, 215, 195, 4], None),
    ("window-night", "night", [770, 105, 215, 195, 4], None),
    ("window-am", "am", [770, 105, 215, 195, 4], None),
    ("ao-walk", "am", [470, 300, 280, 220, 3], "stand"),
    ("full-am", "am", None, "stand"),
    ("full-night", "night", None, None),
    ("full-rain", "rain", None, None),
    ("full-snow", "snow", None, None),
    ("full-pm", "pm", None, None),
]


def main():
    root = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
    prefix = sys.argv[2] if len(sys.argv) > 2 else "p2"
    out_dir = os.path.join(root, "qa/evidence")
    os.makedirs(out_dir, exist_ok=True)
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"],
                           cwd=root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.2)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(args=["--no-sandbox"])
            page = b.new_context(viewport={"width": 1280, "height": 1000}).new_page()
            page.goto(f"http://127.0.0.1:{PORT}/index.html", wait_until="load")
            page.wait_for_function("window.__V9__ && window.__V9__.ready===true", timeout=40000)
            page.wait_for_timeout(2500)
            stood = False
            for name, preset, crop, pre in SHOTS:
                if pre == "stand" and not stood:
                    page.evaluate("()=>{ const v=window.OfficeView; v.frozen=false; v.standAll && v.standAll(); }")
                    page.wait_for_timeout(4200)
                    page.evaluate("()=>{ const v=window.OfficeView; v.frozen=true; }")
                    stood = True
                page.evaluate("""(p)=>{ const v=window.OfficeView; v.frozen=true;
                    v.applyPreset(p,true); v.state.clock=3; v.renderer.draw(v.state); }""", preset)
                path = os.path.join(out_dir, f"{prefix}-{name}.png")
                if crop is None:
                    page.locator("#office-canvas").screenshot(path=path)
                else:
                    url = page.evaluate("""(c)=>{const cv=document.getElementById('office-canvas');
                        const t=document.createElement('canvas'); t.width=c[2]*c[4]; t.height=c[3]*c[4];
                        const x=t.getContext('2d'); x.imageSmoothingEnabled=true;
                        x.drawImage(cv,c[0],c[1],c[2],c[3],0,0,t.width,t.height);
                        return t.toDataURL('image/png');}""", crop)
                    open(path, "wb").write(base64.b64decode(url.split(",", 1)[1]))
                print("saved", path)
            b.close()
    finally:
        srv.terminate()


if __name__ == "__main__":
    main()

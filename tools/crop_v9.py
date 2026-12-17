#!/usr/bin/env python3
"""Crop helper: render a region of the v9 office canvas at Nx for visual inspection."""
import base64
import os
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8159
os.environ["LD_LIBRARY_PATH"] = "/workspace/.chromium-libs/usr/lib/x86_64-linux-gnu"


def main():
    shots = [
        ("crop-boss", [260, 230, 380, 300, 3], None),
        ("crop-ai", [600, 300, 380, 300, 3], None),
        ("crop-boss-overlay", [260, 230, 380, 300, 3], {"bounds": True, "anchors": True, "seat": True}),
    ]
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"],
                           cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.2)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(args=["--no-sandbox"])
            pg = b.new_context(viewport={"width": 1280, "height": 1000}).new_page()
            pg.goto(f"http://127.0.0.1:{PORT}/index.html", wait_until="load")
            pg.wait_for_function("window.__V9__ && window.__V9__.ready===true", timeout=30000)
            pg.wait_for_timeout(4500)
            for name, crop, dbg in shots:
                pg.evaluate("""(o)=>{ const v=window.OfficeView; v.frozen=true; if(o) Object.assign(v.state.debug,o); v.renderer.draw(v.state); }""", dbg)
                url = pg.evaluate("""(c)=>{const cv=document.getElementById('office-canvas');const t=document.createElement('canvas');t.width=c[2]*c[4];t.height=c[3]*c[4];const x=t.getContext('2d');x.imageSmoothingEnabled=true;x.drawImage(cv,c[0],c[1],c[2],c[3],0,0,t.width,t.height);return t.toDataURL('image/png');}""", crop)
                head, b64 = url.split(",", 1)
                open(os.path.join(ROOT, "qa/evidence", f"{name}.png"), "wb").write(base64.b64decode(b64))
            b.close()
    finally:
        srv.terminate()
    print("ok")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""quick visual shots of the polish pass (selection ring / halo / compact HUD)."""
import os
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVID = os.path.join(ROOT, "qa/evidence")
os.makedirs(EVID, exist_ok=True)
PORT = 8147
CHROMIUM_LIBS = "/workspace/.chromium-libs/usr/lib/x86_64-linux-gnu"


def wait_port(port, timeout=15):
    import socket
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with socket.create_connection(("127.0.0.1", port), 0.3):
                return True
        except OSError:
            time.sleep(0.1)
    return False


def main():
    os.environ["LD_LIBRARY_PATH"] = CHROMIUM_LIBS + (":" + os.environ["LD_LIBRARY_PATH"] if os.environ.get("LD_LIBRARY_PATH") else "")
    server = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"],
                              cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        wait_port(PORT)
        with sync_playwright() as p:
            b = p.chromium.launch(args=["--no-sandbox"])
            for label, vp, dpr, mobile in (("desktop", {"width": 1280, "height": 1000}, 1, False),
                                           ("mobile", {"width": 390, "height": 844}, 2, True)):
                ctx = b.new_context(viewport=vp, device_scale_factor=dpr, is_mobile=mobile, has_touch=mobile)
                page = ctx.new_page()
                page.goto(f"http://127.0.0.1:{PORT}/index.html", wait_until="load")
                page.wait_for_function("window.__V9__ && window.__V9__.ready === true", timeout=30000)
                page.wait_for_timeout(3500)
                page.evaluate("""() => { const v = window.OfficeView;
                    v.frozen = true;
                    v.state.ui.statuses.gpt = {key:'working', label:'작업중', color:'#3B7DD8'};
                    v.state.ui.statuses.muse = {key:'unknown', label:'확인 대기', color:'#E8A33D'};
                    v.state.ui.selected = 'gpt';
                    v.renderer.draw(v.state); }""")
                page.wait_for_timeout(300)
                clip = page.evaluate("""() => { const c = document.getElementById('office-canvas').getBoundingClientRect();
                    return {x:c.x, y:c.y, w:c.width, h:c.height, cw: c.width}; }""")
                page.screenshot(path=os.path.join(EVID, f"p-{label}-full.png"))
                canvas = page.locator("#office-canvas")
                canvas.screenshot(path=os.path.join(EVID, f"p-{label}-canvas.png"))
                # standing selection (floor ring should be visible on open floor)
                page.evaluate("""() => { const v = window.OfficeView; v.frozen = false; v.standAll(); }
                    """)
                page.wait_for_timeout(2500)
                page.evaluate("""() => { const v = window.OfficeView; v.frozen = true; v.state.ui.selected = 'gpt'; v.renderer.draw(v.state); }""")
                page.wait_for_timeout(200)
                canvas.screenshot(path=os.path.join(EVID, f"p-{label}-standing.png"))
                print(label, "canvas css width", round(clip["w"], 1), "compact?", page.evaluate("() => window.OfficeView.renderer.lastHudCompact"))
                ctx.close()
            b.close()
    finally:
        server.terminate()


if __name__ == "__main__":
    main()

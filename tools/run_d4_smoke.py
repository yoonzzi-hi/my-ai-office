#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — D4 smoke run: load index.html, report console/runtime state."""
import json
import os
import socket
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8141
BASE = f"http://127.0.0.1:{PORT}"
URL = f"{BASE}/index.html"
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


def main():
    os.environ["LD_LIBRARY_PATH"] = CHROMIUM_LIBS + (":" + os.environ.get("LD_LIBRARY_PATH", "") if os.environ.get("LD_LIBRARY_PATH") else "")
    server = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"],
                              cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if not wait_port(PORT):
            raise RuntimeError("server did not start")
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox"])
            ctx = browser.new_context(viewport={"width": 1280, "height": 1000}, device_scale_factor=1)
            page = ctx.new_page()
            console, errors, requests, failed = [], [], [], []
            page.on("console", lambda m: console.append({"type": m.type, "text": m.text}))
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("request", lambda r: requests.append(r.url))
            page.on("requestfailed", lambda r: failed.append({"url": r.url, "err": r.failure}))
            page.goto(URL, wait_until="load")
            page.wait_for_timeout(6000)
            info = page.evaluate("""() => {
              const v = window.__V9__ || {};
              return {
                ready: !!v.ready, error: v.error || null,
                officeReady: !!(window.OfficeView && window.OfficeView.ready),
                summary: v.view ? v.view.getSummary() : null,
                errors: window.__err || null,
                tasksDom: document.querySelectorAll('#task-list .task').length,
                roster: document.querySelectorAll('#office-roster .roster').length,
                canvas: (() => { const c=document.getElementById('office-canvas'); return c ? [c.width, c.height] : null; })(),
              };
            }""")
            page.screenshot(path=os.path.join(ROOT, "qa/evidence/d4-smoke-desktop.png"), full_page=False)
            stage = page.query_selector("#office-stage")
            if stage:
                stage.screenshot(path=os.path.join(ROOT, "qa/evidence/d4-smoke-stage.png"))
            print(json.dumps({"info": info, "console": console[:20], "pageerrors": errors[:10],
                              "failed": failed[:10], "requests": sorted(set(requests))[:40]}, ensure_ascii=False, indent=1))
            browser.close()
    finally:
        server.terminate()


if __name__ == "__main__":
    main()

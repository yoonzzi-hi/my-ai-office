#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — 라이브(GitHub Pages) 무대 제스처 확인.

 - 새 빌드(data/v9/cache-manifest.json build)가 실제로 내려오는지
 - 콘솔/페이지 오류 0 · 8인 렌더 · 로드된 파일이 v9 뿐인지
 - 버튼 확대 → 드래그 팬 → 두 번 탭 리셋 → 모바일 핀치
결과 -> qa/gesture-live-results.json, 스크린샷 -> qa/evidence/gesture-live-*.png
"""
import json
import os
import time

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVID = os.path.join(ROOT, "qa/evidence")
BASE = "https://yoonzzi-hi.github.io/my-ai-office/"
BUILD = json.load(open(os.path.join(ROOT, "data/v9/cache-manifest.json")))["build"]
CHROMIUM_LIBS = "/workspace/.chromium-libs/usr/lib/x86_64-linux-gnu"

STATE_JS = """() => {
  const v = window.OfficeView;
  const st = v.zoomState();
  const R = (id) => { const r = document.getElementById(id).getBoundingClientRect();
    return [+r.left.toFixed(1), +r.top.toFixed(1), +r.width.toFixed(1), +r.height.toFixed(1)]; };
  return { ...st, selected: v.selected, inner: R('office-inner'), stageRect: R('office-stage'),
           transform: document.getElementById('office-inner').style.transform };
}"""


def pinch(cdp, cx, cy, gap0, gap1, steps=12):
    def pts(gap):
        return [{"x": cx - gap / 2, "y": cy, "id": 1, "radiusX": 2, "radiusY": 2, "force": 1},
                {"x": cx + gap / 2, "y": cy, "id": 2, "radiusX": 2, "radiusY": 2, "force": 1}]
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": pts(gap0)})
    for i in range(1, steps + 1):
        g = gap0 + (gap1 - gap0) * i / steps
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": pts(g)})
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})


def main():
    os.environ["LD_LIBRARY_PATH"] = CHROMIUM_LIBS + (":" + os.environ.get("LD_LIBRARY_PATH", "")
                                                    if os.environ.get("LD_LIBRARY_PATH") else "")
    out = {"url": BASE, "expectBuild": BUILD, "checkedAt": time.strftime("%Y-%m-%d %H:%M:%S")}
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        for label, vp, mob, dpr in (("desktop", {"width": 1280, "height": 1000}, False, 1),
                                    ("mobile", {"width": 390, "height": 844}, True, 2)):
            ctx = browser.new_context(viewport=vp, device_scale_factor=dpr, is_mobile=mob, has_touch=mob)
            page = ctx.new_page()
            errs = {"console": [], "page": [], "failed": []}
            page.on("console", lambda m: errs["console"].append(m.text[:200]) if m.type == "error" else None)
            page.on("pageerror", lambda e: errs["page"].append(str(e)[:200]))
            page.on("requestfailed", lambda r: errs["failed"].append(r.url[:140]))
            reqs = set()
            page.on("request", lambda r: reqs.add(r.url))
            page.goto(BASE + "?v=" + str(int(time.time())))
            page.wait_for_function("() => window.__V9__ && window.__V9__.ready", timeout=60000)
            page.wait_for_timeout(4500)
            r = {"build": None, "errors": errs}
            r["build"] = page.evaluate("""async () => (await (await fetch('data/v9/cache-manifest.json', {cache:'no-store'})).json()).build""")
            r["boot"] = page.evaluate("""() => ({ actors: window.OfficeView.world.actors.actors.length,
                                                 fps: +window.OfficeView.fps.toFixed(1) })""")
            r["initial"] = page.evaluate(STATE_JS)
            page.screenshot(path=os.path.join(EVID, f"gesture-live-{label}-01-initial.png"))

            page.click("#more-btn")
            page.wait_for_timeout(360)
            for _ in range(3):
                page.click(".zoomctl button[data-z='in']")
                page.wait_for_timeout(120)
            r["zoom"] = page.evaluate(STATE_JS)
            page.click("#sheet-close")
            page.wait_for_timeout(320)
            page.screenshot(path=os.path.join(EVID, f"gesture-live-{label}-02-zoom.png"))

            st = r["zoom"]["stage"]
            sx, sy, sw, sh = r["zoom"]["stageRect"] if "stageRect" in r["zoom"] else (0, 0, 390, 360)
            cx, cy = 390 / 2, 300 / 2 + 40
            if mob:
                cdp = ctx.new_cdp_session(page)
                pinch(cdp, cx, cy, 80, 220)
                page.wait_for_timeout(300)
                r["pinch"] = page.evaluate(STATE_JS)
                page.screenshot(path=os.path.join(EVID, f"gesture-live-{label}-03-pinch.png"))
                # touch drag
                cdp.send("Input.dispatchTouchEvent", {"type": "touchStart",
                         "touchPoints": [{"x": cx, "y": cy + 80, "id": 1, "radiusX": 2, "radiusY": 2, "force": 1}]})
                for i in range(1, 9):
                    cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [
                        {"x": cx - 12 * i, "y": cy + 80 - 6 * i, "id": 1, "radiusX": 2, "radiusY": 2, "force": 1}]})
                cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
            else:
                page.mouse.move(640, 250)
                page.mouse.down()
                for i in range(1, 9):
                    page.mouse.move(640 - 15 * i, 250 - 6 * i)
                page.mouse.up()
            page.wait_for_timeout(300)
            r["pan"] = page.evaluate(STATE_JS)
            page.screenshot(path=os.path.join(EVID, f"gesture-live-{label}-04-pan.png"))

            # 두 번 탭 리셋
            page.touchscreen.tap(195, 300) if mob else page.mouse.click(640, 300)
            page.wait_for_timeout(90)
            page.touchscreen.tap(195, 300) if mob else page.mouse.click(640, 300)
            page.wait_for_timeout(500)
            r["reset"] = page.evaluate(STATE_JS)
            page.screenshot(path=os.path.join(EVID, f"gesture-live-{label}-05-reset.png"))

            r["requests"] = sorted({u.split("my-ai-office/")[-1].split("?")[0] for u in reqs if "my-ai-office" in u})[:40]

            # 세로 드래그(상하 팬) — zoom=1 에서 HUD 가리던 위쪽·드로어 경계까지
            page.evaluate("() => window.OfficeView.resetView()")
            page.wait_for_timeout(260)
            home = page.evaluate(STATE_JS)
            vv = home["visible"]
            cx = 390 / 2 if mob else 640
            cy = (vv["top"] + vv["bottom"]) / 2
            r["vpanHome"] = {k: home[k] for k in ("zoom", "pan", "limits", "visible", "gap", "covers")}
            if mob:
                def tdir(x0, y0, dy):
                    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart",
                             "touchPoints": [{"x": x0, "y": y0, "id": 1, "radiusX": 2, "radiusY": 2, "force": 1}]})
                    for i in range(1, 11):
                        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [
                            {"x": x0, "y": y0 + dy * i / 10, "id": 1, "radiusX": 2, "radiusY": 2, "force": 1}]})
                    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
                tdir(cx, cy - 50, 120)
                tdir(cx, cy - 30, 120)
            else:
                page.mouse.move(cx, cy - 50)
                page.mouse.down()
                for i in range(1, 11):
                    page.mouse.move(cx, cy - 50 + 120 * i / 10)
                page.mouse.up()
                page.wait_for_timeout(120)
                page.mouse.move(cx, cy - 30)
                page.mouse.down()
                for i in range(1, 11):
                    page.mouse.move(cx, cy - 30 + 120 * i / 10)
                page.mouse.up()
            page.wait_for_timeout(320)
            vd = page.evaluate(STATE_JS)
            r["vpanDown"] = {k: vd[k] for k in ("zoom", "pan", "limits", "gap", "visibleCovered", "inner")}
            page.screenshot(path=os.path.join(EVID, f"gesture-live-{label}-06-vdrag-down.png"))
            if mob:
                tdir(cx, cy - 30, -120)
                tdir(cx, cy - 10, -120)
                tdir(cx, cy - 10, -120)
            else:
                for k in range(3):
                    page.mouse.move(cx, cy - 30)
                    page.mouse.down()
                    for i in range(1, 11):
                        page.mouse.move(cx, cy - 30 - 120 * i / 10)
                    page.mouse.up()
                    page.wait_for_timeout(100)
            page.wait_for_timeout(320)
            vu = page.evaluate(STATE_JS)
            r["vpanUp"] = {k: vu[k] for k in ("zoom", "pan", "limits", "gap", "visibleCovered", "inner")}
            page.screenshot(path=os.path.join(EVID, f"gesture-live-{label}-07-vdrag-up.png"))
            r["vpanPass"] = (vd["pan"]["y"] - home["pan"]["y"] > 60 and vu["visibleCovered"] is True
                             and vd["visibleCovered"] is True)
            out[label] = r
            ctx.close()
        browser.close()
    json.dump(out, open(os.path.join(ROOT, "qa/gesture-live-results.json"), "w"), ensure_ascii=False, indent=1)
    for label in ("desktop", "mobile"):
        r = out[label]
        print(f"\n== {label} ==")
        print(" build:", r["build"], "match:", r["build"] == BUILD)
        print(" boot:", r["boot"])
        print(" initial:", {k: r["initial"][k] for k in ("zoom", "pan", "covers")})
        print(" zoom:", {k: r["zoom"][k] for k in ("zoom", "pan", "covers")})
        if "pinch" in r:
            print(" pinch:", {k: r["pinch"][k] for k in ("zoom", "pan", "covers")})
        print(" pan:", {k: r["pan"][k] for k in ("zoom", "pan", "covers")})
        print(" reset:", {k: r["reset"][k] for k in ("zoom", "pan", "covers")})
        print(" vpan home:", r.get("vpanHome"))
        print(" vpan down:", r.get("vpanDown"))
        print(" vpan up:", r.get("vpanUp"))
        print(" vpan pass:", r.get("vpanPass"))
        print(" errors:", {k: len(v) for k, v in r["errors"].items()}, r["errors"]["console"][:2], r["errors"]["page"][:2])
        print(" requests:", r["requests"][:12])


if __name__ == "__main__":
    main()

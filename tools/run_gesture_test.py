#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — 무대 터치 줌 · 드래그 팬 · 두 번 탭 리셋 검증 (headless Chromium).

검사 항목
 1. 부팅: 콘솔/페이지 오류 0 · 8인 렌더
 2. 초기 상태: zoom 1 · 빈 여백 없음(covers) · 모바일 크롭 폭 기록
 3. 더보기 시트 +/- 버튼: 같은 zoom·pan 상태 공유 · 1.0~2.4 범위
 4. 확대 후 캐릭터 탭 정확도(pointerToLogical + hitTest) — 탭 지점 = 실제 캐릭터
 5. 드래그 팬: 이동량·경계 클램핑(빈 여백 0)
 6. 두 손가락 핀치(CDP 터치): 확대·축소 · 중심점 고정 · 범위 1.0~2.4
 7. 두 번 탭 리셋: zoom 1 · pan 0 · 중앙 정렬 복귀
 8. 드래그로 캐릭터를 끌었을 때 상세 시트가 열리지 않음(탭 충돌 방지)
 9. 기존 기능 회귀: 8인 착석·이탈 2사이클 · 격자 왕복
결과 -> qa/gesture-test-results.json, 스크린샷 -> qa/evidence/gesture-*.png
"""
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
PORT = 8163
URL = f"http://127.0.0.1:{PORT}/index.html"
CHROMIUM_LIBS = "/workspace/.chromium-libs/usr/lib/x86_64-linux-gnu"

STATE_JS = """() => {
  const v = window.OfficeView;
  const st = v.zoomState();
  const cv = document.getElementById('office-canvas').getBoundingClientRect();
  const ir = document.getElementById('office-inner').getBoundingClientRect();
  const sr = document.getElementById('office-stage').getBoundingClientRect();
  return { ...st, selected: v.selected,
           canvas: [+cv.left.toFixed(1), +cv.top.toFixed(1), +cv.width.toFixed(1), +cv.height.toFixed(1)],
           inner: [+ir.left.toFixed(1), +ir.top.toFixed(1), +ir.width.toFixed(1), +ir.height.toFixed(1)],
           stage: [+sr.left.toFixed(1), +sr.top.toFixed(1), +sr.width.toFixed(1), +sr.height.toFixed(1)],
           sheet: !document.getElementById('office-detail').hidden,
           transform: document.getElementById('office-inner').style.transform };
}"""


def actor_point(page, actor_id):
    """변환(줌·팬)이 걸린 캔버스에서 그 캐릭터의 화면 좌표(보이는 픽셀 중심)를 구한다."""
    return page.evaluate(
        """(id) => {
          const v = window.OfficeView;
          const b = v.renderer.lastBuild;
          const u = b.units.find(x => x.kind === 'actor' && x.actorId === id);
          const cv = document.getElementById('office-canvas');
          const r = cv.getBoundingClientRect();
          const lx = u.screen.x + u.screen.w / 2, ly = u.screen.y + u.screen.h * 0.55;
          return { x: r.left + lx * (r.width / 1200), y: r.top + ly * (r.height / 800),
                   lx: +lx.toFixed(1), ly: +ly.toFixed(1) };
        }""", actor_id)


def visible_actor(page, ids):
    """무대 안쪽이고 HUD·시트에 가려지지 않은(최상위 요소가 캔버스) 캐릭터를 고른다."""
    st = page.evaluate(STATE_JS)
    sx, sy, sw, sh = st["stage"]
    for aid in ids:
        p = actor_point(page, aid)
        if not (sx + 12 <= p["x"] <= sx + sw - 12 and sy + 12 <= p["y"] <= sy + sh - 12):
            continue
        top = page.evaluate("""(pt) => { const e = document.elementFromPoint(pt.x, pt.y);
                                          return e ? (e.id || e.tagName) : null; }""", p)
        if top in ("office-canvas", "OFFICE-CANVAS", "office-stage"):
            p["top"] = top
            return aid, p
    return None, None


def tap(page, x, y, mobile):
    if mobile:
        page.touchscreen.tap(x, y)
    else:
        page.mouse.click(x, y)


def mouse_drag(page, x0, y0, dx, dy, steps=8):
    page.mouse.move(x0, y0)
    page.mouse.down()
    for i in range(1, steps + 1):
        page.mouse.move(x0 + dx * i / steps, y0 + dy * i / steps)
    page.mouse.up()


def touch_drag(cdp, x0, y0, dx, dy, steps=10):
    def pt(x, y):
        return [{"x": x, "y": y, "id": 1, "radiusX": 2, "radiusY": 2, "force": 1}]
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": pt(x0, y0)})
    for i in range(1, steps + 1):
        cdp.send("Input.dispatchTouchEvent",
                 {"type": "touchMove", "touchPoints": pt(x0 + dx * i / steps, y0 + dy * i / steps)})
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})


def pinch(cdp, cx, cy, gap0, gap1, steps=12):
    def pts(gap):
        return [{"x": cx - gap / 2, "y": cy, "id": 1, "radiusX": 2, "radiusY": 2, "force": 1},
                {"x": cx + gap / 2, "y": cy, "id": 2, "radiusX": 2, "radiusY": 2, "force": 1}]
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": pts(gap0)})
    for i in range(1, steps + 1):
        g = gap0 + (gap1 - gap0) * i / steps
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": pts(g)})
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})


def run_context(p, label, vp, mobile, dpr, shots, out):
    browser = p.chromium.launch(args=["--no-sandbox"])
    ctx = browser.new_context(viewport=vp, device_scale_factor=dpr, is_mobile=mobile, has_touch=mobile)
    page = ctx.new_page()
    logs = {"console": [], "pageerror": [], "failed": []}
    page.on("console", lambda m: logs["console"].append({"type": m.type, "text": m.text[:200]})
            if m.type in ("error",) else None)
    page.on("pageerror", lambda e: logs["pageerror"].append(str(e)[:300]))
    page.on("requestfailed", lambda r: logs["failed"].append({"url": r.url[:160], "err": r.failure}))
    cdp = ctx.new_cdp_session(page) if mobile else None

    page.goto(URL)
    page.wait_for_function("() => window.__V9__ && window.__V9__.ready", timeout=40000)
    page.wait_for_timeout(4200)          # 8인 입장·착석 연출 종료 대기

    res = {"viewport": vp, "dpr": dpr, "mobile": mobile}
    res["boot"] = page.evaluate("""() => {
      const v = window.OfficeView;
      return { actors: v.world.actors.actors.length,
               seated: Object.values(v.seatCtl.actors).filter(a => a.mode === 'seated').length,
               fps: +v.fps.toFixed(1) };
    }""")

    # ---- 2. 초기 상태
    s0 = page.evaluate(STATE_JS)
    res["initial"] = s0
    page.screenshot(path=os.path.join(EVID, f"gesture-{label}-00-initial.png"))

    # ---- 3. + 버튼 ×3 → 1.6배
    page.click("#more-btn")
    page.wait_for_timeout(360)
    for _ in range(3):
        page.click(".zoomctl button[data-z='in']")
        page.wait_for_timeout(120)
    s1 = page.evaluate(STATE_JS)
    res["btnZoomIn"] = s1
    page.screenshot(path=os.path.join(EVID, f"gesture-{label}-01-btn-zoom.png"))
    page.click("#sheet-close")          # 시트 뒤로는 무대 포인터가 닿지 않는다
    page.wait_for_timeout(320)

    # ---- 4. 확대 상태에서 캐릭터 탭 정확도
    page.evaluate("() => { window.OfficeView.selected = null; }")
    ids = ["pickle", "gpt", "gemini", "claude", "grok", "muse", "boss", "wife"]
    aid, pt = visible_actor(page, ids)
    if aid:
        tap(page, pt["x"], pt["y"], mobile)
        page.wait_for_timeout(560)
        st = page.evaluate(STATE_JS)
        res["tapZoomed"] = {"actor": aid, "point": [round(pt["x"], 1), round(pt["y"], 1)],
                            "selected": st["selected"], "sheet": st["sheet"],
                            "pass": st["selected"] == aid}
        page.screenshot(path=os.path.join(EVID, f"gesture-{label}-02-tap-zoomed.png"))
        page.evaluate("() => { const x = document.getElementById('od-close'); if (x) x.click(); }")
        page.wait_for_timeout(180)
    else:
        res["tapZoomed"] = {"pass": False, "reason": "no visible actor"}

    # ---- 8. 드래그로 캐릭터를 끌어도 상세 시트가 열리지 않는다 (확대 상태, 캐릭터가 보일 때)
    page.evaluate("() => { window.OfficeView.selected = null; window.OfficeView.drawDetail(); }")
    aid2, pt2 = visible_actor(page, ids)
    if aid2:
        if mobile:
            touch_drag(cdp, pt2["x"], pt2["y"], 0, -60)
        else:
            mouse_drag(page, pt2["x"], pt2["y"], 0, -60)
        page.wait_for_timeout(420)
        st = page.evaluate(STATE_JS)
        res["dragNoSelect"] = {"actor": aid2, "selected": st["selected"], "sheet": st["sheet"],
                               "pass": st["selected"] is None}
    else:
        res["dragNoSelect"] = {"pass": False, "reason": "no visible actor"}
    page.evaluate("() => window.OfficeView.resetView()")
    page.wait_for_timeout(320)
    for _ in range(3):
        page.evaluate("() => window.OfficeView.setZoom(window.OfficeView.zoom + 0.2)")
        page.wait_for_timeout(90)

    # ---- 5. 드래그 팬 (확대 상태) + 경계 클램핑
    before = page.evaluate(STATE_JS)
    sx, sy, sw, sh = before["stage"]
    cx, cy = sx + sw / 2, sy + sh / 2
    if mobile:
        touch_drag(cdp, cx, cy, -140, -70)
    else:
        mouse_drag(page, cx, cy, -140, -70)
    page.wait_for_timeout(260)
    after = page.evaluate(STATE_JS)
    res["drag"] = {
        "beforePan": before["pan"], "afterPan": after["pan"],
        "moved": round(abs(after["pan"]["x"] - before["pan"]["x"]) + abs(after["pan"]["y"] - before["pan"]["y"]), 2),
        "covers": after["covers"],
        "pass": (abs(after["pan"]["x"] - before["pan"]["x"]) > 20 and after["covers"] is True),
    }
    page.screenshot(path=os.path.join(EVID, f"gesture-{label}-03-pan.png"))

    # 경계 밖으로 크게 끌기 → 클램프
    if mobile:
        touch_drag(cdp, cx, cy, -4000, -4000)
    else:
        mouse_drag(page, cx, cy, -4000, -4000)
    page.wait_for_timeout(260)
    edge = page.evaluate(STATE_JS)
    lim = edge["limits"]
    res["clamp"] = {"pan": edge["pan"], "limits": lim, "covers": edge["covers"],
                    "inner": edge["inner"], "stageRect": edge["stage"],
                    "atLimit": (abs(edge["pan"]["x"] - lim["xMin"]) < 0.8 or abs(edge["pan"]["x"] - lim["xMax"]) < 0.8),
                    "pass": edge["covers"] is True}
    page.screenshot(path=os.path.join(EVID, f"gesture-{label}-04-clamp.png"))

    # ---- 7. 두 번 탭 리셋
    def double_tap(x, y):
        tap(page, x, y, mobile)
        page.wait_for_timeout(90)
        tap(page, x, y, mobile)

    double_tap(sx + sw * 0.5, sy + sh * 0.78)
    page.wait_for_timeout(420)
    rst = page.evaluate(STATE_JS)
    res["doubleTapReset"] = {"zoom": rst["zoom"], "pan": rst["pan"], "covers": rst["covers"],
                             "transform": rst["transform"],
                             "pass": abs(rst["zoom"] - 1) < 1e-3 and rst["covers"] is True and
                                     abs(rst["pan"]["x"]) < 0.5}
    page.screenshot(path=os.path.join(EVID, f"gesture-{label}-05-reset.png"))

    # ---- 6. 핀치 (모바일만, CDP 실제 터치)
    if mobile:
        z0 = page.evaluate(STATE_JS)["zoom"]
        pinch(cdp, cx, cy, 70, 210, steps=14)
        page.wait_for_timeout(300)
        pin = page.evaluate(STATE_JS)
        page.screenshot(path=os.path.join(EVID, f"gesture-{label}-06-pinch-out.png"))

        aid3, pt3 = visible_actor(page, ids)
        tapok = None
        if aid3:
            page.evaluate("() => { window.OfficeView.selected = null; }")
            tap(page, pt3["x"], pt3["y"], mobile)
            page.wait_for_timeout(560)
            st = page.evaluate(STATE_JS)
            tapok = {"actor": aid3, "selected": st["selected"], "pass": st["selected"] == aid3}
            page.evaluate("() => { const x = document.getElementById('od-close'); if (x) x.click(); }")
            page.wait_for_timeout(160)

        pinch(cdp, cx, cy, 210, 60, steps=14)
        page.wait_for_timeout(300)
        pinIn = page.evaluate(STATE_JS)
        page.screenshot(path=os.path.join(EVID, f"gesture-{label}-07-pinch-in.png"))
        res["pinch"] = {
            "zoom0": z0, "zoomOut": pin["zoom"], "coversOut": pin["covers"],
            "zoomIn": pinIn["zoom"], "coversIn": pinIn["covers"],
            "tapAfterPinch": tapok,
            "pass": pin["zoom"] > z0 + 0.3 and pin["covers"] is True and
                    pinIn["zoom"] < pin["zoom"] and pinIn["zoom"] >= 1 - 1e-6 and pinIn["covers"] is True,
        }
        double_tap(sx + sw * 0.5, sy + sh * 0.78)
        page.wait_for_timeout(400)
        res["resetAfterPinch"] = page.evaluate(STATE_JS)["zoom"]

    # ---- 9. 회귀: 착석·이탈 2사이클 + 격자 왕복
    if page.evaluate("() => document.getElementById('sheet').classList.contains('show')"):
        page.click("#sheet-close")
        page.wait_for_timeout(250)
    seats = page.evaluate("""() => { const v = window.OfficeView; const r = v.runSitLeaveTest(2);
      return { allPass: r.allPass, passCount: r.passCount, total: r.total, aggregate: r.aggregate,
               gridRoundTrip: r.gridRoundTrip, occupancy: r.occupancy }; }""")
    res["seatRegression"] = seats
    page.wait_for_timeout(400)

    # ---- 줌 상태에서 페이지 전체 스크린샷
    page.click("#more-btn")
    page.wait_for_timeout(320)
    page.click(".zoomctl button[data-z='in']")
    page.click(".zoomctl button[data-z='in']")
    page.wait_for_timeout(520)
    page.screenshot(path=os.path.join(EVID, f"gesture-{label}-08-zoom-1.4.png"))
    page.evaluate("() => window.OfficeView.resetView()")
    page.wait_for_timeout(420)
    page.screenshot(path=os.path.join(EVID, f"gesture-{label}-09-final.png"))

    res["errors"] = {"console": logs["console"], "page": logs["pageerror"], "failed": logs["failed"]}
    res["scroll"] = page.evaluate("""() => ({ docH: document.documentElement.scrollHeight,
                                               vh: window.innerHeight,
                                               stageTouch: getComputedStyle(document.getElementById('office-stage')).touchAction,
                                               canvasTouch: getComputedStyle(document.getElementById('office-canvas')).touchAction })""")
    out[label] = res
    ctx.close()
    browser.close()


def main():
    os.environ["LD_LIBRARY_PATH"] = CHROMIUM_LIBS + (":" + os.environ.get("LD_LIBRARY_PATH", "")
                                                    if os.environ.get("LD_LIBRARY_PATH") else "")
    server = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"],
                              cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    t0 = time.time()
    while time.time() - t0 < 8:
        try:
            socket.create_connection(("127.0.0.1", PORT), timeout=1)
            break
        except OSError:
            time.sleep(0.2)
    out = {"url": URL, "checkedAt": time.strftime("%Y-%m-%d %H:%M:%S")}
    try:
        with sync_playwright() as p:
            run_context(p, "desktop", {"width": 1280, "height": 1000}, False, 1, None, out)
            run_context(p, "mobile", {"width": 390, "height": 844}, True, 2, None, out)
    finally:
        server.terminate()
    with open(os.path.join(ROOT, "qa/gesture-test-results.json"), "w") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    # 요약
    for label in ("desktop", "mobile"):
        r = out[label]
        print(f"\n== {label} ==")
        print(" boot:", r["boot"])
        print(" initial:", {k: r["initial"][k] for k in ("zoom", "pan", "covers", "transform")})
        print(" btnZoomIn:", {k: r["btnZoomIn"][k] for k in ("zoom", "pan", "covers", "transform")})
        print(" tapZoomed:", r["tapZoomed"])
        print(" drag:", r["drag"])
        print(" clamp:", r["clamp"])
        print(" dragNoSelect:", r["dragNoSelect"])
        print(" doubleTapReset:", r["doubleTapReset"])
        if "pinch" in r:
            print(" pinch:", r["pinch"])
            print(" resetAfterPinch:", r["resetAfterPinch"])
        print(" seatRegression:", {k: r["seatRegression"][k] for k in ("allPass", "passCount", "total")})
        print(" errors:", {k: len(v) for k, v in r["errors"].items()}, r["errors"]["console"][:2])
        print(" scroll:", r["scroll"])


if __name__ == "__main__":
    main()

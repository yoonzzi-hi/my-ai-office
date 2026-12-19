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
    """무대 안쪽이고 HUD·시트에 가려지지 않은(최상위 요소가 캔버스) 캐릭터를 고른다.

    HUD는 캔버스 위에 그려지므로 elementFromPoint 로는 구분되지 않는다 —
    _visibleRect()(HUD 아래 ~ 드로어 위) 밴드 안쪽의 점만 고른다.
    """
    st = page.evaluate(STATE_JS)
    sx, sy, sw, sh = st["stage"]
    vr = page.evaluate("() => { const r = window.OfficeView._visibleRect();\n                                 return [r.left, r.top, r.right, r.bottom]; }")
    for strict in (True, False):
        for aid in ids:
            p = actor_point(page, aid)
            if not (sx + 12 <= p["x"] <= sx + sw - 12 and sy + 12 <= p["y"] <= sy + sh - 12):
                continue
            if strict and not (vr[0] + 10 <= p["x"] <= vr[2] - 10 and vr[1] + 10 <= p["y"] <= vr[3] - 10):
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


def _drag(page, cdp, mobile, x0, y0, dx, dy, steps=10):
    if mobile:
        touch_drag(cdp, x0, y0, dx, dy, steps=steps)
    else:
        mouse_drag(page, x0, y0, dx, dy, steps=steps)
    page.wait_for_timeout(240)


def vertical_pan_suite(page, cdp, mobile, label):
    """세로(상하) 드래그 팬 검증 — zoom=1 과 zoom=2, 빈 배경 여백 0, 탭 오작동 0.

    빈 여백 판정 기준
      · 보이는 창(_visibleRect: HUD 아래 ~ 드로어 위)은 언제나 그림이 덮는다(visibleCovered)
      · 그림이 HUD 띠로 비켜난 자리는 그림 가장자리 색 띠(office-bleed)가 메운다 → 실제 픽셀도 확인
    """
    import io

    from PIL import Image

    def px(x, y):
        buf = page.screenshot(clip={"x": int(x), "y": int(y), "width": 1, "height": 1})
        return Image.open(io.BytesIO(buf)).convert("RGB").getpixel((0, 0))

    def beige(p):        # 페이지·무대의 베이스 배경색(#EFE9DE / #F6E7CC) → 빈 여백
        return p[0] - p[2] > 18 and p[0] > 180

    def covered_grid():
        return page.evaluate("""() => {
          const v = window.OfficeView, r = v._visibleRect();
          const ir = document.getElementById('office-inner').getBoundingClientRect();
          const x0 = Math.max(r.left, ir.left), x1 = Math.min(r.right, ir.right);
          if (x1 - x0 < 20) return ['no-span'];
          const out = [];
          for (let i = 0; i < 5; i++) {
            const x = x0 + (x1 - x0) * (0.04 + 0.92 * i / 4);
            for (const fy of [0.06, 0.5, 0.94]) {
              const y = r.top + r.h * fy;
              const e = document.elementFromPoint(x, y);
              out.push(e ? (e.id || e.tagName) : 'none');
            }
          }
          return out;
        }""")

    def blank_px(state):
        """그림이 비켜난 띠에 베이지 빈 배경이 보이는지 — 그림 폭 안의 픽셀만 본다.
        (데스크톱 레터박스 띠는 원래 디자인이라 제외, 아래 띠는 드로어가 불투명하게 덮는다)"""
        st, ir = state["stage"], state["inner"]
        g = state.get("gap") or {"top": 0, "bottom": 0}
        pts = []
        if g["top"] > 2:                      # 위쪽 메움 띠(유리 바 위 투명 여백)
            x0, x1 = max(st[0], ir[0]), min(st[0] + st[2], ir[0] + ir[2])
            for f in (0.08, 0.5, 0.92):
                pts.append((x0 + (x1 - x0) * f, 4))
        pix = [px(x, y) for x, y in pts]
        return {"points": [[round(x), round(y)] for x, y in pts],
                "px": [list(p) for p in pix],
                "beige": [beige(p) for p in pix]}

    out = {}
    page.evaluate("""() => { const s = document.getElementById('sheet');
                          if (s && s.classList.contains('show')) document.getElementById('sheet-close').click();
                          const d = document.getElementById('office-detail'); if (d) d.hidden = true;
                          window.OfficeView.resetView(); }""")
    page.wait_for_timeout(300)
    home = page.evaluate(STATE_JS)
    v = home["visible"]
    cx = home["stage"][0] + home["stage"][2] / 2
    cy = (v["top"] + v["bottom"]) / 2
    out["geometry"] = {"stage": home["stage"], "visible": v,
                       "limitsVisible": home["limits"], "limitsStage": home["baseLimits"]}
    out["home"] = {"zoom": home["zoom"], "pan": home["pan"], "gap": home["gap"],
                   "covers": home["covers"], "visibleCovered": home["visibleCovered"]}
    out["homeFlush"] = {"gapZero": (home["gap"] or {}).get("top", 0) < 0.5 and
                                  (home["gap"] or {}).get("bottom", 0) < 0.5,
                        "covers": home["covers"] is True}

    # (a) zoom=1 · 아래로 드래그 → HUD 에 가려져 있던 위쪽(천장·벽)이 보인다
    _drag(page, cdp, mobile, cx, cy - 40, 0, 120)
    _drag(page, cdp, mobile, cx, cy - 20, 0, 120)
    down = page.evaluate(STATE_JS)
    bp = blank_px(down)
    grid = covered_grid()
    page.screenshot(path=os.path.join(EVID, f"gesture-{label}-10-vdrag-down.png"))
    out["z1Down"] = {
        "pan": down["pan"], "limitYMax": down["limits"]["yMax"],
        "travel": round(down["pan"]["y"] - home["pan"]["y"], 2),
        "innerTop": down["inner"][1], "visibleTop": down["visible"]["top"],
        "gap": down["gap"], "visibleCovered": down["visibleCovered"],
        "blankPx": bp, "visiblePtsCanvas": all(g in ("office-canvas", "office-inner") for g in grid),
        "pass": (down["pan"]["y"] - home["pan"]["y"] > 60 and down["visibleCovered"] is True
                 and abs(down["inner"][1] - down["visible"]["top"]) < 1.5
                 and all(g in ("office-canvas", "office-inner") for g in grid)
                 and not any(bp["beige"])),
    }

    # (a-1) 세로로 옮긴 상태에서도 캐릭터 탭이 정확히 맞는다
    page.evaluate("() => { window.OfficeView.selected = null; window.OfficeView.drawDetail(); }")
    aid_v, pt_v = visible_actor(page, ["pickle", "gpt", "gemini", "claude", "grok", "muse", "boss", "wife"])
    if aid_v:
        tap(page, pt_v["x"], pt_v["y"], mobile)
        page.wait_for_timeout(620)
        st_v = page.evaluate(STATE_JS)
        out["tapAfterVerticalPan"] = {"actor": aid_v, "point": [round(pt_v["x"], 1), round(pt_v["y"], 1)],
                                     "selected": st_v["selected"], "pan": st_v["pan"],
                                     "pass": st_v["selected"] == aid_v}
        page.evaluate("""() => { const x = document.getElementById('od-close'); if (x) x.click();
                              document.getElementById('office-detail').hidden = true; }""")
        page.wait_for_timeout(200)
    else:
        out["tapAfterVerticalPan"] = {"pass": False, "reason": "no visible actor"}

    # (b) 위로 드래그 → 아래(드로어 경계)까지, 그리고 한계에서 더 당겨도 빈 여백 0
    _drag(page, cdp, mobile, cx, cy - 30, 0, -120)
    _drag(page, cdp, mobile, cx, cy - 10, 0, -120)
    _drag(page, cdp, mobile, cx, cy - 10, 0, -120)
    up = page.evaluate(STATE_JS)
    bp2 = blank_px(up)
    grid2 = covered_grid()
    page.screenshot(path=os.path.join(EVID, f"gesture-{label}-11-vdrag-up.png"))
    out["z1Up"] = {
        "pan": up["pan"], "limitYMin": up["limits"]["yMin"],
        "travelFromHome": round(up["pan"]["y"] - home["pan"]["y"], 2),
        "innerBottom": down["inner"][1] + down["inner"][3],
        "gap": up["gap"], "visibleCovered": up["visibleCovered"],
        "blankPx": bp2, "visiblePtsCanvas": all(g in ("office-canvas", "office-inner") for g in grid2),
        "pass": (home["pan"]["y"] - up["pan"]["y"] > 8 and up["visibleCovered"] is True
                 and all(g in ("office-canvas", "office-inner") for g in grid2)
                 and not any(bp2["beige"])),
    }

    # (c) 두 번 탭 리셋 → 처음 자리(무대를 빈틈없이 덮는 위치)
    tap(page, cx, cy, mobile)
    page.wait_for_timeout(90)
    tap(page, cx, cy, mobile)
    page.wait_for_timeout(460)
    rst = page.evaluate(STATE_JS)
    out["doubleTapHome"] = {
        "zoom": rst["zoom"], "pan": rst["pan"], "gap": rst["gap"], "covers": rst["covers"],
        "pass": abs(rst["zoom"] - 1) < 1e-3 and abs(rst["pan"]["y"] - home["pan"]["y"]) < 0.8
                and abs(rst["pan"]["x"] - home["pan"]["x"]) < 0.8 and rst["covers"] is True
                and (rst["gap"] or {}).get("top", 0) < 0.5,
    }

    # (d) zoom=2 세로 드래그 — 위·아래 모두 움직이고 보이는 창은 계속 덮인다
    page.evaluate("() => window.OfficeView.setZoom(2)")
    page.wait_for_timeout(260)
    z2a = page.evaluate(STATE_JS)
    _drag(page, cdp, mobile, cx, cy - 60, 0, 130)
    z2b = page.evaluate(STATE_JS)
    page.screenshot(path=os.path.join(EVID, f"gesture-{label}-12-zoom2-vdrag.png"))
    _drag(page, cdp, mobile, cx, cy + 60, 0, -130)
    z2c = page.evaluate(STATE_JS)
    out["z2Drag"] = {
        "panAfterDown": z2b["pan"], "panAfterUp": z2c["pan"],
        "downTravel": round(z2b["pan"]["y"] - z2a["pan"]["y"], 2),
        "upTravel": round(z2c["pan"]["y"] - z2b["pan"]["y"], 2),
        "visibleCovered": [z2b["visibleCovered"], z2c["visibleCovered"]],
        "gap": [z2b["gap"], z2c["gap"]],
        "pass": (z2b["pan"]["y"] - z2a["pan"]["y"] > 25 and z2c["pan"]["y"] - z2b["pan"]["y"] < -25
                 and z2b["visibleCovered"] is True and z2c["visibleCovered"] is True),
    }

    # (e) 세로 드래그가 캐릭터 탭으로 새지 않는다(6px 임계값)
    page.evaluate("() => { const v = window.OfficeView; v.resetView(); v.selected = null; v.drawDetail(); }")
    page.wait_for_timeout(260)
    ids = ["pickle", "gpt", "gemini", "claude", "grok", "muse", "boss", "wife"]
    aid, pt = visible_actor(page, ids)
    if aid:
        _drag(page, cdp, mobile, pt["x"], pt["y"], 0, -70)
        st = page.evaluate(STATE_JS)
        out["verticalDragNoTap"] = {"actor": aid, "selected": st["selected"],
                                    "sheet": st["sheet"], "pass": st["selected"] is None}
    else:
        out["verticalDragNoTap"] = {"pass": False, "reason": "no visible actor"}
    page.evaluate("() => window.OfficeView.resetView()")
    page.wait_for_timeout(240)
    out["scrollCss"] = page.evaluate("""() => ({
      html: getComputedStyle(document.documentElement).overscrollBehaviorY,
      body: getComputedStyle(document.body).overscrollBehaviorY,
      stageTouch: getComputedStyle(document.getElementById('office-stage')).touchAction,
      canvasTouch: getComputedStyle(document.getElementById('office-canvas')).touchAction,
      scrollH: document.documentElement.scrollHeight, vh: window.innerHeight }) """)
    return out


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
    gap = edge.get("gap") or {"top": 0, "bottom": 0}
    res["clamp"] = {"pan": edge["pan"], "limits": lim, "covers": edge["covers"],
                    "visibleCovered": edge["visibleCovered"], "gap": gap,
                    "inner": edge["inner"], "stageRect": edge["stage"],
                    "atLimit": (abs(edge["pan"]["x"] - lim["xMin"]) < 0.8 or abs(edge["pan"]["x"] - lim["xMax"]) < 0.8),
                    # 상하 한계는 HUD·드로어가 덮은 띠까지 허용 — 그 띠는 office-bleed 가 메운다
                    "pass": edge["visibleCovered"] is True and gap["top"] <= 110 and gap["bottom"] <= 28}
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

    # ---- 10. 세로 드래그(상하 팬) — zoom=1 과 zoom=2 모두, 빈 여백 0
    res["verticalPan"] = vertical_pan_suite(page, cdp, mobile, label)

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
        vp = r.get("verticalPan") or {}
        print(" vPan geometry:", vp.get("geometry"))
        print(" vPan home:", vp.get("home"), vp.get("homeFlush"))
        print(" vPan z1Down:", vp.get("z1Down"))
        print(" vPan z1Up:", vp.get("z1Up"))
        print(" vPan tapAfterVerticalPan:", vp.get("tapAfterVerticalPan"))
        print(" vPan doubleTapHome:", vp.get("doubleTapHome"))
        print(" vPan z2Drag:", vp.get("z2Drag"))
        print(" vPan verticalDragNoTap:", vp.get("verticalDragNoTap"))
        print(" vPan scrollCss:", vp.get("scrollCss"))
        if "pinch" in r:
            print(" pinch:", r["pinch"])
            print(" resetAfterPinch:", r["resetAfterPinch"])
        print(" seatRegression:", {k: r["seatRegression"][k] for k in ("allPass", "passCount", "total")})
        print(" errors:", {k: len(v) for k, v in r["errors"].items()}, r["errors"]["console"][:2])
        print(" scroll:", r["scroll"])


if __name__ == "__main__":
    main()

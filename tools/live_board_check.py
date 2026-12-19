#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — 라이브(GitHub Pages) 업무 보드 내리기 + 빌드 확인.

데스크톱 1280×1000 · 모바일 390×844 DPR2 (headless Chromium, 새 컨텍스트)
  - 라이브 빌드(manifest / sw.js) = 기대 빌드
  - 8인 착석 · 콘솔/페이지/요청 오류 0
  - 업무 보드 기본 → 핸들 탭으로 접힘(얇은 요약 바·가시 영역 중앙 정렬·무대 확대) → 팬 → 펼침 복귀
  - 스크린샷: qa/evidence/board-live-{label}-{default,collapsed,collapsed-pan}.png
  - 결과: qa/evidence/board-live-check.json
"""
import json
import os
import sys
import time

os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/.chromium-libs/usr/lib/x86_64-linux-gnu")
from playwright.sync_api import sync_playwright  # noqa: E402

URL = "https://yoonzzi-hi.github.io/my-ai-office/?live=%d" % int(time.time())
EVID = "/workspace/work/v90/repo/qa/evidence"
EXPECT_BUILD = os.environ.get("EXPECT_BUILD", "6bfc94a075")

GEOM = r"""() => {
  const q = (s) => document.querySelector(s);
  const R = (el) => { if (!el) return null; const r = el.getBoundingClientRect();
    return { x:+r.x.toFixed(1), y:+r.y.toFixed(1), w:+r.width.toFixed(1), h:+r.height.toFixed(1),
             top:+r.top.toFixed(1), bottom:+r.bottom.toFixed(1), left:+r.left.toFixed(1), right:+r.right.toFixed(1) }; };
  const v = window.OfficeView;
  const inner = q('#office-inner'), cv = q('#office-canvas'), drawer = q('#board-drawer');
  const ir = R(inner), cr = R(cv), st = v ? v.zoomState() : null;
  return {
    stage: R(q('#office-stage')), drawer: R(drawer), inner: ir, canvasCss: cr,
    innerRatio: ir ? +(ir.w / ir.h).toFixed(4) : null,
    cssScaleX: +(cr.w / cv.width).toFixed(5), cssScaleY: +(cr.h / cv.height).toFixed(5),
    isMin: drawer.classList.contains('is-min'),
    bodyHidden: getComputedStyle(q('#board-body')).display === 'none',
    miniVisible: getComputedStyle(q('#board-mini')).display !== 'none',
    miniText: q('#board-mini').textContent.trim(), countText: q('#list-count').textContent,
    toggleExpanded: q('#board-toggle').getAttribute('aria-expanded'),
    zoomState: st,
    visibleRect: v ? v._visibleRect() : null,
    centered: (st && v) ? (() => { const r = q('#office-inner').getBoundingClientRect(); const vr = v._visibleRect();
      return { dx: +(((r.left + r.right) / 2) - ((vr.left + vr.right) / 2)).toFixed(2),
               dy: +(((r.top + r.bottom) / 2) - ((vr.top + vr.bottom) / 2)).toFixed(2) }; })() : null,
    seated: v ? Object.values(v.seatCtl.actors).filter(a => a.mode === 'seated').length : 0,
  };
}"""


def run(p, label, vp, dpr=1, mobile=False):
    b = p.chromium.launch(args=["--no-sandbox"])
    ctx = b.new_context(viewport=vp, device_scale_factor=dpr, is_mobile=mobile, has_touch=mobile)
    pg = ctx.new_page()
    logs = {"console": [], "pageerror": [], "requestfailed": []}
    pg.on("console", lambda m: logs["console"].append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: logs["pageerror"].append(str(e)))
    pg.on("requestfailed", lambda r: logs["requestfailed"].append(r.url))
    pg.goto(URL, wait_until="load")
    pg.wait_for_function("() => window.__V9__ && window.__V9__.ready === true", timeout=45000)
    info = pg.evaluate("""async () => {
      const man = await fetch('data/v9/cache-manifest.json', {cache:'no-store'}).then(r => r.json());
      const swr = await fetch('sw.js', {cache:'no-store'}).then(r => r.text());
      const build = (swr.match(/const BUILD = '([0-9a-f]+)'/) || [])[1];
      return { map: window.OfficeView.world.map.mapVersion, validation: window.OfficeView.world.validation.ok,
               manifestBuild: man.build, swBuild: build, files: man.files.length,
               hasDrawer: !!document.getElementById('board-drawer'), hasToggle: !!document.getElementById('board-toggle') };
    }""")
    for _ in range(60):
        if pg.evaluate("() => Object.values(window.OfficeView.seatCtl.actors).filter(a => a.mode === 'seated').length") == 8:
            break
        pg.wait_for_timeout(500)
    pg.evaluate("() => { const v = window.OfficeView; v.frozen = true; v.state.ui.bubbles = {}; v.state.ui.selected = null; v.renderer.draw(v.state); }")
    pg.wait_for_timeout(250)
    out = {"label": label, "viewport": vp, "dpr": dpr, "info": info}
    out["default"] = pg.evaluate(GEOM)
    pg.screenshot(path=os.path.join(EVID, f"board-live-{label}-default.png"))

    hc = pg.evaluate("() => { const r = document.querySelector('#board-handle').getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; }")
    pg.mouse.click(hc["x"], hc["y"])
    pg.wait_for_timeout(750)
    out["collapsed"] = pg.evaluate(GEOM)
    pg.evaluate("() => { const v = window.OfficeView; v.state.ui.bubbles = {}; v.renderer.draw(v.state); }")
    pg.wait_for_timeout(180)
    pg.screenshot(path=os.path.join(EVID, f"board-live-{label}-collapsed.png"))

    sc = pg.evaluate("() => { const vr = window.OfficeView._visibleRect(); return { x: (vr.left + vr.right) / 2, y: (vr.top + vr.bottom) / 2 }; }")
    pg.mouse.move(sc["x"], sc["y"]); pg.mouse.down(); pg.mouse.move(sc["x"] - 90, sc["y"], steps=8); pg.mouse.up()
    pg.wait_for_timeout(250)
    out["collapsedPan"] = pg.evaluate(GEOM)
    pg.screenshot(path=os.path.join(EVID, f"board-live-{label}-collapsed-pan.png"))

    pg.click("#board-toggle")
    pg.wait_for_timeout(750)
    out["expanded"] = pg.evaluate(GEOM)
    out["errors"] = {k: v[:3] for k, v in logs.items()}
    out["errorCount"] = {k: len(v) for k, v in logs.items()}
    b.close()
    return out


def main():
    with sync_playwright() as p:
        res = {"url": URL, "expectBuild": EXPECT_BUILD, "checkedAt": time.strftime("%Y-%m-%d %H:%M:%S")}
        res["desktop"] = run(p, "desktop", {"width": 1280, "height": 1000})
        res["mobile"] = run(p, "mobile", {"width": 390, "height": 844}, dpr=2, mobile=True)
    checks = {}
    for nm in ("desktop", "mobile"):
        r = res[nm]
        d, c, e = r["default"], r["collapsed"], r["expanded"]
        checks[f"{nm}_build"] = (r["info"]["manifestBuild"] == EXPECT_BUILD and r["info"]["swBuild"] == EXPECT_BUILD)
        checks[f"{nm}_uiPresent"] = (r["info"]["hasDrawer"] and r["info"]["hasToggle"] and r["info"]["validation"])
        checks[f"{nm}_seated8"] = (d["seated"] == 8)
        checks[f"{nm}_default"] = (d["zoomState"]["covers"] is True and d["zoomState"]["visibleCovered"] is True and not d["isMin"])
        checks[f"{nm}_collapsed"] = (c["isMin"] and c["bodyHidden"] and c["miniVisible"] and c["drawer"]["h"] <= 64
                                     and c["zoomState"]["visibleCovered"] is True
                                     and abs(c["centered"]["dx"]) <= 1.5 and abs(c["centered"]["dy"]) <= 1.5
                                     and c["stage"]["h"] > d["stage"]["h"] * 1.5)
        checks[f"{nm}_pan"] = (abs(r["collapsedPan"]["zoomState"]["pan"]["x"]) > 20 and r["collapsedPan"]["zoomState"]["visibleCovered"] is True)
        checks[f"{nm}_expanded"] = (not e["isMin"] and abs(e["stage"]["h"] - d["stage"]["h"]) < 0.5
                                    and abs(e["inner"]["h"] - d["inner"]["h"]) < 0.5 and e["zoomState"]["covers"] is True)
        checks[f"{nm}_uniformScale"] = (abs(d["cssScaleX"] / d["cssScaleY"] - 1) < 0.005 and abs(c["cssScaleX"] / c["cssScaleY"] - 1) < 0.005)
        checks[f"{nm}_errors"] = all(v == 0 for v in r["errorCount"].values())
    res["checks"] = checks
    res["allPass"] = all(checks.values())
    with open(os.path.join(EVID, "board-live-check.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print(json.dumps({"checks": checks, "allPass": res["allPass"]}, ensure_ascii=False, indent=1))
    for nm in ("desktop", "mobile"):
        r = res[nm]
        print(nm, "build", r["info"]["manifestBuild"], r["info"]["swBuild"], "files", r["info"]["files"])
        for k in ("default", "collapsed", "collapsedPan", "expanded"):
            g = r[k]
            print("  ", k, "stage", g["stage"]["h"], "drawer", g["drawer"]["h"], "inner", g["inner"]["w"], g["inner"]["h"],
                  "scale", g["cssScaleX"], g["cssScaleY"], "vis", g["visibleRect"]["h"], "pan", g["zoomState"]["pan"],
                  "centered", g["centered"], "vcov", g["zoomState"]["visibleCovered"], "min", g["isMin"], "mini", g["miniText"], g["countText"])
        print("   errors", r["errorCount"], r["errors"])
    if not res["allPass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

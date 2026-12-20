#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — 업무 보드 내리기(접기/펼치기) 기능 자동검증.

검증 (데스크톱 1280×1000 · 모바일 390×844 DPR2)
  A. 기본 상태: 8인 착석 · 무대/드로어/가시 영역 · 캔버스 3:2 비대칭 스케일 없음
  B. 핸들 탭 → 접힘: 요약 바(제목·오늘 N건·진행률)만 남고 무대가 커짐 ·
     그림이 가시 영역을 빈틈없이 덮고(visibleCovered) 가시 영역 중앙에 앉음 ·
     팬 한계가 넓어져 캔버스 좌우 끝까지 팬 가능
  C. 다시 탭/화살표 버튼 → 기본 복귀(치수·정렬 동일)
  D. 핸들 위아래 스와이프(드래그) → 접힘/펼침
  E. 접힌 상태에서 팬·줌·더블탭 리셋 · 기존 기능(필터·담당 팝오버·⋯ 시트·탭 전환) 유지
  F. 업무가 있을 때 요약 바의 '오늘 N건 · 진행률' 갱신
  G. 콘솔/페이지/요청 오류 0
스크린샷: qa/evidence/board-{label}-{default,collapsed,collapsed-pan}.png
결과: qa/evidence/board-min-test-results.json
"""
import json
import os
import subprocess
import sys
import time

os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/.chromium-libs/usr/lib/x86_64-linux-gnu")
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QA = "/workspace/work/v90/qa"
EVID = os.path.join(ROOT, "qa/evidence")
PORT = 8193
BASE = f"http://127.0.0.1:{PORT}"

GEOM = r"""() => {
  const q = (s) => document.querySelector(s);
  const R = (el) => { if (!el) return null; const r = el.getBoundingClientRect();
    return { x:+r.x.toFixed(1), y:+r.y.toFixed(1), w:+r.width.toFixed(1), h:+r.height.toFixed(1),
             top:+r.top.toFixed(1), bottom:+r.bottom.toFixed(1), left:+r.left.toFixed(1), right:+r.right.toFixed(1) }; };
  const v = window.OfficeView;
  const inner = q('#office-inner'), cv = q('#office-canvas'), drawer = q('#board-drawer');
  const ir = R(inner), cr = R(cv);
  const st = v ? v.zoomState() : null;
  return {
    stage: R(q('#office-stage')), office: R(q('#office')), drawer: R(drawer), topbar: R(q('#topbar')),
    inner: ir, canvasCss: cr, canvasAttr: { w: cv.width, h: cv.height },
    innerRatio: ir ? +(ir.w / ir.h).toFixed(4) : null,
    canvasCssRatio: cr ? +(cr.w / cr.h).toFixed(4) : null,
    cssScaleX: +(cr.w / cv.width).toFixed(5), cssScaleY: +(cr.h / cv.height).toFixed(5),
    isMin: drawer.classList.contains('is-min'),
    dashMin: q('#panel-dash').classList.contains('is-board-min'),
    bodyMin: document.body.classList.contains('board-min'),
    bodyHidden: getComputedStyle(q('#board-body')).display === 'none',
    toggleExpanded: q('#board-toggle').getAttribute('aria-expanded'),
    miniVisible: getComputedStyle(q('#board-mini')).display !== 'none',
    countText: q('#list-count').textContent, miniText: q('#board-mini').textContent.trim(),
    zoomState: st, visibleRect: v ? v._visibleRect() : null,
    contentBox: (st && st.content && ir) ? { l: +(ir.x + st.content.left / 1200 * ir.w).toFixed(1), r: +(ir.x + st.content.right / 1200 * ir.w).toFixed(1),
                                             t: +(ir.y + st.content.top / 800 * ir.h).toFixed(1), b: +(ir.y + st.content.bottom / 800 * ir.h).toFixed(1) } : null,
    homeFitsVisible: (() => {
      if (!st || !v || !ir) return false;
      if (st.mode !== 'home' || st.zoom !== 1 || st.moved) return false;
      const vr = v._visibleRect(); if (!vr || !st.content) return false;
      const cx0 = ir.x + st.content.left / 1200 * ir.w, cx1 = ir.x + st.content.right / 1200 * ir.w;
      const cy0 = ir.y + st.content.top / 800 * ir.h, cy1 = ir.y + st.content.bottom / 800 * ir.h;
      const e = 1.5;
      return cx0 >= vr.left - e && cx1 <= vr.right + e && cy0 >= vr.top - e && cy1 <= vr.bottom + e;
    })(),
    centered: (st && v) ? (() => { const r = q('#office-inner').getBoundingClientRect();
      const vr = v._visibleRect(); if (!vr) return null;
      return { dx: +(((r.left + r.right) / 2) - ((vr.left + vr.right) / 2)).toFixed(2),
               dy: +(((r.top + r.bottom) / 2) - ((vr.top + vr.bottom) / 2)).toFixed(2) }; })() : null,
    seated: v ? Object.values(v.seatCtl.actors).filter(a => a.mode === 'seated').length : 0,
  };
}"""

TASKS = [
    {"id": "UP-2612191", "title": "12월 조합원 안내문 초안", "field": "축협", "ai": "피클", "status": "진행중",
     "priority": "높음(오늘)", "dueDate": "2026-12-19", "mode": "비용 절약", "registeredAt": "2026-12-19 09:10"},
    {"id": "UP-2612192", "title": "숏츠 9단계 대본 검토", "field": "숏츠", "ai": "클로드", "status": "검토필요",
     "priority": "보통(이번 주)", "dueDate": "2026-12-20", "mode": "정밀 검토", "registeredAt": "2026-12-19 10:20"},
    {"id": "UP-2612193", "title": "주간 회의록 정리", "field": "축협", "ai": "제미나이", "status": "완료",
     "priority": "보통(이번 주)", "dueDate": "2026-12-19", "doneAt": "2026-12-19 14:02", "registeredAt": "2026-12-19 13:40"},
]

HELPERS = r"""
window.__bm = {
  center(sel) { const r = document.querySelector(sel).getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; },
  handleCenter() { return window.__bm.center('#board-handle'); },
  stageCenter() { const v = window.OfficeView; const vr = v._visibleRect(); return { x: (vr.left + vr.right) / 2, y: (vr.top + vr.bottom) / 2 }; }
};
"""


def shot(pg, name):
    os.makedirs(EVID, exist_ok=True)
    p = os.path.join(EVID, name)
    pg.screenshot(path=p)
    return "qa/evidence/" + name


def drag(pg, x0, y0, x1, y1, steps=10):
    pg.mouse.move(x0, y0)
    pg.mouse.down()
    pg.mouse.move(x1, y1, steps=steps)
    pg.mouse.up()


def run_session(p, label, vp, dpr=1, mobile=False):
    b = p.chromium.launch(args=["--no-sandbox"])
    ctx = b.new_context(viewport=vp, device_scale_factor=dpr, is_mobile=mobile, has_touch=mobile)
    pg = ctx.new_page()
    logs = {"console": [], "pageerror": [], "requestfailed": []}
    pg.on("console", lambda m: logs["console"].append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: logs["pageerror"].append(str(e)))
    pg.on("requestfailed", lambda r: logs["requestfailed"].append(r.url))
    pg.goto(BASE + "/index.html", wait_until="load")
    pg.wait_for_function("() => window.__V9__ && window.__V9__.ready === true", timeout=45000)
    pg.evaluate(HELPERS)
    # 8인 자동 착석 완료까지 대기
    for _ in range(60):
        if pg.evaluate("() => Object.values(window.OfficeView.seatCtl.actors).filter(a => a.mode === 'seated').length") == 8:
            break
        pg.wait_for_timeout(500)
    pg.evaluate("() => { const v = window.OfficeView; v.frozen = true; v.state.ui.bubbles = {}; v.state.ui.selected = null; v.renderer.draw(v.state); }")
    pg.wait_for_timeout(250)
    out = {"label": label, "viewport": vp, "dpr": dpr}

    # A. 기본 상태
    out["default"] = pg.evaluate(GEOM)
    out["shotDefault"] = shot(pg, f"board-{label}-default.png")

    # F. 업무 주입 → 요약 바 갱신 (기본 상태에서 먼저 확인)
    sim = pg.evaluate("(t) => window.MYAIOFFICE_V9.simulate(t)", TASKS)
    pg.wait_for_timeout(250)
    out["withTasksDefault"] = pg.evaluate(GEOM)
    out["sim"] = sim

    # 담당 팝오버 열어 둔 채로 접기
    pg.click("#assign-btn")
    pg.wait_for_timeout(150)
    out["popOpen"] = pg.evaluate("() => !document.getElementById('assign-pop').hidden")

    # B. 핸들 탭 → 접힘
    hc = pg.evaluate("() => window.__bm.handleCenter()")
    pg.mouse.click(hc["x"], hc["y"])
    pg.wait_for_timeout(700)
    out["collapsed"] = pg.evaluate(GEOM)
    out["popAfterCollapse"] = pg.evaluate("() => !document.getElementById('assign-pop').hidden")
    pg.evaluate("() => { const v = window.OfficeView; v.state.ui.bubbles = {}; v.renderer.draw(v.state); }")
    pg.wait_for_timeout(150)
    out["shotCollapsed"] = shot(pg, f"board-{label}-collapsed.png")

    # E1. 접힌 상태에서 팬 (드래그)
    sc = pg.evaluate("() => window.__bm.stageCenter()")
    drag(pg, sc["x"], sc["y"], sc["x"] - 90, sc["y"], steps=8)
    pg.wait_for_timeout(250)
    out["collapsedPan"] = pg.evaluate(GEOM)
    out["shotCollapsedPan"] = shot(pg, f"board-{label}-collapsed-pan.png")
    # 팬 한계 양 끝까지
    out["panReach"] = pg.evaluate("""() => {
      const v = window.OfficeView; v.resetView();
      const a = v.panBy(-9999, 0); const left = v.zoomState();
      const b = v.panBy(9999, 0); const right = v.zoomState();
      v.resetView();
      return { left: left.pan, right: right.pan, limits: left.limits };
    }""")

    # E2. 접힌 상태에서 줌(1.8)·팬·더블탭 리셋
    out["collapsedZoom"] = pg.evaluate("""() => {
      const v = window.OfficeView; v.resetView();
      const z = v.setZoom(1.8); const p = v.panBy(30, 20); const st = v.zoomState();
      return { zoom: st.zoom, pan: st.pan, visibleCovered: st.visibleCovered, covers: st.covers };
    }""")
    sc = pg.evaluate("() => window.__bm.stageCenter()")
    pg.mouse.click(sc["x"], sc["y"])
    pg.wait_for_timeout(80)
    pg.mouse.click(sc["x"], sc["y"])
    pg.wait_for_timeout(450)
    out["collapsedDoubleTapReset"] = pg.evaluate("() => { const s = window.OfficeView.zoomState(); return { zoom: s.zoom, pan: s.pan, moved: s.moved, visibleCovered: s.visibleCovered, mode: s.mode }; }")

    # C. 화살표 버튼 → 기본 복귀
    pg.click("#board-toggle")
    pg.wait_for_timeout(700)
    out["expanded"] = pg.evaluate(GEOM)

    # D. 핸들 스와이프 (아래로 → 접힘, 위로 → 펼침)
    hc = pg.evaluate("() => window.__bm.handleCenter()")
    drag(pg, hc["x"], hc["y"], hc["x"], hc["y"] + 90, steps=10)
    pg.wait_for_timeout(700)
    out["swipeDown"] = pg.evaluate(GEOM)
    hc = pg.evaluate("() => window.__bm.handleCenter()")
    drag(pg, hc["x"], hc["y"], hc["x"], hc["y"] - 90, steps=10)
    pg.wait_for_timeout(700)
    out["swipeUp"] = pg.evaluate(GEOM)

    # E3. 기존 기능: 필터 · 탭 전환 · ⋯ 시트
    pg.click(".filters .f[data-filter='진행']")
    pg.wait_for_timeout(200)
    out["filterRun"] = pg.evaluate("() => ({ pressed: document.querySelector(\".filters .f[data-filter='진행']\").getAttribute('aria-pressed'), count: document.getElementById('list-count').textContent, rows: document.querySelectorAll('#task-list .task').length })")
    pg.click(".filters .f[data-filter='전체']")
    pg.click("#tabbtn-order")
    pg.wait_for_timeout(200)
    dashHidden = pg.evaluate("() => document.getElementById('panel-dash').hidden")
    out["tabDebug"] = pg.evaluate("() => { const r = document.getElementById('tabbtn-order').getBoundingClientRect(); const el = document.elementFromPoint(r.x + r.width/2, r.y + r.height/2); return { dashHidden: document.getElementById('panel-dash').hidden, orderHidden: document.getElementById('panel-order').hidden, sel: document.getElementById('tabbtn-order').getAttribute('aria-selected'), at: el ? (el.id || el.className || el.tagName) : null, rect: [r.x, r.y, r.width, r.height], scrollY: window.scrollY }; }")
    pg.click("#tabbtn-dash")
    pg.wait_for_timeout(500)
    out["tabRoundTrip"] = {"orderShown": bool(dashHidden), "back": pg.evaluate(GEOM)}
    pg.click("#more-btn")
    pg.wait_for_timeout(350)
    out["sheetOpen"] = pg.evaluate("() => document.getElementById('sheet').classList.contains('show')")
    pg.click("#sheet-close")
    pg.wait_for_timeout(300)

    # 접힌 상태에서 탭 전환 후 복귀 (레이아웃 재계산)
    hc = pg.evaluate("() => window.__bm.handleCenter()")
    pg.mouse.click(hc["x"], hc["y"])
    pg.wait_for_timeout(600)
    pg.click("#tabbtn-order")
    pg.wait_for_timeout(200)
    pg.click("#tabbtn-dash")
    pg.wait_for_timeout(600)
    out["collapsedTabBack"] = pg.evaluate(GEOM)

    # 접힌 상태에서 팬한 뒤 다시 펼치면(확대 전 zoom 1) 중앙 홈으로 재정렬된다
    sc = pg.evaluate("() => window.__bm.stageCenter()")
    drag(pg, sc["x"], sc["y"], sc["x"] - 90, sc["y"], steps=8)
    pg.wait_for_timeout(250)
    panned = pg.evaluate("() => window.OfficeView.zoomState().pan.x")
    hc = pg.evaluate("() => window.__bm.handleCenter()")
    pg.mouse.click(hc["x"], hc["y"])
    pg.wait_for_timeout(700)
    out["panThenExpand"] = {"pannedX": panned, "after": pg.evaluate(GEOM)}

    out["errors"] = {k: v[:5] for k, v in logs.items()}
    out["errorCount"] = {k: len(v) for k, v in logs.items()}
    b.close()
    return out


def main():
    os.makedirs(EVID, exist_ok=True)
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"],
                           cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.2)
    try:
        with sync_playwright() as p:
            desktop = run_session(p, "desktop", {"width": 1280, "height": 1000})
            mobile = run_session(p, "mobile", {"width": 390, "height": 844}, dpr=2, mobile=True)
    finally:
        srv.terminate()

    checks = {}
    for nm, r in (("desktop", desktop), ("mobile", mobile)):
        d, c, e = r["default"], r["collapsed"], r["expanded"]
        checks[f"{nm}_seated8"] = (d["seated"] == 8 and c["seated"] == 8)
        # 렌더링 비대칭 스케일 없음 (CSS px/canvas px 의 X·Y 배율 차 < 0.5%)
        for stn in ("default", "collapsed"):
            g = r[stn]
            checks[f"{nm}_{stn}_uniformScale"] = (abs(g["cssScaleX"] / g["cssScaleY"] - 1) < 0.005 and abs(g["innerRatio"] - 1.5) < 0.01)
        # (2026-12-20 3사 취합안) 카메라가 콘텐츠 fit(home) 기반으로 바뀌었다 —
        #   보드 접힘/펼침 모두에서 윤찌·은진+AI 6명(콘텐츠 박스)이 가시 영역 안에 들어와야 한다.
        checks[f"{nm}_defaultHomeFit"] = (d["zoomState"]["mode"] == "home" and d["zoomState"]["zoom"] == 1
                                          and d["homeFitsVisible"] is True and d["zoomState"]["visibleCovered"] is True)
        checks[f"{nm}_collapsedThinBar"] = (c["isMin"] and c["dashMin"] and c["bodyHidden"] and c["miniVisible"]
                                           and c["drawer"]["h"] <= 64 and c["toggleExpanded"] == "false")
        checks[f"{nm}_collapsedSummary"] = ("진행률" in c["miniText"] and "3" in c["countText"] and "1 / 3" in c["miniText"])
        checks[f"{nm}_collapsedOfficeBigger"] = (c["stage"]["h"] > d["stage"]["h"] * 1.5
                                                and c["visibleRect"]["h"] > d["visibleRect"]["h"] * 1.5)
        checks[f"{nm}_collapsedHomeFit"] = (c["zoomState"]["mode"] == "home" and c["zoomState"]["zoom"] == 1
                                            and c["homeFitsVisible"] is True)
        checks[f"{nm}_collapsedPan"] = (abs(r["collapsedPan"]["zoomState"]["pan"]["x"]) > 20
                                       and r["collapsedPan"]["zoomState"]["mode"] == "manual"
                                       and r["panReach"]["left"]["x"] < -10 and r["panReach"]["right"]["x"] > 10)
        checks[f"{nm}_collapsedZoomReset"] = (abs(r["collapsedZoom"]["zoom"] - 1.8) < 1e-6
                                             and abs(r["collapsedDoubleTapReset"]["zoom"] - 1.0) < 1e-6
                                             and r["collapsedDoubleTapReset"]["moved"] is False
                                             and r["collapsedDoubleTapReset"]["mode"] == "home")
        checks[f"{nm}_expandedRestore"] = (not e["isMin"] and not e["dashMin"] and not e["bodyHidden"]
                                          and abs(e["stage"]["h"] - d["stage"]["h"]) < 0.5
                                          and abs(e["inner"]["h"] - d["inner"]["h"]) < 0.5
                                          and e["zoomState"]["mode"] == "home" and e["homeFitsVisible"] is True
                                          and e["toggleExpanded"] == "true")
        checks[f"{nm}_swipe"] = (r["swipeDown"]["isMin"] is True and r["swipeUp"]["isMin"] is False
                                and abs(r["swipeUp"]["stage"]["h"] - d["stage"]["h"]) < 0.5)
        checks[f"{nm}_popClosedOnCollapse"] = (r["popOpen"] is True and r["popAfterCollapse"] is False)
        checks[f"{nm}_filter"] = (r["filterRun"]["pressed"] == "true" and r["filterRun"]["rows"] == 2)
        checks[f"{nm}_tabRoundTrip"] = (r["tabRoundTrip"]["orderShown"] is True
                                       and abs(r["tabRoundTrip"]["back"]["stage"]["h"] - d["stage"]["h"]) < 0.5
                                       and r["tabRoundTrip"]["back"]["homeFitsVisible"] is True)
        checks[f"{nm}_sheet"] = (r["sheetOpen"] is True)
        checks[f"{nm}_collapsedTabBack"] = (r["collapsedTabBack"]["isMin"] is True
                                            and r["collapsedTabBack"]["homeFitsVisible"] is True)
        pe = r["panThenExpand"]
        checks[f"{nm}_panThenExpandHomes"] = (abs(pe["pannedX"]) > 20 and pe["after"]["isMin"] is False
                                               and abs(pe["after"]["zoomState"]["pan"]["x"] - d["zoomState"]["pan"]["x"]) < 0.5
                                               and abs(pe["after"]["zoomState"]["pan"]["y"] - d["zoomState"]["pan"]["y"]) < 0.5
                                               and pe["after"]["homeFitsVisible"] is True)
        checks[f"{nm}_errors"] = all(v == 0 for v in r["errorCount"].values())

    result = {"generatedAt": time.strftime("%Y-%m-%d %H:%M:%S"), "desktop": desktop, "mobile": mobile,
              "checks": checks, "allPass": all(checks.values())}
    with open(os.path.join(EVID, "board-min-test-results.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print(json.dumps({"checks": checks, "allPass": result["allPass"]}, ensure_ascii=False, indent=1))
    if not result["allPass"]:
        for nm, r in (("desktop", desktop), ("mobile", mobile)):
            print("==", nm, "errors", r["errors"])
            for k in ("default", "collapsed", "expanded", "collapsedPan", "swipeDown", "swipeUp", "collapsedTabBack", "panThenExpand"):
                if k == "panThenExpand":
                    print("  panThenExpand", r[k]["pannedX"], r[k]["after"]["zoomState"]["pan"], r[k]["after"]["zoomState"]["covers"], r[k]["after"]["isMin"])
                    continue
                g = r[k]
                print(" ", k, "stage", g["stage"]["h"], "drawer", g["drawer"]["h"], "@", g["drawer"]["top"],
                      "inner", g["inner"]["w"], g["inner"]["h"], "@", g["inner"]["y"], "min", g["isMin"],
                      "zoom", g["zoomState"]["zoom"], "pan", g["zoomState"]["pan"],
                      "vcov", g["zoomState"]["visibleCovered"], "centered", g["centered"], "mini", g["miniText"], "count", g["countText"])
            print("  zoom", r["collapsedZoom"], r["collapsedDoubleTapReset"], "reach", r["panReach"])
            print("  filter", r["filterRun"], "tab", r["tabRoundTrip"]["orderShown"], r.get("tabDebug"), "sheet", r["sheetOpen"])
        raise SystemExit(1)


if __name__ == "__main__":
    main()

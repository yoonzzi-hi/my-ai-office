#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — 배포 전 다듬기 3종 검증 (headless Chromium).

1. 선택 표시 — 책상 상판을 침범하던 타원 링 제거. 기립·이동 시 바닥 링, 착석 시
   캐릭터 림/헤일로 + HUD 이름표 강조. 불투명 가구 픽셀 침범 0px.
2. 모바일 이름·배지 가독성 — 캔버스 폭 600px 미만이면 캔버스 안 pill 글씨를 숨기고
   상태 점(dot)만. 데스크톱은 이름+배지 pill 유지. 탭하면 상세 시트에서 이름·상태.
3. 상태 배지 폴백 통일 — setTasks / setStatus 모두 빈 값 -> 회색 '대기',
   미인식 문자열 -> 주황 '확인 대기'.

결과 -> qa/polish-test-results.json, 스크린샷 -> qa/evidence/polish-*.png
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
PORT = 8152
BASE = f"http://127.0.0.1:{PORT}"
URL = f"{BASE}/index.html"
CHROMIUM_LIBS = "/workspace/.chromium-libs/usr/lib/x86_64-linux-gnu"

HELPERS = r"""
window.__pol = {
  badges() {
    const v = window.OfficeView;
    const out = { tasks: {}, status: {} };
    v.frozen = true;
    const task = (status) => {
      v.setTasks([{ id: 'P-' + String(status), title: '폴백 확인', field: '축협', ai: '피클',
                    status: status, priority: '보통(이번 주)', mode: '비용 절약' }]);
      return (v.state.ui.statuses.pickle || {}).label;
    };
    const cases = [
      ['진행중', '작업중'], ['검토필요', '검토'], ['승인대기', '승인대기'], ['완료', '완료'],
      ['대기', '대기'], ['미지정', '대기'], ['취소', '취소'], ['??', '확인 대기'],
      ['', '대기'], ['   ', '대기'], [null, '대기'], [undefined, '대기'], ['오타상태', '확인 대기'],
    ];
    for (const [raw, expect] of cases) {
      const got = task(raw);
      out.tasks[String(raw)] = { got, expect, ok: got === expect };
    }
    for (const [raw, expect] of cases) {
      v.setStatus('pickle', raw);
      const got = (v.state.ui.statuses.pickle || {}).label;
      out.status[String(raw)] = { got, expect, ok: got === expect };
    }
    v.setStatus('pickle', { key: 'done', label: '완료', color: '#2F9E5B' });
    const st = v.state.ui.statuses.pickle || {};
    out.objectPass = { got: st.label, key: st.key, ok: st.key === 'done' };
    out.allOk = Object.values(out.tasks).every(x => x.ok)
      && Object.values(out.status).every(x => x.ok) && out.objectPass.ok;
    v.setTasks([]);
    return out;
  },
  hud() {
    const r = window.OfficeView.renderer;
    const boxes = r.lastHudBoxes || [];
    return {
      compact: !!r.lastHudCompact,
      boxes: boxes.length,
      maxW: boxes.reduce((m, b) => Math.max(m, b.w), 0),
      maxH: boxes.reduce((m, b) => Math.max(m, b.h), 0),
      outside: boxes.filter(b => b.x < 0 || b.y < 0 || b.x + b.w > 1200 || b.y + b.h > 800).length,
      overlap: boxes.reduce((n, a, i) => n + boxes.slice(i + 1).filter(b =>
        !(a.x + a.w <= b.x || b.x + b.w <= a.x || a.y + a.h <= b.y || b.y + b.h <= a.y)).length, 0),
    };
  },
  selectionCheck(actorId) {
    const v = window.OfficeView, cv = document.getElementById('office-canvas');
    const cx = cv.getContext('2d', { willReadFrequently: true });
    const prev = v.state.ui.selected;
    v.frozen = true;
    v.state.ui.selected = null; v.renderer.draw(v.state);
    const A = cx.getImageData(0, 0, cv.width, cv.height).data;
    const built = v.renderer.lastBuild;
    const idx = built.orderIndex.get('actor:' + actorId);
    const rects = built.units.filter(u => u.kind === 'part' && built.orderIndex.get(u.id) > idx)
      .map(u => ({ id: u.id, x: u.screen.x, y: u.screen.y, w: u.screen.w, h: u.screen.h }));
    const occ = v.renderer.renderLayerCanvas(v.state, u => u.kind === 'part' && built.orderIndex.get(u.id) > idx);
    const O = occ.getContext('2d', { willReadFrequently: true }).getImageData(0, 0, cv.width, cv.height).data;
    v.state.ui.selected = actorId; v.renderer.draw(v.state);
    const B = cx.getImageData(0, 0, cv.width, cv.height).data;
    const E = 8;
    const d = (i) => Math.abs(A[i] - B[i]) + Math.abs(A[i + 1] - B[i + 1]) + Math.abs(A[i + 2] - B[i + 2]);
    let changedOpaque = 0, opaqueFront = 0, changedFront = 0;
    for (const r of rects) {
      const x0 = Math.max(0, Math.floor(r.x + E)), x1 = Math.min(cv.width, Math.ceil(r.x + r.w - E));
      const y0 = Math.max(0, Math.floor(r.y + E)), y1 = Math.min(cv.height, Math.ceil(r.y + r.h - E));
      for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) {
        const i = (y * cv.width + x) * 4;
        if (O[i + 3] >= 250) { opaqueFront++; if (d(i) > 6) changedOpaque++; }
        if (d(i) > 6) changedFront++;
      }
    }
    let mark = 0;
    for (let i = 0; i < A.length; i += 4) if (d(i) > 6) mark++;
    const info = v.renderer.lastSelectionInfo;
    v.state.ui.selected = prev; v.renderer.draw(v.state);
    return { actorId, parts: rects.length, opaqueFront, changedOpaque, changedFront, markPixels: mark,
      seated: info && info.seated, ring: info && info.ring, box: info && info.box,
      pass: changedOpaque === 0 && rects.length > 0 && mark > 0 };
  },
  select(actorId) {
    const v = window.OfficeView;
    v.frozen = true;
    v.state.ui.selected = actorId;
    v.renderer.draw(v.state);
    return v.renderer.lastSelectionInfo;
  },
  clear() {
    const v = window.OfficeView;
    v.state.ui.selected = null;
    v.renderer.draw(v.state);
    return v.renderer.lastSelectionInfo;
  },
  standAll() { const v = window.OfficeView; v.frozen = false; return v.standAll(); },
  tapActor(actorId) {
    const v = window.OfficeView, cv = document.getElementById('office-canvas');
    const u = (v.renderer.lastBuild || {}).byId.get('actor:' + actorId);
    const r = cv.getBoundingClientRect();
    const sx = r.width / 1200, sy = r.height / 800;
    return { x: r.left + (u.screen.x + u.screen.w / 2) * sx,
             y: r.top + (u.screen.y + u.screen.h * 0.55) * sy, cssW: r.width };
  },
  detail() {
    const box = document.getElementById('office-detail');
    return { hidden: box.hidden, text: (box.innerText || '').replace(/\n+/g, ' | ').slice(0, 160) };
  },
};
"""


def wait_port(port, timeout=20):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with socket.create_connection(("127.0.0.1", port), 0.3):
                return True
        except OSError:
            time.sleep(0.1)
    return False


def canvas_shot(page, name):
    path = os.path.join(EVID, name)
    page.evaluate("() => { const v = window.OfficeView; v.frozen = true; v.renderer.draw(v.state); }")
    page.wait_for_timeout(150)
    page.locator("#office-canvas").screenshot(path=path)
    return {"path": os.path.relpath(path, ROOT), "bytes": os.path.getsize(path)}


def run_context(browser, label, viewport, dpr, mobile):
    ctx = browser.new_context(viewport=viewport, device_scale_factor=dpr, is_mobile=mobile, has_touch=mobile)
    page = ctx.new_page()
    console = []
    page.on("console", lambda m: console.append({"type": m.type, "text": m.text[:200]}) if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda e: console.append({"type": "pageerror", "text": str(e)[:200]}))
    page.goto(URL, wait_until="load")
    page.wait_for_function("window.__V9__ && window.__V9__.ready === true", timeout=30000)
    page.evaluate(HELPERS)
    page.wait_for_timeout(4500)
    out = {"label": label, "viewport": viewport}

    # 3) badge fallback on both paths
    out["badges"] = page.evaluate("() => window.__pol.badges()")
    page.wait_for_timeout(200)

    # 2) HUD mode + geometry
    page.evaluate("""() => { const v = window.OfficeView; v.frozen = true;
        v.state.ui.statuses.gpt = {key:'working', label:'작업중', color:'#3B7DD8'};
        v.renderer.draw(v.state); }""")
    out["hud"] = page.evaluate("() => window.__pol.hud()")
    out["canvas"] = page.evaluate("() => { const r = document.getElementById('office-canvas').getBoundingClientRect(); return {w: +r.width.toFixed(1), h: +r.height.toFixed(1)}; }")

    # 1) selection mark while seated
    out["selection"] = {}
    for aid in ("gpt", "boss", "muse"):
        out["selection"][aid] = page.evaluate("(a) => window.__pol.selectionCheck(a)", aid)

    # 1b) standing selection: the floor ring must exist where the floor is visible
    page.evaluate("() => window.__pol.standAll()")
    page.wait_for_timeout(3200)
    info = page.evaluate("() => window.__pol.select('gpt')")
    standing_shot = canvas_shot(page, f"polish-{label}-standing.png")
    out["standing"] = {"info": info, "shot": standing_shot,
                       "pass": bool(info and info["ring"] is True and info["seated"] is False)}

    page.evaluate("() => { const v = window.OfficeView; v.frozen = false; return v.sitAll(); }")
    page.wait_for_timeout(4500)
    page.evaluate("() => { const v = window.OfficeView; v.frozen = true; }")

    # 2b) tap -> detail sheet
    page.evaluate("() => window.__pol.clear()")
    tap = page.evaluate("() => window.__pol.tapActor('gpt')")
    page.mouse.click(tap["x"], tap["y"])
    page.wait_for_timeout(400)
    out["tap"] = {"point": [round(tap["x"]), round(tap["y"]), round(tap["cssW"], 1)],
                  "detail": page.evaluate("() => window.__pol.detail()")}
    out["tap"]["pass"] = (not out["tap"]["detail"]["hidden"]) and ("GPT" in out["tap"]["detail"]["text"])

    # shots
    page.evaluate("() => { const v = window.OfficeView; v.frozen = true; v.state.ui.selected = 'gpt'; v.renderer.draw(v.state); }")
    out["shots"] = {"seated": canvas_shot(page, f"polish-{label}-seated.png"),
                    "app": os.path.relpath(os.path.join(EVID, f"polish-{label}-app.png"), ROOT)}
    page.screenshot(path=os.path.join(EVID, f"polish-{label}-app.png"))

    out["console"] = console
    out["consoleErrors"] = [c for c in console if c["type"] in ("error", "pageerror")]
    ctx.close()
    return out


def main():
    os.environ["LD_LIBRARY_PATH"] = CHROMIUM_LIBS + (":" + os.environ.get("LD_LIBRARY_PATH", "") if os.environ.get("LD_LIBRARY_PATH") else "")
    server = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"],
                              cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    result = {"url": URL, "startedAt": time.strftime("%Y-%m-%d %H:%M:%S")}
    try:
        if not wait_port(PORT):
            raise RuntimeError("server did not start")
        with sync_playwright() as p:
            b = p.chromium.launch(args=["--no-sandbox"])
            result["desktop"] = run_context(b, "desktop", {"width": 1280, "height": 1000}, 1, False)
            result["mobile"] = run_context(b, "mobile", {"width": 390, "height": 844}, 2, True)
            result["browserVersion"] = b.version
            b.close()
    finally:
        server.terminate()
    result["finishedAt"] = time.strftime("%Y-%m-%d %H:%M:%S")
    path = os.path.join(EVID, "polish-test-results.json")
    with open(path, "w") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)

    for label in ("desktop", "mobile"):
        d = result[label]
        print(f"[{label}] badges allOk={d['badges']['allOk']} | hud compact={d['hud']['compact']} "
              f"boxes={d['hud']['boxes']} maxW={d['hud']['maxW']} overlap={d['hud']['overlap']} outside={d['hud']['outside']}")
        for aid, s in d["selection"].items():
            print(f"[{label}] selection {aid}: pass={s['pass']} changedOpaque={s['changedOpaque']} "
                  f"changedFront={s['changedFront']} markPixels={s['markPixels']} seated={s['seated']} ring={s['ring']}")
        print(f"[{label}] standing: {d['standing']['info']} pass={d['standing']['pass']}")
        print(f"[{label}] tap: {d['tap']['detail']} pass={d['tap']['pass']}")
        print(f"[{label}] console errors: {d['consoleErrors']}")
        bad = [k for k, v in d["badges"]["tasks"].items() if not v["ok"]] + [k for k, v in d["badges"]["status"].items() if not v["ok"]]
        if bad:
            print(f"[{label}] badge mismatches: {bad}")
    print("\nsaved:", path)


if __name__ == "__main__":
    main()

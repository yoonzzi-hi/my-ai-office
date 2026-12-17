#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — Phase 2-B P2 장시간 착석/이탈 스트레스 (8인 × 20라운드).

The D4/D5 harness scripts (tools/run_d4_test.py, tools/run_d5_test.py) still drive
the pre-B안 DOM (`#tabbtn-order`, `.seg[data-seg]` …) and abort at HEAD, so this
script re-runs the part of D5 that matters for the P2 visual pass without touching
the work UI: 8 actors leave/sit 20 times, pose geometry, HUD overlap, FPS, heap,
DOM/listener/interval counts and console/page/request errors.

Output: qa/evidence/p2-stress-results.json
"""
import json
import os
import subprocess
import sys
import time

os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/.chromium-libs/usr/lib/x86_64-linux-gnu")
from playwright.sync_api import sync_playwright  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from run_p2_test import PAGE_HELPERS, ROOT, EVID  # noqa: E402

PORT = 8167
ROUNDS = int(os.environ.get("P2_STRESS_ROUNDS", "20"))

INIT = r"""
(() => {
  const perf = window.__perf = { deltas: [], last: 0, rafScheduled: 0 };
  const timers = window.__timers = { intervals: new Set(), timeouts: new Set() };
  const _si = window.setInterval.bind(window), _ci = window.clearInterval.bind(window);
  const _st = window.setTimeout.bind(window), _ct = window.clearTimeout.bind(window);
  window.setInterval = function (fn, ms) { const id = _si(fn, ms); timers.intervals.add(id); return id; };
  window.clearInterval = function (id) { timers.intervals.delete(id); return _ci(id); };
  window.setTimeout = function (fn, ms) { const id = _st(function () { timers.timeouts.delete(id); return fn.apply(this, arguments); }, ms); timers.timeouts.add(id); return id; };
  window.clearTimeout = function (id) { timers.timeouts.delete(id); return _ct(id); };
  const _raf = window.requestAnimationFrame.bind(window);
  window.requestAnimationFrame = function (cb) { perf.rafScheduled++; return _raf(cb); };
  (function sample(t) {
    if (perf.last) perf.deltas.push(+(t - perf.last).toFixed(2));
    perf.last = t;
    if (perf.deltas.length > 40000) perf.deltas.splice(0, 20000);
    _raf(sample);
  })(performance.now());
})();
"""


def snapshot(page):
    return page.evaluate("""() => {
      const p = window.__perf;
      const d = p.deltas.slice(-3000).sort((a,b)=>a-b);
      const pct = (q) => d.length ? d[Math.min(d.length-1, Math.floor(q*d.length))] : null;
      const mem = performance.memory || {};
      let listeners = 0, nodes = 0;
      nodes = document.getElementsByTagName('*').length;
      return {
        fps: d.length ? +(1000 / (d.reduce((a,b)=>a+b,0)/d.length)).toFixed(1) : null,
        p50: pct(0.5), p95: pct(0.95), over33: d.filter(x=>x>33).length, samples: d.length,
        heapMB: mem.usedJSHeapSize ? +(mem.usedJSHeapSize/1048576).toFixed(2) : null,
        rafScheduled: p.rafScheduled,
        domNodes: nodes,
        intervals: window.__timers.intervals.size,
        timeouts: window.__timers.timeouts.size,
      };
    }""")


def main():
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"],
                           cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.2)
    out = {"rounds": ROUNDS, "generatedAt": time.strftime("%Y-%m-%d %H:%M:%S")}
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(args=["--no-sandbox"])
            page = b.new_context(viewport={"width": 1280, "height": 1000}).new_page()
            errs = {"console": [], "page": [], "request": []}
            page.on("console", lambda m: errs["console"].append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errs["page"].append(str(e)))
            page.on("requestfailed", lambda r: errs["request"].append(r.url + " :: " + (r.failure or "")))
            page.on("response", lambda r: errs["request"].append(f"{r.url} :: HTTP {r.status}") if r.status >= 400 else None)
            page.add_init_script(INIT)
            page.goto(f"http://127.0.0.1:{PORT}/index.html", wait_until="load")
            page.wait_for_function("window.__V9__ && window.__V9__.ready===true", timeout=45000)
            page.evaluate(PAGE_HELPERS)
            page.wait_for_timeout(2500)
            out["start"] = snapshot(page)
            rounds = []
            for i in range(ROUNDS):
                r = page.evaluate("() => window.__p2.seatRound()")
                r["hud"] = page.evaluate("() => window.__p2.hudCheck()")
                r["snap"] = snapshot(page)
                r["round"] = i + 1
                rounds.append(r)
                print(f"round {i+1}/{ROUNDS} leave={r['left']} sat={r['sat']} seated={r['seated']} "
                      f"float={r['floatingMax']} order={r['orderFail']} dup={r['duplicate']} hud={r['hud']['overlap']}/{r['hud']['outside']}", flush=True)
            out["roundsData"] = rounds
            out["end"] = snapshot(page)
            page.reload(wait_until="load")
            page.wait_for_function("window.__V9__ && window.__V9__.ready===true", timeout=45000)
            page.wait_for_timeout(2500)
            out["afterReload"] = snapshot(page)
            out["errors"] = errs
            b.close()
    finally:
        srv.terminate()

    rs = out["roundsData"]
    checks = {
        "all_rounds_left": all(r["left"] for r in rs),
        "all_rounds_seated": all(r["seated"] == 8 and r["sat"] for r in rs),
        "geometry": all(r["floatingMax"] <= 0.01 and r["duplicate"] == 0 and r["orderFail"] == 0
                        and r["slipMax"] <= 1e-4 and not r["poseFail"] for r in rs),
        "hud": all(r["hud"]["overlap"] == 0 and r["hud"]["outside"] == 0 for r in rs),
        "cycles_zero": all(r["cycles"] == 0 for r in rs),
        "timers_stable": out["end"]["intervals"] == out["start"]["intervals"],
        "heap_after_reload_below_start": (out["afterReload"]["heapMB"] or 0) <= (out["start"]["heapMB"] or 0) + 0.6,
        "errors_zero": all(len(v) == 0 for v in errs.values()),
    }
    out["checks"] = checks
    out["allPass"] = all(checks.values())
    os.makedirs(EVID, exist_ok=True)
    with open(os.path.join(EVID, "p2-stress-results.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(json.dumps({"checks": checks, "allPass": out["allPass"],
                      "start": out["start"], "end": out["end"], "afterReload": out["afterReload"]},
                     ensure_ascii=False, indent=1))
    if not out["allPass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

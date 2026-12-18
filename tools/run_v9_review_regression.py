#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — Claude 검수 반영 회귀 (2026-12-18)

Covers the items applied from the code review that the older suites do not
watch, so each fix has an executable check:

  A1  부팅 경합 — 저장본 업무가 엔진 준비 뒤 화면 배지에 반영된다
  A5  settling 중 station 순서 (chair-back < actor < desk-top)
  A9  로스터 DOM이 2초 주기로 교체되지 않는다
  A11 확대 전 두 번 탭이 선택을 해제하지 않는다
  A12 '자동' 배경이 새로고침 뒤에도 자동으로 남는다
  A13c 공백 없는 긴 문장도 말풍선 폭 안에서 …로 줄인다
  A14 exitChecks.reservationCleared 가 실제 예약 상태를 본다
  A2/A3 SW — 캐시 사본이 배포본과 같고, 오프라인에서 이미지 요청에 HTML을 주지 않는다

Usage: python3 tools/run_v9_review_regression.py [repo_root]
Output: qa/evidence/review-regression.json
"""
import json
import os
import socket
import subprocess
import sys
import time

os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/.chromium-libs/usr/lib/x86_64-linux-gnu")
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = int(os.environ.get("PORT", "8181"))
URL = f"http://127.0.0.1:{PORT}/index.html"

SEED = {
    "tasks": [{"id": "UP-901", "title": "검수 반영 확인용 업무", "field": "축협", "ai": "클로드",
               "status": "진행중", "priority": "보통(이번 주)", "mode": "정밀 검토"}],
    "pipeline": [], "multiai": [],
    "roadmap": [{"step": 1, "status": "done", "title": "기준판", "note": ""}],
    "version": "seed-1", "fetchedAt": "2026-12-18 09:00:00",
}

INIT = """
try {
  localStorage.setItem('office_last_good_v1', %s);
} catch (e) {}
""" % json.dumps(json.dumps(SEED, ensure_ascii=False))


def ev(page, js, arg=None):
    """evaluate that never aborts the run — a missing API on an older build is a FAIL"""
    try:
        return page.evaluate(js, arg) if arg is not None else page.evaluate(js)
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)[:160]}


def free(port):
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def main():
    if not free(PORT):
        print("port busy", PORT)
        return 1
    server = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT)], cwd=ROOT,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.2)
    out = {"root": ROOT, "checks": {}, "values": {}}
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox"])
            ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                      is_mobile=True, has_touch=True)
            ctx.add_init_script(INIT)
            ctx.route("**/api/**", lambda route: route.abort())   # 백엔드 응답 없음 → 저장본 사용
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)[:200]))
            page.goto(URL, wait_until="load")
            page.wait_for_function("window.__V9__ && window.__V9__.ready === true", timeout=30000)
            page.wait_for_timeout(3000)

            # ---- A1: boot flush -------------------------------------------------
            v1 = ev(page, """() => {
              const v = window.__V9__.view;
              return { claude: (v.state.ui.statuses.claude || {}).label,
                       readyBefore: !!window.__V9__.ready,
                       tasks: (window.MYAIOFFICE_V9.tasks() || []).length };
            }""")
            out["values"]["A1"] = v1
            out["checks"]["A1_bootTaskFlush"] = v1.get("claude") == "작업중"

            # ---- A14: reservation flag ------------------------------------------
            v14 = ev(page, """async () => {
              const v = window.__V9__.view, sc = v.seatCtl;
              const a = sc.getActor('grok'), seatId = v.world.map.assignments.grok;
              if (sc.getActor('grok').mode !== 'idle') { sc.requestLeave('grok'); v.stepUntil(() => a.mode === 'idle', 1500); }
              a.x = sc.spawns.get('grok').x; a.y = sc.spawns.get('grok').y;
              sc.requestSit('grok', seatId);
              v.stepUntil(() => a.mode === 'seated', 1500);
              const seated = v.exitChecks('grok');
              sc.requestLeave('grok');
              v.stepUntil(() => a.mode === 'idle', 1500);
              const left = v.exitChecks('grok');
              return { seatedFlags: [seated.reservationCleared, seated.mode], leftFlags: [left.reservationCleared, left.mode] };
            }""")
            out["values"]["A14"] = v14
            sf = (v14.get("seatedFlags") or [None])[0]
            lf = (v14.get("leftFlags") or [None])[0]
            out["checks"]["A14_reservationFlag"] = (sf is False) and (lf is True)

            # ---- A5: settling keeps station order --------------------------------
            v5 = ev(page, """() => {
              const v = window.__V9__.view, sc = v.seatCtl;
              const a = sc.getActor('gpt'), seatId = v.world.map.assignments.gpt;
              if (a.mode !== 'idle') { sc.requestLeave('gpt'); v.stepUntil(() => a.mode === 'idle', 1500); }
              a.x = sc.spawns.get('gpt').x; a.y = sc.spawns.get('gpt').y;
              const req = sc.requestSit('gpt', seatId);
              v.stepUntil(() => a.mode === 'settling', 1500);
              v.renderer.draw(v.state);
              const b = v.renderer.lastBuild;
              const inst = seatId.split(':')[0];
              const idx = (id) => b.orderIndex.get(id);
              const order = { chairBack: idx(inst + ':chair-back'), actor: idx('actor:gpt'), deskTop: idx(inst + ':desk-top'), monitor: idx(inst + ':monitor') };
              const ok = [order.chairBack, order.actor, order.deskTop, order.monitor].every(x => typeof x === 'number') &&
                         order.chairBack < order.actor && order.actor < order.deskTop;
              v.stepUntil(() => a.mode === 'seated', 1500);
              return { req: req.ok, mode: a.mode, order, ok };
            }""")
            out["values"]["A5"] = v5
            out["checks"]["A5_settlingOrder"] = bool(v5.get("req") and v5.get("ok"))

            # ---- A4: DAG cycle fallback keeps the station order -----------------
            v4 = ev(page, """async () => {
              const mod = await import('/engine/depth-dag.js');
              const unit = (id, y, gid, x0, x1) => ({ id, kind: 'part',
                bounds: { minX: x0, maxX: x1, minY: 0, maxY: 1 },
                screen: { x: 0, y: 0, w: 10, h: 10 }, groundScreenY: y, localOrder: 0, groupId: gid });
              // p,q are one station (group wants p -> q). AABB adds q -> r and r -> p:
              // p->q->r->p is a cycle, and r has the smallest stable key.
              const p = unit('p', 300, 'g', 10, 11);
              const q = unit('q', 200, 'g', 0, 1);
              const r = unit('r', 100, 'h', 5, 6);
              const res = mod.orderRenderUnits([p, q, r], { seatGroups: [{ id: 'g', order: ['p', 'q'] }] });
              return { order: res.order, cycles: res.cycles.length };
            }""")
            out["values"]["A4"] = v4
            ord4 = v4.get("order") or []
            out["checks"]["A4_cycleKeepsGroupOrder"] = bool(len(ord4) == 3 and ord4.index("p") < ord4.index("q"))

            # ---- A9: roster DOM identity ----------------------------------------
            v9 = ev(page, """async () => {
              const before = document.querySelector('#office-roster .roster[data-actor="gpt"]');
              await new Promise(r => setTimeout(r, 2600));
              const after = document.querySelector('#office-roster .roster[data-actor="gpt"]');
              return { same: before === after, count: document.querySelectorAll('#office-roster .roster').length };
            }""")
            out["values"]["A9"] = v9
            out["checks"]["A9_rosterDomStable"] = bool(v9.get("same") and v9.get("count") == 8)

            # ---- A13c: long unbroken bubble text --------------------------------
            v13 = ev(page, """() => {
              const v = window.__V9__.view;
              v.state.ui.bubbles = {};
              v.say('gpt', '가'.repeat(80), 60000);
              v.renderer.draw(v.state);
              const boxes = v.renderer.lastHudBoxes || [];
              const boxesFor = boxes.map(b => ({ x: +b.x.toFixed(1), y: +b.y.toFixed(1), w: +b.w.toFixed(1), h: +b.h.toFixed(1) }));
              const inside = boxesFor.every(b => b.x >= 0 && b.y >= 0 && b.x + b.w <= 1200 && b.y + b.h <= 800);
              const maxW = Math.max(...boxesFor.map(b => b.w));
              v.state.ui.bubbles = {};
              v.renderer.draw(v.state);
              return { boxes: boxesFor, inside, maxW: +maxW.toFixed(1) };
            }""")
            out["values"]["A13c"] = v13
            out["checks"]["A13c_bubbleFits"] = bool(v13.get("inside") and (v13.get("maxW") or 999) <= 260)

            # ---- A10: pointercancel leaves no stuck gesture ---------------------
            v10 = ev(page, """async () => {
              const v = window.__V9__.view, stage = document.getElementById('office-stage');
              v.resetView(); v.select('pickle'); v.select('pickle');
              const send = (type, id, x, y) => stage.dispatchEvent(new PointerEvent(type, {
                pointerId: id, pointerType: 'touch', isPrimary: id === 1, clientX: x, clientY: y,
                bubbles: true, cancelable: true }));
              const r = stage.getBoundingClientRect();
              const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
              send('pointerdown', 1, cx, cy);
              send('pointermove', 1, cx + 40, cy + 20);
              const during = { gesture: v._gesture && v._gesture.kind, ptrs: v._ptrs.size };
              send('pointercancel', 1, cx + 40, cy + 20);
              const after = { gesture: v._gesture ? v._gesture.kind : null, ptrs: v._ptrs.size };
              // 다음 한 손가락 탭이 핀치로 읽히지 않고 선택으로 처리되는지
              const u = v.renderer.lastBuild.byId.get('actor:gemini');
              const cb = document.getElementById('office-canvas').getBoundingClientRect();
              const bx = cb.left + (u.screen.x + u.screen.w / 2) / 1200 * cb.width;
              const by = cb.top + (u.screen.y + u.screen.h * 0.5) / 800 * cb.height;
              send('pointerdown', 2, bx, by);
              send('pointerup', 2, bx, by);
              await new Promise(r => setTimeout(r, 450));   // 팬 뒤 탭은 270ms 뒤에 확정된다
              return { during, after, selected: v.selected };
            }""")
            out["values"]["A10"] = v10
            out["checks"]["A10_pointerCancelRecovers"] = bool(
                (v10.get("after") or {}).get("gesture") is None and
                (v10.get("after") or {}).get("ptrs") == 0 and
                v10.get("selected") == "gemini")

            # ---- A11: double tap at zoom 1 keeps the selection ------------------
            ev(page, "() => { const v = window.__V9__.view; v.resetView(); v.select('gpt'); v.select('gpt'); }")
            page.wait_for_timeout(300)
            box = page.query_selector("#office-canvas").bounding_box()
            pt = ev(page, """() => {
              const u = window.__V9__.view.renderer.lastBuild.byId.get('actor:pickle');
              return { x: u.screen.x + u.screen.w / 2, y: u.screen.y + u.screen.h * 0.5 };
            }""")
            sx = box["x"] + pt["x"] / 1200 * box["width"]
            sy = box["y"] + pt["y"] / 800 * box["height"]
            page.touchscreen.tap(sx, sy)
            page.wait_for_timeout(120)
            page.touchscreen.tap(sx, sy)
            page.wait_for_timeout(500)
            v11 = ev(page, "() => ({ selected: window.__V9__.view.selected, zoom: window.__V9__.view.zoom })")
            out["values"]["A11"] = v11
            out["checks"]["A11_doubleTapKeepsSelection"] = v11.get("selected") == "pickle"

            # ---- A12: auto preset survives a reload -----------------------------
            ev(page, """() => {
              const v = window.__V9__.view;
              if (typeof v.setAutoTod === 'function') v.setAutoTod();
              else { v.autoTod = true; v.autoApply(); }
            }""")
            stored = ev(page, "() => localStorage.getItem('office_tod')")
            page.reload(wait_until="load")
            page.wait_for_function("window.__V9__ && window.__V9__.ready === true", timeout=30000)
            page.wait_for_timeout(1500)
            v12 = ev(page, "() => ({ auto: !!window.__V9__.view.autoTod, preset: window.__V9__.view.state.preset })")
            out["values"]["A12"] = {"stored": stored, **v12}
            out["checks"]["A12_autoPersists"] = stored == "auto" and v12.get("auto") is True

            # ---- A2/A3: service worker cache + offline fallback -----------------
            sw = ev(page, """async () => {
              const r = await navigator.serviceWorker.getRegistration();
              for (let i = 0; i < 40 && !(r && r.active); i++) await new Promise(s => setTimeout(s, 250));
              const keys = await caches.keys();
              const mine = keys.filter(k => k.startsWith('my-ai-office-pwa-v9-'));
              const res = await fetch('data/v9/cache-manifest.json', { cache: 'no-store' });
              const man = await res.json();
              const cache = await caches.open(mine[0] || 'none');
              const cachedIdx = await cache.match('index.html');
              const cachedText = cachedIdx ? await cachedIdx.text() : '';
              const liveText = await (await fetch('index.html', { cache: 'no-store' })).text();
              return { keys, buildKey: mine[0] || null, manifestBuild: man.build, files: man.files.length,
                       cachedMatchesServed: cachedText === liveText, cachedLen: cachedText.length };
            }""")
            out["values"]["A2"] = sw
            ctx.set_offline(True)
            off = ev(page, """async () => {
              try {
                const r = await fetch('assets/v9/__missing__.png');
                const txt = await r.text();
                return { rejected: false, status: r.status, contentType: r.headers.get('content-type'), html: txt.slice(0, 40) };
              } catch (e) { return { rejected: true, error: String(e).slice(0, 80) }; }
            }""")
            ctx.set_offline(False)
            out["values"]["A3"] = off
            out["checks"]["A2_swCacheExact"] = bool(sw.get("buildKey") and sw.get("manifestBuild") and
                                                    str(sw.get("buildKey")).endswith(str(sw.get("manifestBuild"))) and
                                                    sw.get("cachedMatchesServed"))
            out["checks"]["A3_offlineImageNoHtml"] = bool(off.get("rejected"))

            out["pageErrors"] = errors
            out["checks"]["noPageErrors"] = len(errors) == 0
            ctx.close()
            browser.close()
    finally:
        server.terminate()

    out["allPass"] = all(out["checks"].values())
    out["passCount"] = sum(1 for v in out["checks"].values() if v)
    out["total"] = len(out["checks"])
    os.makedirs(os.path.join(ROOT, "qa/evidence"), exist_ok=True)
    with open(os.path.join(ROOT, "qa/evidence/review-regression.json"), "w") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(json.dumps({"checks": out["checks"], "passCount": out["passCount"], "total": out["total"],
                      "allPass": out["allPass"]}, ensure_ascii=False, indent=1))
    for k in ["A1", "A4", "A5", "A9", "A10", "A11", "A12", "A13c", "A14", "A2", "A3"]:
        print(k, json.dumps(out["values"].get(k), ensure_ascii=False)[:400])
    return 0 if out["allPass"] else 2


if __name__ == "__main__":
    sys.exit(main())

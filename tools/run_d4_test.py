#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — D4 verification run (headless Chromium).

Checks the brief's D4 acceptance list against index.html:
  1. legacy asset requests 0 (/chars/, bg-*.jpg, /v4/, masks.png) + console/page errors 0
  2. 8 actors x 20 seat/leave cycles = 160  (floating 0, foot exposure 0,
     duplicate render 0, DAG cycle 0, order chair<actor<desk<monitor)
  3. 5 lighting presets: unit coordinates identical
  4. work UI: tabs, KPI/filters, order draft, chat toggle, weather toggle,
     status copy text, actor select + detail panel
  5. screenshots (desktop 1280x1000, mobile 390x844) into qa/evidence/
"""
import base64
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
PORT = 8142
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


def save_data_url(data_url, path):
    head, b64 = data_url.split(",", 1)
    with open(path, "wb") as f:
        f.write(base64.b64decode(b64))
    return os.path.getsize(path)


def classify(urls):
    legacy = [u for u in urls if any(k in u for k in ["/chars/", "bg-am", "bg-pm", "bg-night", "bg-rain", "bg-snow",
                                                       "/v4/", "masks.png", "work45", "coffee",
                                                       "_happy", "_surprised", "_focused", "_greeting", "_embarrassed", "_completed"])]
    return sorted(legacy)


def main():
    os.environ["LD_LIBRARY_PATH"] = CHROMIUM_LIBS + (":" + os.environ.get("LD_LIBRARY_PATH", "") if os.environ.get("LD_LIBRARY_PATH") else "")
    server = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"],
                              cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    result = {"url": URL, "screenshots": {}, "desktop": {}, "mobile": {}, "ui": {}}
    try:
        if not wait_port(PORT):
            raise RuntimeError("server did not start")
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox"])

            # ================================================== DESKTOP
            ctx = browser.new_context(viewport={"width": 1280, "height": 1000}, device_scale_factor=1)
            page = ctx.new_page()
            console, page_errors, requests, failed = [], [], [], []
            page.on("console", lambda m: console.append({"type": m.type, "text": m.text}))
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            page.on("request", lambda r: requests.append(r.url))
            page.on("requestfailed", lambda r: failed.append({"url": r.url, "err": r.failure}))
            page.goto(URL, wait_until="load")
            page.wait_for_function("window.__V9__ && window.__V9__.ready === true", timeout=30000)
            page.wait_for_timeout(4200)  # entrance walk (staggered auto-seat)

            summary = page.evaluate("() => window.__V9__.view.getSummary()")

            # --- 160 seat/leave cycles
            t0 = time.time()
            seat_test = page.evaluate("() => window.__V9__.view.runSitLeaveTest(20)")
            seat_ms = int((time.time() - t0) * 1000)

            # --- preset invariance
            invariance = page.evaluate("() => window.__V9__.view.presetInvariance()")

            # --- work UI behaviour
            ui = page.evaluate("""async () => {
              const out = {};
              const v = window.OfficeView;
              // tabs
              const before = document.getElementById('panel-order').hidden;
              document.getElementById('tabbtn-order').click();
              out.tabOrderOpens = before === true && document.getElementById('panel-order').hidden === false;
              document.getElementById('tabbtn-dash').click();
              out.tabDashBack = document.getElementById('panel-dash').hidden === false;
              // order draft
              const t = document.getElementById('f-title');
              t.value = 'D4 검증용 초안';
              t.dispatchEvent(new Event('input', { bubbles: true }));
              document.querySelector('.segbar[data-seg="field"] button[data-v="숏츠"]').click();
              await new Promise(r => setTimeout(r, 400));
              out.draftSaved = (JSON.parse(localStorage.getItem('new_task_draft') || '{}').title || '') === 'D4 검증용 초안';
              // KPI + chips rendered
              out.kpiCount = document.querySelectorAll('#res .r').length;
              out.statusChips = document.querySelectorAll('#status-chips .chip').length;
              out.fieldChips = document.querySelectorAll('#field-chips .chip').length;
              // chat toggle
              document.getElementById('chat-toggle').click();
              out.chatOn = document.getElementById('chat-state').textContent === 'ON' && v.chatMode === true;
              await new Promise(r => setTimeout(r, 1500));
              out.chatBubbles = Object.keys(v.state.ui.bubbles).length;
              document.getElementById('chat-toggle').click();
              out.chatOff = document.getElementById('chat-state').textContent === 'OFF' && v.chatMode === false;
              // weather toggle 5 presets
              out.presets = {};
              for (const id of ['am','pm','night','rain','snow']) {
                document.querySelector('#tod-bar button[data-tod="' + id + '"]').click();
                out.presets[id] = v.getPreset() === id && localStorage.getItem('office_tod') === id;
              }
              document.querySelector('#tod-bar button[data-tod="am"]').click();
              // status copy text
              out.copyTextLen = window.MYAIOFFICE_V9.copyText().length;
              out.copyHasRoles = window.MYAIOFFICE_V9.copyText().includes('② AI 직원 역할표');
              // roster select + detail
              document.querySelector('#office-roster .roster[data-actor="gpt"]').click();
              out.selected = v.selected;
              out.detailVisible = document.getElementById('office-detail').hidden === false;
              out.detailText = (document.getElementById('office-detail').innerText || '').slice(0, 60);
              // 업무대장 데이터를 화면과 같은 모양으로 넣어 목록·KPI·배지 연동을 확인
              const tasks = [
                { id: 'UP-101', title: '12월 조합원 안내문 초안', field: '축협', ai: 'GPT', status: '진행중', priority: '높음(오늘)', mode: '비용 절약', detail: '안내문 초안' },
                { id: 'UP-102', title: '숏츠 9단계 대본 검토', field: '숏츠', ai: '클로드', status: '검토필요', priority: '보통(이번 주)', mode: '정밀 검토' },
                { id: 'UP-103', title: '금리 동향 자료 조사', field: '축협', ai: '제미나이', status: '진행중', priority: '보통(이번 주)', mode: '비용 절약' },
                { id: 'UP-104', title: '주간 회의록 정리', field: '축협', ai: '피클', status: '대기', priority: '보통(이번 주)', mode: '피클 자동 판단' },
                { id: 'UP-105', title: '릴스 썸네일 후보 정리', field: '숏츠', ai: '그록', status: '검토필요', priority: '낮음(여유될 때)', mode: '비용 절약' },
                { id: 'UP-106', title: '11월 결산 보고', field: '축협', ai: 'GPT', status: '완료', priority: '보통(이번 주)', mode: '비용 절약' }
              ];
              window.MYAIOFFICE_V9.simulate(tasks);
              v.sitAll();
              await new Promise(r => setTimeout(r, 1800));
              out.simTasks = window.MYAIOFFICE_V9.tasks().length;
              out.taskCards = document.querySelectorAll('#task-list .task').length;
              out.kpiAll = document.getElementById('list-count').textContent.trim();
              out.kpiDone = document.getElementById('res-done-n').textContent.trim();
              out.badges = Object.fromEntries(Object.entries(v.state.ui.statuses).map(([k, s]) => [k, s && s.label]));
              v.select('gpt'); v.select('gpt');
              out.gptDetail = (document.getElementById('office-detail').innerText || '').split(String.fromCharCode(10)).join(' | ').slice(0, 140);
              out.copyHasTask = window.MYAIOFFICE_V9.copyText().includes('12월 조합원 안내문 초안');
              return out;
            }""")

            # reset to am + select gpt for shots
            def shot(name, js_opts=None, page_shot=False, crop=None):
                if js_opts is not None:
                    page.evaluate("(o) => window.__V9__.view.poseForShot(o)", js_opts)
                    page.wait_for_timeout(120)
                path = os.path.join(EVID, name)
                if page_shot:
                    page.screenshot(path=path, full_page=False)
                elif crop:
                    url = page.evaluate("(c) => { const cv=document.getElementById('office-canvas'); const t=document.createElement('canvas'); t.width=c[2]*c[4]; t.height=c[3]*c[4]; const x=t.getContext('2d'); x.imageSmoothingEnabled=true; x.drawImage(cv,c[0],c[1],c[2],c[3],0,0,t.width,t.height); return t.toDataURL('image/png'); }", crop)
                    save_data_url(url, path)
                else:
                    url = page.evaluate("() => document.getElementById('office-canvas').toDataURL('image/png')")
                    save_data_url(url, path)
                result["screenshots"][name] = {"path": os.path.relpath(path, ROOT), "bytes": os.path.getsize(path)}

            # seated, all 8 at desks
            shot("d4-01-desktop-seated.png", {"preset": "am", "chatMode": False, "select": None})
            shot("d4-02-desktop-night.png", {"preset": "night"})
            shot("d4-03-desktop-rain.png", {"preset": "rain"})
            shot("d4-04-desktop-snow.png", {"preset": "snow"})
            shot("d4-05-desktop-pm.png", {"preset": "pm"})
            shot("d4-06-desktop-zoom.png", {"preset": "am"}, crop=[520, 280, 420, 300, 2])
            # standing + walking + bubbles (chat on), selected actor
            page.evaluate("""() => {
              const v = window.OfficeView;
              v.applyPreset('am', true);
              v.setChatMode(true);
              v.say('pickle', '업무대장 확인했어요 🥒', 30000);
              v.say('gpt', '초안 두 개로 비교해 볼게요', 30000);
              v.say('claude', '빠진 곳이 없는지 볼게요', 30000);
              v.frozen = true;
              v.selected = 'gpt'; v.state.ui.selected = 'gpt'; v.renderRoster(); v.drawDetail();
              v.renderer.draw(v.state);
            }""")
            page.wait_for_timeout(150)
            shot("d4-07-desktop-bubbles.png")
            # walking pose: stand two actors up and freeze mid-walk
            page.evaluate("""() => {
              const v = window.OfficeView;
              v.frozen = false; v.setChatMode(false);
              v.leaveSeat('pickle'); v.leaveSeat('grok');
            }""")
            page.wait_for_timeout(500)
            page.evaluate("() => { const v = window.OfficeView; v.frozen = true; v.renderer.draw(v.state); }")
            shot("d4-08-desktop-walk.png")
            # full page with seated scene + UI panel open on order tab
            page.evaluate("""() => {
              const v = window.OfficeView;
              v.frozen = false; v.sitAll();
            }""")
            page.wait_for_timeout(1400)
            page.evaluate("() => { document.getElementById('tabbtn-order').click(); }")
            page.wait_for_timeout(300)
            shot("d4-09-desktop-order-tab.png", page_shot=True)
            page.evaluate("() => { document.getElementById('tabbtn-dash').click(); }")
            page.wait_for_timeout(300)
            shot("d4-10-desktop-full.png", page_shot=True)

            # --- service worker namespace check + offline reload
            sw_check = page.evaluate("async () => {\n                const r = await navigator.serviceWorker.getRegistration();\n                for (let i = 0; i < 40 && !(r && r.active); i++) await new Promise(s => setTimeout(s, 250));\n                const keys = await caches.keys();\n                return { scope: r ? r.scope : null, active: !!(r && r.active), cacheKeys: keys };\n            }")
            page.wait_for_timeout(500)
            ctx.set_offline(True)
            offline = {"reloadOk": False, "actorsDrawn": 0, "error": None}
            try:
                page.reload(wait_until="load")
                page.wait_for_function("window.__V9__ && window.__V9__.ready === true", timeout=20000)
                page.wait_for_timeout(2500)
                offline["reloadOk"] = True
                offline["actorsDrawn"] = page.evaluate("() => { const b = window.OfficeView.renderer.lastBuild; return b ? new Set(b.units.filter(u => u.kind === 'actor').map(u => u.actorId)).size : 0; }")
            except Exception as exc:
                offline["error"] = str(exc)[:200]
            ctx.set_offline(False)

            uniq = sorted(set(requests))
            legacy = classify(uniq)
            external = [u for u in uniq if not u.startswith(BASE + "/")]
            result["desktop"] = {
                "summary": summary,
                "seatTest": {k: seat_test[k] for k in ["cycles", "actorCount", "total", "passCount", "allPass", "aggregate", "occupancy", "durationMs", "gridRoundTrip"]},
                "seatTestMs": seat_ms,
                "seatLogFailures": [r for r in seat_test["log"] if not r["pass"]][:10],
                "invariance": invariance,
                "ui": ui,
                "consoleErrors": [c for c in console if c["type"] == "error"],
                "consoleWarnings": [c for c in console if c["type"] == "warning"][:10],
                "pageErrors": page_errors,
                "failedRequests": failed,
                "requestCount": len(uniq),
                "legacyRequests": legacy,
                "externalRequests": external,
                "serviceWorker": sw_check,
                "offline": offline,
            }
            ctx.close()

            # ================================================== MOBILE
            m = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                    is_mobile=True, has_touch=True)
            mp = m.new_page()
            mconsole, mpage_errors, mrequests = [], [], []
            mp.on("console", lambda msg: mconsole.append({"type": msg.type, "text": msg.text}))
            mp.on("pageerror", lambda e: mpage_errors.append(str(e)))
            mp.on("request", lambda r: mrequests.append(r.url))
            mp.goto(URL, wait_until="load")
            mp.wait_for_function("window.__V9__ && window.__V9__.ready === true", timeout=30000)
            mp.wait_for_timeout(4200)
            mseat = mp.evaluate("() => window.__V9__.view.runSitLeaveTest(20)")
            minv = mp.evaluate("() => window.__V9__.view.presetInvariance()")
            mp.evaluate("() => { const v=window.OfficeView; v.applyPreset('am', true); v.setChatMode(false); v.sitAll(); }")
            mp.wait_for_timeout(1200)
            mp.screenshot(path=os.path.join(EVID, "d4-11-mobile-full.png"), full_page=False)
            result["screenshots"]["d4-11-mobile-full.png"] = {"path": "qa/evidence/d4-11-mobile-full.png",
                                                              "bytes": os.path.getsize(os.path.join(EVID, "d4-11-mobile-full.png"))}
            mp.evaluate("() => { const v=window.OfficeView; v.applyPreset('night', true); v.frozen=true; v.renderer.draw(v.state); }")
            mp.wait_for_timeout(200)
            mp.screenshot(path=os.path.join(EVID, "d4-12-mobile-night.png"), full_page=False)
            result["screenshots"]["d4-12-mobile-night.png"] = {"path": "qa/evidence/d4-12-mobile-night.png",
                                                               "bytes": os.path.getsize(os.path.join(EVID, "d4-12-mobile-night.png"))}
            # tap an actor -> detail
            mp.evaluate("() => { const v=window.OfficeView; v.frozen=false; v.applyPreset('am',true); v.sitAll(); }")
            mp.wait_for_timeout(900)
            box = mp.query_selector("#office-canvas").bounding_box()
            tap = mp.evaluate("""() => {
              const v = window.OfficeView; const b = v.renderer.lastBuild;
              const u = b.byId.get('actor:gemini');
              return {x: u.screen.x + u.screen.w/2, y: u.screen.y + u.screen.h*0.6};
            }""")
            sx = box["x"] + tap["x"] / 1200 * box["width"]
            sy = box["y"] + tap["y"] / 800 * box["height"]
            mp.touchscreen.tap(sx, sy)
            mp.wait_for_timeout(400)
            sel = mp.evaluate("() => ({selected: window.OfficeView.selected, detail: document.getElementById('office-detail').innerText.slice(0,80)})")
            mp.screenshot(path=os.path.join(EVID, "d4-13-mobile-detail.png"), full_page=False)
            result["screenshots"]["d4-13-mobile-detail.png"] = {"path": "qa/evidence/d4-13-mobile-detail.png",
                                                                "bytes": os.path.getsize(os.path.join(EVID, "d4-13-mobile-detail.png"))}
            result["mobile"] = {
                "seatTest": {k: mseat[k] for k in ["cycles", "actorCount", "total", "passCount", "allPass", "aggregate", "occupancy", "durationMs"]},
                "invariance": minv,
                "tapSelect": sel,
                "consoleErrors": [c for c in mconsole if c["type"] == "error"],
                "pageErrors": mpage_errors,
                "legacyRequests": classify(sorted(set(mrequests))),
                "requestCount": len(set(mrequests)),
            }
            m.close()
            browser.close()
    finally:
        server.terminate()

    with open(os.path.join(EVID, "d4-test-results.json"), "w") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print(json.dumps({k: result[k] for k in ["desktop", "mobile"]}, ensure_ascii=False, indent=1)[:12000])


if __name__ == "__main__":
    main()

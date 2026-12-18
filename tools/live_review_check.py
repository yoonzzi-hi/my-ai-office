#!/usr/bin/env python3
"""live (GitHub Pages) 확인 — 이번 검수 반영 빌드가 실제로 배포됐는지.

1) 라이브 manifest 의 build 가 기대값이 될 때까지 폴링
2) 부팅·검증·프리셋 5종·오류 0/0/0
3) 반영 항목 중 화면 상태를 바꾸지 않는 것만 라이브에서 재확인
   (A9 로스터 DOM 유지 · A11 확대 전 두 번 탭이 선택 유지 · A3 오프라인 이미지 요청)

Usage: python3 tools/live_review_check.py <expected_build> [--wait 240]
Output: qa/evidence/live-review-results.json
"""
import json
import os
import sys
import time

os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/.chromium-libs/usr/lib/x86_64-linux-gnu")
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = "https://yoonzzi-hi.github.io/my-ai-office/"
EXPECT = sys.argv[1] if len(sys.argv) > 1 else ""
WAIT = 240
if "--wait" in sys.argv:
    WAIT = int(sys.argv[sys.argv.index("--wait") + 1])


def main():
    out = {"url": URL, "expectedBuild": EXPECT, "polls": []}
    t0 = time.time()
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                            is_mobile=True, has_touch=True)
        pg = ctx.new_page()
        # 1) manifest 폴링 (캐시 우회)
        build = None
        while time.time() - t0 < WAIT:
            try:
                m = pg.evaluate("""async () => {
                  const r = await fetch('data/v9/cache-manifest.json?ts=' + Date.now(), { cache: 'no-store' });
                  return r.ok ? await r.json() : null;
                }""") if pg.url.startswith("http") else None
            except Exception:
                m = None
            if m is None:
                try:
                    pg.goto(URL, wait_until="domcontentloaded", timeout=30000)
                    m = pg.evaluate("""async () => {
                      const r = await fetch('data/v9/cache-manifest.json?ts=' + Date.now(), { cache: 'no-store' });
                      return r.ok ? await r.json() : null;
                    }""")
                except Exception as exc:  # noqa: BLE001
                    out["polls"].append({"t": round(time.time() - t0, 1), "error": str(exc)[:80]})
            build = (m or {}).get("build")
            out["polls"].append({"t": round(time.time() - t0, 1), "build": build,
                                 "files": (m or {}).get("files", []) and len(m["files"])})
            if build == EXPECT:
                break
            time.sleep(12)
        out["liveBuild"] = build
        out["buildMatches"] = build == EXPECT

        # 2) 실제 부팅 (SW 캐시가 새 빌드로 바뀔 때까지 한 번 더)
        pg.goto(URL, wait_until="load")
        pg.wait_for_function("window.__V9__ && window.__V9__.ready === true", timeout=60000)
        pg.wait_for_timeout(4000)
        errors = {"console": [], "page": [], "request": []}
        pg.on("console", lambda m: errors["console"].append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errors["page"].append(str(e)))
        pg.on("requestfailed", lambda r: errors["request"].append(r.url + " :: " + (r.failure or "")))
        pg.on("response", lambda r: errors["request"].append(f"{r.url} :: HTTP {r.status}") if r.status >= 400 else None)
        pg.reload(wait_until="load")
        pg.wait_for_function("window.__V9__ && window.__V9__.ready === true", timeout=60000)
        pg.wait_for_timeout(4500)

        out["boot"] = pg.evaluate("""async () => {
          const v = window.OfficeView;
          const reg = await navigator.serviceWorker.getRegistration();
          const keys = await caches.keys();
          const b = v.renderer.lastBuild;
          return { ready: !!v.ready, validation: v.world.validation && v.world.validation.ok,
                   actors: b.units.filter(u => u.kind === 'actor').length,
                   parts: b.units.filter(u => u.kind === 'part').length,
                   sw: !!(reg && reg.active), caches: keys.filter(k => k.startsWith('my-ai-office-pwa-v9-')),
                   version: window.MYAIOFFICE_V9.version };
        }""")

        out["presets"] = {}
        for preset in ["am", "pm", "night", "rain", "snow"]:
            out["presets"][preset] = pg.evaluate("""(p) => {
              const v = window.OfficeView; v.frozen = true; v.applyPreset(p, true);
              v.state.clock = 3; v.renderer.draw(v.state);
              const b = v.renderer.lastBuild;
              return { actors: b.units.filter(u => u.kind === 'actor').length,
                       parts: b.units.filter(u => u.kind === 'part').length,
                       cycles: b.cycles.length };
            }""", preset)
        pg.evaluate("() => { const v = window.OfficeView; v.applyPreset('am', true); v.frozen = false; }")
        pg.wait_for_timeout(600)

        # 3) 반영 항목 라이브 재확인 (앱 저장값을 바꾸지 않는 것만)
        out["A9_roster"] = pg.evaluate("""async () => {
          const before = document.querySelector('#office-roster .roster[data-actor="gpt"]');
          await new Promise(r => setTimeout(r, 2600));
          const after = document.querySelector('#office-roster .roster[data-actor="gpt"]');
          return { same: before === after, count: document.querySelectorAll('#office-roster .roster').length };
        }""")
        pg.evaluate("() => { const v = window.OfficeView; v.resetView(); v.select('pickle'); v.select('pickle'); }")
        pg.wait_for_timeout(300)
        box = pg.query_selector("#office-canvas").bounding_box()
        pt = pg.evaluate("""() => {
          const u = window.OfficeView.renderer.lastBuild.byId.get('actor:gemini');
          return { x: u.screen.x + u.screen.w / 2, y: u.screen.y + u.screen.h * 0.5 };
        }""")
        sx = box["x"] + pt["x"] / 1200 * box["width"]
        sy = box["y"] + pt["y"] / 800 * box["height"]
        pg.touchscreen.tap(sx, sy)
        pg.wait_for_timeout(120)
        pg.touchscreen.tap(sx, sy)
        pg.wait_for_timeout(600)
        out["A11_doubleTap"] = pg.evaluate("() => ({ selected: window.OfficeView.selected, zoom: window.OfficeView.zoom })")

        # 여기까지의 오류만 센다 — 아래 A3 검사는 일부러 없는 파일을 요청한다
        out["errorsBeforeIntentional"] = {k: list(v) for k, v in errors.items()}
        ctx.set_offline(True)
        out["A3_offlineImage"] = pg.evaluate("""async () => {
          try {
            const r = await fetch('assets/v9/__missing__.png');
            return { rejected: false, status: r.status, contentType: r.headers.get('content-type') };
          } catch (e) { return { rejected: true, error: String(e).slice(0, 60) }; }
        }""")
        ctx.set_offline(False)

        out["errors"] = errors
        out["checks"] = {
            "buildMatches": out["buildMatches"],
            "bootReady": out["boot"]["ready"],
            "validation": bool(out["boot"]["validation"]),
            "actors8": out["boot"]["actors"] == 8,
            "parts32": out["boot"]["parts"] == 32,
            "swCacheNewBuild": any(EXPECT in k for k in out["boot"]["caches"]),
            "presets5": all(v["actors"] == 8 and v["parts"] == 32 for v in out["presets"].values()),
            "errorsZero": not (out["errorsBeforeIntentional"]["console"] or out["errorsBeforeIntentional"]["page"]
                               or out["errorsBeforeIntentional"]["request"]),
            "A9_rosterStable": out["A9_roster"]["same"],
            "A11_doubleTapKeeps": out["A11_doubleTap"]["selected"] == "gemini",
            "A3_offlineImageNoHtml": out["A3_offlineImage"].get("rejected") is True,
        }
        b.close()
    out["allPass"] = all(out["checks"].values())
    os.makedirs(os.path.join(ROOT, "qa/evidence"), exist_ok=True)
    with open(os.path.join(ROOT, "qa/evidence/live-review-results.json"), "w") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(json.dumps(out["checks"], ensure_ascii=False, indent=1))
    print("build:", out["liveBuild"], "· polls:", len(out["polls"]), "· allPass:", out["allPass"])
    return 0 if out["allPass"] else 2


if __name__ == "__main__":
    sys.exit(main())

import os, sys, json, time
os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/.chromium-libs/usr/lib/x86_64-linux-gnu")
from playwright.sync_api import sync_playwright

URL = "https://yoonzzi-hi.github.io/my-ai-office/?live=%d" % int(time.time())
QA = "/workspace/work/v90/qa"
EVID = "/workspace/work/v90/repo/qa/evidence"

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
    pg.wait_for_timeout(1500)
    info = pg.evaluate("""async () => {
        const v = window.OfficeView;
        const man = await fetch('data/v9/cache-manifest.json', {cache:'no-store'}).then(r => r.json());
        const swr = await fetch('sw.js', {cache:'no-store'}).then(r => r.text());
        const build = (swr.match(/const BUILD = '([0-9a-f]+)'/) || [])[1];
        return { ready: window.__V9__.ready, err: window.__V9__.error, map: v.world.map.mapVersion,
                 catalog: v.world.catalog.catalogVersion, validation: v.world.validation.ok,
                 seats: v.seatCtl.seats.size, actors: Object.keys(v.seatCtl.actors).length,
                 build, manifestBuild: man.build, manifestFiles: man.files.length,
                 glassPx: v.world.map.weatherAreas[0].glassPixels };
    }""")
    # 자동 착석 완료 대기
    for i in range(30):
        st = pg.evaluate("() => Object.values(window.OfficeView.seatCtl.actors).map(a => a.mode)")
        if all(s == "seated" for s in st):
            break
        pg.wait_for_timeout(500)
    info["seated"] = sum(1 for s in st if s == "seated")
    pg.evaluate("() => { const v = window.OfficeView; v.frozen = true; v.state.ui.bubbles = {}; v.state.ui.selected = null; v.renderer.draw(v.state); }")
    pg.wait_for_timeout(300)
    pg.screenshot(path=os.path.join(QA, f"p2c-new-office-live-{label}.png"))
    # 캔버스 원본 저장(live)
    import base64
    url = pg.evaluate("() => { const v = window.OfficeView; v.renderer.draw(v.state); return v.canvas.toDataURL('image/png'); }")
    open(os.path.join(QA, f"p2c-new-office-live-{label}-canvas.png"), "wb").write(base64.b64decode(url.split(",")[1]))
    info["errors"] = {k: len(v) for k, v in logs.items()}
    info["errorSamples"] = {k: v[:3] for k, v in logs.items() if v}
    b.close()
    return info


def main():
    res = {}
    with sync_playwright() as p:
        res["desktop"] = run(p, "desktop", {"width": 1280, "height": 1000})
        res["mobile"] = run(p, "mobile", {"width": 390, "height": 844}, dpr=2, mobile=True)
    res["ok"] = all(r["ready"] and r["err"] is None and r["validation"] and r["seated"] == 8
                    and all(c == 0 for c in r["errors"].values()) for r in res.values() if isinstance(r, dict))
    print(json.dumps(res, ensure_ascii=False, indent=1)[:2500])
    with open(os.path.join(EVID, "p2c-live-check.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — 의자 레이어 규칙(팔걸이가 캐릭터 위로 올라오지 않게) 18석 전수 검증 (2026-12-20).

사용자 피드백: "속도 괜찮는디 의자 팔걸이가 케릭터 위로 표시돼 그부분만 체크해줘"

검증 항목
  정적  : data/v9/furniture-catalog.json catalogVersion v9-catalog-011 ·
          책상 8종(AI 6 + 대표실 2) order = chair-back → chair-seat → actor:seat_1 → desk → keyboard ·
          collab-table order = chairs-far → 원거리 3인 → table → chairs-near → 근거리 3인 ·
          의자 파츠 coversSlots(스툴·벤치 포함) · engine/renderer.js normalizeSeatGroupOrder ·
          app/office.js seatChecks chairCoverPx · sw.js BUILD == cache-manifest build · 119 files
  실시간: ① 책상 8인 착석 — seatChecks 8/8 pass · chairCoverPx 0 · orderOK · cycles 0 · footExposurePx 0
          ② 단체 회의 6인(collab_table) 착석 — 6/6 pass · chairCoverPx 0 · orderOK · cycles 0 · footExposurePx 0
          ③ 탕비실 스툴 2 + 정원 벤치 2 — 4/4 pass · chairCoverPx 0 · orderOK · cycles 0 · footExposurePx 0
          ④ 렌더 순서 실측(책상: chair-back < chair-seat < actor < desk,
             회의: chairs-far < 원거리 배우들 < table < chairs-near < 근거리 배우들)
          ⑤ 스크린샷: 피클 sit 클로즈업 · AI 책상 2배 · 회의 4배 · 탕비실·정원 · 전체 캔버스/페이지
          ⑥ 콘솔 오류 0 · 페이지 오류 0 · 요청 실패 0 · HTTP 4xx/5xx 0

Usage:  python3 tools/run_chair_layer_test.py           # 로컬
        python3 tools/run_chair_layer_test.py --live    # 라이브(GitHub Pages)
"""
import base64
import io
import json
import os
import re
import subprocess
import sys
import time
import urllib.request

os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/.chromium-libs/usr/lib/x86_64-linux-gnu")
from PIL import Image  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVID = os.path.join(ROOT, "qa/evidence")
PORT = 8195
BASE = f"http://127.0.0.1:{PORT}"
LIVE_URL = "https://yoonzzi-hi.github.io/my-ai-office/"
ALL8 = ["boss", "wife", "pickle", "gpt", "gemini", "claude", "grok", "muse"]
MEET6 = ["pickle", "gpt", "gemini", "claude", "grok", "muse"]
DESK_DEFS = ["desk-ai-1", "desk-ai-2", "desk-ai-3", "desk-ai-4", "desk-ai-5", "desk-ai-6",
             "desk-ceo-1", "desk-ceo-2"]
DESK_ORDER = ["chair-back", "chair-seat", "actor:seat_1", "desk", "keyboard", "monitor"]
COLLAB_ORDER = ["chairs-far", "actor:seat_tl", "actor:seat_tr", "actor:seat_l", "table",
                "chairs-near", "actor:seat_r", "actor:seat_bl", "actor:seat_br"]
EXTRA_SEATS = [["gemini", "pantry_stool_1:seat_1"], ["claude", "pantry_stool_2:seat_1"],
               ["grok", "garden_bench_1:seat_1"], ["muse", "garden_bench_2:seat_1"]]

HELPERS = r"""
window.__cl = {
  step(pred, maxSteps) {
    const v = window.OfficeView; let n = 0;
    while (!pred() && n < (maxSteps || 40000)) { v.state.clock += 1 / 60; v._tick(1 / 60); n++; }
    return n;
  },
  modes() { const sc = window.OfficeView.seatCtl; return Object.fromEntries(Object.values(sc.actors).map(a => [a.id, a.mode + ':' + (a.seatId || a.targetSeat || '-')])); },
  allSeated() { return Object.values(window.OfficeView.seatCtl.actors).every(a => a.mode === 'seated'); },
  checks(ids) {
    const v = window.OfficeView; v.renderer.draw(v.state);
    const out = {};
    for (const id of ids) {
      const c = v.seatChecks(id);
      out[id] = { pass: c.pass, pose: c.pose, seatId: c.seatId, floatingPx: +(+c.floatingPx).toFixed(3),
                  footExposurePx: c.footExposurePx, chairCoverPx: c.chairCoverPx, orderOK: c.orderOK,
                  cycles: c.cycles, duplicateRender: c.duplicateRender, sitSinkPx: c.sitSinkPx,
                  order: c.order };
    }
    return out;
  },
  orderOf(instId) {
    const v = window.OfficeView; const b = v.renderer.lastBuild;
    const g = (b.seatGroups || []).find(x => x.id === 'seatGroup:' + instId);
    return g ? { id: g.id, order: g.order, idx: Object.fromEntries(g.order.map(id => [id, b.orderIndex.get(id)])) } : null;
  },
  snapshot(actorId) {
    const v = window.OfficeView; v.renderer.draw(v.state);
    const u = v.renderer.lastBuild.byId.get('actor:' + actorId);
    return { unit: u ? { screen: u.screen, poseId: u.poseId, src: u.src, frame: u.frame } : null,
             png: v.canvas.toDataURL('image/png') };
  },
  canvas() { const v = window.OfficeView; v.renderer.draw(v.state); return v.canvas.toDataURL('image/png'); },
  unit(actorId) {
    const v = window.OfficeView; v.renderer.draw(v.state);
    const u = v.renderer.lastBuild.byId.get('actor:' + actorId);
    return u ? { screen: u.screen, poseId: u.poseId } : null;
  },
  info() {
    const v = window.OfficeView;
    return { catalogVersion: v.world.catalog.catalogVersion, mapVersion: v.world.map.mapVersion,
             actorsVersion: v.world.actors.actorsVersion, validationOK: v.world.validation.ok };
  }
};
"""


def crop_canvas(png_b64, screen, out_path, pad=60, scale=3):
    img = Image.open(io.BytesIO(base64.b64decode(png_b64.split(",", 1)[1]))).convert("RGB")
    x0 = max(0, int(screen["x"]) - pad)
    y0 = max(0, int(screen["y"]) - pad)
    x1 = min(img.width, int(screen["x"] + screen["w"]) + pad)
    y1 = min(img.height, int(screen["y"] + screen["h"]) + pad)
    c = img.crop((x0, y0, x1, y1))
    c = c.resize((c.width * scale, c.height * scale), Image.LANCZOS)
    c.save(out_path)
    return os.path.relpath(out_path, ROOT)


def crop_file(src_path, box, out_path, scale=4):
    img = Image.open(src_path).convert("RGB")
    x0, y0, x1, y1 = [int(v) for v in box]
    c = img.crop((max(0, x0), max(0, y0), min(img.width, x1), min(img.height, y1)))
    c = c.resize((c.width * scale, c.height * scale), Image.LANCZOS)
    c.save(out_path)
    return os.path.relpath(out_path, ROOT)


def run_session(p, url, label, vp, dpr=1, mobile=False, mode="local"):
    b = p.chromium.launch(args=["--no-sandbox"])
    ctx = b.new_context(viewport=vp, device_scale_factor=dpr, is_mobile=mobile, has_touch=mobile)
    pg = ctx.new_page()
    logs = {"console": [], "pageerror": [], "requestfailed": [], "http4xx5xx": []}
    pg.on("console", lambda m: logs["console"].append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: logs["pageerror"].append(str(e)))
    pg.on("requestfailed", lambda r: logs["requestfailed"].append(r.url))
    pg.on("response", lambda r: logs["http4xx5xx"].append(f"{r.status} {r.url}") if r.status >= 400 else None)
    sep = "?" if "?" not in url else "&"
    pg.goto(url + sep + "cl=%d" % int(time.time()), wait_until="load")
    pg.wait_for_function("() => window.__V9__ && window.__V9__.ready === true", timeout=45000)
    pg.evaluate(HELPERS)
    out = {"label": label, "mode": mode, "viewport": vp, "dpr": dpr}
    prefix = f"chair-layer-{mode}-{label}"
    os.makedirs(EVID, exist_ok=True)
    shots = []

    def shot_canvas(name):
        png = pg.evaluate("() => window.__cl.canvas()")
        path = os.path.join(EVID, prefix + name)
        open(path, "wb").write(base64.b64decode(png.split(",", 1)[1]))
        shots.append(os.path.relpath(path, ROOT))
        return path

    def shot_page(name):
        path = os.path.join(EVID, prefix + name)
        pg.screenshot(path=path)
        shots.append(os.path.relpath(path, ROOT))
        return path

    # 0) 자동 착석 (frozen + 직접 스텝)
    pg.evaluate("() => { window.OfficeView.frozen = true; }")
    out["autoSteps"] = pg.evaluate("() => window.__cl.step(() => window.OfficeView.autoSeatAt.every(q => q.done) && window.__cl.allSeated(), 30000)")
    pg.evaluate("() => { const v = window.OfficeView; v.state.ui.bubbles = {}; v.state.ui.selected = null; v.renderer.draw(v.state); }")
    out["info"] = pg.evaluate("() => window.__cl.info()")
    out["modesDesks"] = pg.evaluate("() => window.__cl.modes()")

    # 1) 책상 8석
    out["deskChecks"] = pg.evaluate("(ids) => window.__cl.checks(ids)", ALL8)
    out["orderPickle"] = pg.evaluate("() => window.__cl.orderOf('ai_desk_1')")
    out["orderBoss"] = pg.evaluate("() => window.__cl.orderOf('ceo_desk_1')")
    canvas_path = shot_canvas("-canvas-seated.png")
    shot_page("-page-seated.png")
    snap = pg.evaluate("() => window.__cl.snapshot('pickle')")
    out["pickleUnit"] = snap["unit"]
    shots.append(crop_canvas(snap["png"], snap["unit"]["screen"], os.path.join(EVID, prefix + "-pickle-sit.png"), pad=75, scale=3))
    shots.append(crop_file(canvas_path, (660, 230, 1120, 540), os.path.join(EVID, prefix + "-ai-desks-2x.png"), scale=2))

    if mode == "live":
        out["served"] = pg.evaluate("""async () => {
            const man = await fetch('data/v9/cache-manifest.json', {cache:'no-store'}).then(r => r.json());
            const swr = await fetch('sw.js', {cache:'no-store'}).then(r => r.text());
            const cat = await fetch('data/v9/furniture-catalog.json', {cache:'no-store'}).then(r => r.json());
            const ren = await fetch('engine/renderer.js', {cache:'no-store'}).then(r => r.text());
            const off = await fetch('app/office.js', {cache:'no-store'}).then(r => r.text());
            const build = (swr.match(/const BUILD = '([0-9a-f]+)'/) || [])[1];
            const d1 = cat.defs.find(d => d.id === 'desk-ai-1').variants.SW;
            const ct = cat.defs.find(d => d.id === 'collab-table').variants.SW;
            let cacheKeys = [];
            const want = 'my-ai-office-pwa-v9-' + man.build;
            for (let i = 0; i < 80; i++) {
                try { cacheKeys = await caches.keys(); } catch (e) { cacheKeys = []; }
                if (cacheKeys.includes(want)) break;
                await new Promise(r => setTimeout(r, 250));
            }
            return { build, manifestBuild: man.build, manifestFiles: man.files.length, catalogVersion: cat.catalogVersion,
                     deskOrder: d1.order, collabOrder: ct.order,
                     deskCovers: d1.parts.filter(p => p.role === 'chair').map(p => p.coversSlots || null),
                     rendererRule: ren.includes('normalizeSeatGroupOrder'),
                     officeChairCover: off.includes('chairCoverPx'), cacheKeys };
        }""")

    # 2) 단체 회의 6석
    pg.evaluate("""() => { const v = window.OfficeView; v.setMeeting(true);
        window.__cl.step(() => Object.values(v.seatCtl.actors).every(a => a.mode === 'seated' && a.seatId && a.seatId.startsWith('collab_table')), 50000);
        v.state.ui.bubbles = {}; v.state.ui.selected = null; v.renderer.draw(v.state); }""")
    out["modesMeeting"] = pg.evaluate("() => window.__cl.modes()")
    out["meetChecks"] = pg.evaluate("(ids) => window.__cl.checks(ids)", MEET6)
    out["orderCollab"] = pg.evaluate("() => window.__cl.orderOf('collab_table')")
    meet_canvas = shot_canvas("-canvas-meeting.png")
    shots.append(crop_file(meet_canvas, (515, 325, 765, 505), os.path.join(EVID, prefix + "-meeting-zoom.png"), scale=4))

    # 3) 탕비실 스툴 2 + 정원 벤치 2 (회의 종료 → 원래 자리 복귀 뒤 4명을 옮겨 착석)
    pg.evaluate("""() => { const v = window.OfficeView; v.setMeeting(false);
        window.__cl.step(() => Object.values(v.seatCtl.actors).every(a => a.mode === 'seated' && a.seatId === v.world.map.assignments[a.id]), 50000); }""")
    for aid, sid in EXTRA_SEATS:
        pg.evaluate("""([aid, sid]) => { const v = window.OfficeView; const sc = v.seatCtl;
            sc.requestLeave(aid); window.__cl.step(() => sc.getActor(aid).mode === 'idle', 20000);
            sc.requestSit(aid, sid); window.__cl.step(() => sc.getActor(aid).mode === 'seated', 40000); }""", [aid, sid])
    pg.evaluate("() => { const v = window.OfficeView; v.state.ui.bubbles = {}; v.state.ui.selected = null; v.renderer.draw(v.state); }")
    out["modesExtras"] = pg.evaluate("() => window.__cl.modes()")
    out["extraChecks"] = pg.evaluate("(ids) => window.__cl.checks(ids)", ["gemini", "claude", "grok", "muse"])
    out["orderStool"] = pg.evaluate("() => window.__cl.orderOf('pantry_stool_1')")
    out["orderBench"] = pg.evaluate("() => window.__cl.orderOf('garden_bench_1')")
    extras_canvas = shot_canvas("-canvas-extras.png")
    shots.append(crop_file(extras_canvas, (180, 440, 360, 580), os.path.join(EVID, prefix + "-extras-pantry.png"), scale=5))
    shots.append(crop_file(extras_canvas, (330, 560, 800, 680), os.path.join(EVID, prefix + "-extras-garden.png"), scale=5))

    out["shots"] = shots
    out["errorSamples"] = {k: v[:5] for k, v in logs.items() if v}
    out["errorCount"] = {k: len(v) for k, v in logs.items()}
    b.close()
    return out


def static_checks():
    st = {}
    cat = json.load(open(os.path.join(ROOT, "data/v9/furniture-catalog.json"), encoding="utf-8"))
    st["catalogVersion"] = cat.get("catalogVersion")
    defs = {d["id"]: d for d in cat["defs"]}
    desk = {}
    for did in DESK_DEFS:
        v = defs[did]["variants"]["SW"]
        parts = {p["id"]: p for p in v["parts"]}
        desk[did] = {"order": v["order"],
                     "covers": {pid: parts[pid].get("coversSlots") for pid in ("chair-back", "chair-seat")}}
    st["desk"] = desk
    st["deskOrderOK"] = all(desk[d]["order"] == DESK_ORDER for d in DESK_DEFS)
    st["deskCoversOK"] = all(desk[d]["covers"] == {"chair-back": ["seat_1"], "chair-seat": ["seat_1"]} for d in DESK_DEFS)
    ct = defs["collab-table"]["variants"]["SW"]
    ct_parts = {p["id"]: p for p in ct["parts"]}
    st["collab"] = {"order": ct["order"],
                    "far": ct_parts["chairs-far"].get("coversSlots"), "near": ct_parts["chairs-near"].get("coversSlots")}
    st["collabOrderOK"] = ct["order"] == COLLAB_ORDER
    st["collabCoversOK"] = (st["collab"]["far"] == ["seat_tl", "seat_tr", "seat_l"]
                            and st["collab"]["near"] == ["seat_r", "seat_bl", "seat_br"])
    extras = {}
    for did in ("pantry-stool-1", "pantry-stool-2", "garden-bench-1", "garden-bench-2"):
        v = defs[did]["variants"]["SW"]
        extras[did] = {"order": v["order"], "covers": [p.get("coversSlots") for p in v["parts"]]}
    st["extras"] = extras
    st["extrasOK"] = all(e["order"] == ["stool", "actor:seat_1"] or e["order"] == ["bench", "actor:seat_1"] for e in extras.values()) \
        and all(e["covers"] == [["seat_1"]] for e in extras.values())
    # order rule: chair parts that cover a slot appear before that slot's actor in the catalog order
    def rule_ok(v):
        seat_order = [o[6:] for o in v["order"] if o.startswith("actor:")]
        pos = {o: i for i, o in enumerate(v["order"])}
        ok = True
        for p in v["parts"]:
            if p.get("role") != "chair":
                continue
            covers = p.get("coversSlots") or (v["slots"][0]["id"] if len(v["slots"]) == 1 else [])
            for sid in covers:
                if ("actor:" + sid) in pos and pos[p["id"]] > pos["actor:" + sid]:
                    ok = False
        return ok
    st["catalogRuleOK"] = all(rule_ok(d["variants"]["SW"]) for d in cat["defs"] if d["variants"]["SW"].get("slots"))
    ren = open(os.path.join(ROOT, "engine/renderer.js"), encoding="utf-8").read()
    st["rendererRule"] = ("export function normalizeSeatGroupOrder" in ren) and ("normalizeSeatGroupOrder(entries, grp.variant)" in ren)
    off = open(os.path.join(ROOT, "app/office.js"), encoding="utf-8").read()
    st["officeChairCover"] = ("res.chairCoverPx = chairCover" in off) and ("res.chairCoverPx === 0" in off)
    man = json.load(open(os.path.join(ROOT, "data/v9/cache-manifest.json"), encoding="utf-8"))
    swtxt = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()
    build = re.search(r"const BUILD = '([0-9a-f]+)'", swtxt).group(1)
    st["sw"] = {"build": build, "manifestBuild": man["build"], "match": build == man["build"], "files": len(man["files"])}
    return st


def live_http_checks():
    out = {}
    for path in ("data/v9/cache-manifest.json", "sw.js", "data/v9/furniture-catalog.json", "engine/renderer.js"):
        url = LIVE_URL + path + "?nocache=%d" % int(time.time())
        req = urllib.request.Request(url, headers={"Cache-Control": "no-cache", "User-Agent": "chair-layer-check"})
        with urllib.request.urlopen(req, timeout=30) as r:
            out[path] = r.read().decode("utf-8")
    man = json.loads(out["data/v9/cache-manifest.json"])
    cat = json.loads(out["data/v9/furniture-catalog.json"])
    swb = re.search(r"const BUILD = '([0-9a-f]+)'", out["sw.js"]).group(1)
    return {"manifestBuild": man["build"], "manifestFiles": len(man["files"]), "swBuild": swb,
            "buildMatch": swb == man["build"], "catalogVersion": cat.get("catalogVersion"),
            "rendererRule": "normalizeSeatGroupOrder" in out["engine/renderer.js"]}


def summarize(res, mode):
    checks = {}
    st = res.get("static") or {}
    if mode == "local":
        checks["static_catalog006"] = st.get("catalogVersion") == "v9-catalog-011"
        checks["static_deskOrder"] = st.get("deskOrderOK") is True
        checks["static_deskCovers"] = st.get("deskCoversOK") is True
        checks["static_collabOrder"] = st.get("collabOrderOK") is True
        checks["static_collabCovers"] = st.get("collabCoversOK") is True
        checks["static_extras"] = st.get("extrasOK") is True
        checks["static_catalogRule"] = st.get("catalogRuleOK") is True
        checks["static_rendererRule"] = st.get("rendererRule") is True
        checks["static_officeChairCover"] = st.get("officeChairCover") is True
        checks["static_swBuildMatchesManifest"] = st.get("sw", {}).get("match") is True and st.get("sw", {}).get("files") == 127
    for label in ("desktop", "mobile"):
        r = res[label]
        pre = f"{label}_"
        inf = r.get("info", {})
        checks[pre + "catalog006"] = inf.get("catalogVersion") == "v9-catalog-011" and inf.get("validationOK") is True

        def seat_group_ok(d):
            return (len(d) > 0 and all(v.get("pass") and v.get("pose") == "sit" and v.get("chairCoverPx") == 0
                                        and v.get("orderOK") is True and v.get("cycles") == 0
                                        and v.get("footExposurePx") == 0 and v.get("duplicateRender") == 0
                                        for v in d.values()))
        dk = r.get("deskChecks", {})
        checks[pre + "desks8Pass"] = len(dk) == 8 and seat_group_ok(dk)
        checks[pre + "pickleChairCover0"] = dk.get("pickle", {}).get("chairCoverPx") == 0 and abs(dk.get("pickle", {}).get("sitSinkPx", 0) - 30.42) <= 0.3
        mc = r.get("meetChecks", {})
        checks[pre + "meeting6Pass"] = len(mc) == 6 and seat_group_ok(mc)
        checks[pre + "meetingSeatIds"] = all(v.get("seatId", "").startswith("collab_table:") for v in mc.values())
        ec = r.get("extraChecks", {})
        checks[pre + "extras4Pass"] = len(ec) == 4 and seat_group_ok(ec)
        checks[pre + "extrasSeatIds"] = (ec.get("gemini", {}).get("seatId") == "pantry_stool_1:seat_1"
                                         and ec.get("claude", {}).get("seatId") == "pantry_stool_2:seat_1"
                                         and ec.get("grok", {}).get("seatId") == "garden_bench_1:seat_1"
                                         and ec.get("muse", {}).get("seatId") == "garden_bench_2:seat_1")
        # 렌더 순서 실측
        op = r.get("orderPickle") or {}
        idx = op.get("idx") or {}
        checks[pre + "deskRenderOrder"] = (idx.get("ai_desk_1:chair-back", 99) < idx.get("ai_desk_1:chair-seat", 99)
                                           < idx.get("actor:pickle", -1) < idx.get("ai_desk_1:desk", -1) < idx.get("ai_desk_1:keyboard", -1)
                                           < idx.get("ai_desk_1:monitor", -1))
        oc = r.get("orderCollab") or {}
        cidx = oc.get("idx") or {}
        far = [cidx.get("actor:" + a, -1) for a in ("pickle", "gpt", "gemini")]
        near = [cidx.get("actor:" + a, -1) for a in ("claude", "grok", "muse")]
        checks[pre + "collabRenderOrder"] = (0 <= cidx.get("collab_table:chairs-far", 99) < min(far, default=-1)
                                             and max(far) < cidx.get("collab_table:table", -1)
                                             < cidx.get("collab_table:chairs-near", -1) < min(near, default=-1))
        os_ = r.get("orderStool") or {}
        ob = r.get("orderBench") or {}
        checks[pre + "extrasRenderOrder"] = (list((os_.get("idx") or {}).values()) == sorted((os_.get("idx") or {}).values())
                                             and len(os_.get("idx") or {}) == 2
                                             and list((ob.get("idx") or {}).values()) == sorted((ob.get("idx") or {}).values())
                                             and len(ob.get("idx") or {}) == 2)
        checks[pre + "errors0"] = all(c == 0 for c in r.get("errorCount", {}).values())
        if mode == "live":
            sv = r.get("served", {})
            checks[pre + "liveBuild"] = sv.get("build") == sv.get("manifestBuild") == res["http"]["manifestBuild"] \
                and sv.get("manifestFiles") == res["http"]["manifestFiles"]
            checks[pre + "liveCatalog006"] = sv.get("catalogVersion") == "v9-catalog-011" == res["http"]["catalogVersion"]
            checks[pre + "liveOrders"] = sv.get("deskOrder") == DESK_ORDER and sv.get("collabOrder") == COLLAB_ORDER \
                and sv.get("deskCovers") == [["seat_1"], ["seat_1"]]
            checks[pre + "liveCode"] = sv.get("rendererRule") is True and sv.get("officeChairCover") is True \
                and res["http"]["rendererRule"] is True
            checks[pre + "swCache"] = f"my-ai-office-pwa-v9-{sv.get('manifestBuild')}" in sv.get("cacheKeys", [])
    res["checks"] = checks
    res["ok"] = all(checks.values())


def main():
    mode = "live" if "--live" in sys.argv else "local"
    os.makedirs(EVID, exist_ok=True)
    res = {"mode": mode, "build": re.search(r"const BUILD = '([0-9a-f]+)'",
                                              open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()).group(1),
           "ts": time.strftime("%Y-%m-%d %H:%M:%S")}
    if mode == "local":
        res["static"] = static_checks()
    else:
        res["http"] = live_http_checks()
    srv = None
    if mode == "local":
        srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"],
                               cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.2)
    try:
        with sync_playwright() as p:
            url = (BASE + "/index.html") if mode == "local" else LIVE_URL
            res["desktop"] = run_session(p, url, "desktop", {"width": 1280, "height": 1000}, 1, False, mode)
            res["mobile"] = run_session(p, url, "mobile", {"width": 390, "height": 844}, 2, True, mode)
    finally:
        if srv:
            srv.terminate()
    summarize(res, mode)
    fname = "chair-layer-test-results.json" if mode == "local" else "chair-layer-live-check.json"
    with open(os.path.join(EVID, fname), "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)
    print("mode", mode, "ok", res["ok"], "build", res["build"])
    if mode == "local":
        st = res["static"]
        print(" static catalog", st["catalogVersion"], "deskOrder", st["deskOrderOK"], "collabOrder", st["collabOrderOK"],
              "covers", st["deskCoversOK"], st["collabCoversOK"], "extras", st["extrasOK"], "rule", st["catalogRuleOK"],
              "renderer", st["rendererRule"], "office", st["officeChairCover"], "sw", st["sw"])
    for k, v in res["checks"].items():
        if not v:
            print("FAIL", k)
    print("checks", sum(1 for v in res["checks"].values() if v), "/", len(res["checks"]))
    for label in ("desktop", "mobile"):
        r = res[label]
        print(label, "desks", {k: (v["pass"], v["chairCoverPx"], v["footExposurePx"], v["orderOK"]) for k, v in r["deskChecks"].items()},
              "meet", {k: (v["pass"], v["chairCoverPx"], v["footExposurePx"], v["orderOK"]) for k, v in r["meetChecks"].items()},
              "extras", {k: (v["pass"], v["chairCoverPx"], v["footExposurePx"], v["orderOK"]) for k, v in r["extraChecks"].items()},
              "errors", r["errorCount"])
    if not res["ok"]:
        sys.exit(1)


if __name__ == "__main__":
    main()

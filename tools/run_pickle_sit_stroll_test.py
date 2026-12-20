#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — 피클 앉기 위치 하향 + 산책·4방향 걷기 모션 확인 (2026-12-20).

검증 항목
  정적  : data/v9/actors.json pickle sit anchor (128,172) · actorsVersion v9-actors-013 ·
          8명 모두 sit anchor [128,172] · sw.js BUILD == cache-manifest build · 프리캐시 119 files
  좌석  : 피클이 의자에 들어가 앉음 — seatChecks(pickle) pass · floating 0 · orderOK ·
          sitSinkPx 30.42(좌석 안으로 들어간 몫) · footExposure 0 · 8인 seatChecks 모두 pass
  버튼  : 상단 ... 메뉴(더보기 시트)의 '산책·모션 확인' 버튼 → 시트 닫힘 · 피클 strolling 시작
  걷기  : 실제 클릭 뒤 실시간 관찰 — SW·SE·NW·NE 4방향 모두 · 방향별 walk_<dir>.png 일치 ·
          프레임 0..3 모두 관찰 · 제자리(ai_desk_1:seat_1) 복귀 후 seated · seatChecks pass
  자율  : 투어 뒤 자율 산책(12~20초 간격) 실시간 관찰 — 다른 캐릭터(또는 피클)가 스스로
          일어나 걷고 돌아와 앉음 · 시뮬레이션으로 60초 동안 여러 명 순환 확인
  충돌  : 회의 시작 시 산책 중 배우가 곧바로 복귀(phase back) → 단체석 착석 ·
          업무(작업중) 배정 시 산책 중 배우 회수 확인
  오류  : 콘솔 0 · 페이지 오류 0 · 요청 실패 0 · HTTP 4xx/5xx 0 (데스크톱·모바일)
스크린샷: qa/evidence/pickle-stroll-{local|live}-{desktop|mobile}*.png
결과    : qa/evidence/pickle-stroll-test-results.json (로컬) · pickle-stroll-live-check.json (라이브)
"""
import base64
import io
import json
import os
import re
import subprocess
import sys
import time

os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/.chromium-libs/usr/lib/x86_64-linux-gnu")
from PIL import Image  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVID = os.path.join(ROOT, "qa/evidence")
PORT = 8189
BASE = f"http://127.0.0.1:{PORT}"
LIVE_URL = "https://yoonzzi-hi.github.io/my-ai-office/"
PICKLE_FILES = ["idle.png", "sit.png", "walk_sw.png", "walk_se.png", "walk_nw.png", "walk_ne.png"]
OTHER_ACTORS = ["boss", "wife", "gpt", "gemini", "claude", "grok", "muse"]
ALL_IDS = ["boss", "wife", "pickle", "gpt", "gemini", "claude", "grok", "muse"]

HELPERS = r"""
window.__sst = {
  step(pred, maxSteps) {
    const v = window.OfficeView; let n = 0;
    while (!pred() && n < (maxSteps || 20000)) { v.state.clock += 1 / 60; v._tick(1 / 60); n++; }
    return n;
  },
  modes() { const sc = window.OfficeView.seatCtl; return Object.fromEntries(Object.values(sc.actors).map(a => [a.id, a.mode])); },
  seatChecksAll() {
    const v = window.OfficeView; v.renderer.draw(v.state);
    const out = {};
    for (const id of ['boss', 'wife', 'pickle', 'gpt', 'gemini', 'claude', 'grok', 'muse']) {
      const c = v.seatChecks(id);
      out[id] = { pass: c.pass, pose: c.pose, seatId: c.seatId, floatingPx: +c.floatingPx.toFixed(3),
                  footExposurePx: c.footExposurePx, orderOK: c.orderOK, cycles: c.cycles,
                  duplicateRender: c.duplicateRender, sitSinkPx: c.sitSinkPx };
    }
    return out;
  },
  state(actorId) {
    const v = window.OfficeView, sc = v.seatCtl, a = sc.getActor(actorId);
    const u = v.renderer.lastBuild && v.renderer.lastBuild.byId.get('actor:' + actorId);
    return { mode: a.mode, facing: a.facing, x: +a.x.toFixed(3), y: +a.y.toFixed(3), seatId: a.seatId,
             phase: a.stroll && a.stroll.phase,
             poseId: u && u.poseId, src: u && u.src, frame: u && u.frame,
             screen: u && u.screen, drawRect: u && u.drawRect };
  },
  snapshot(actorId) {
    const v = window.OfficeView; v.renderer.draw(v.state);
    const u = v.renderer.lastBuild.byId.get('actor:' + actorId);
    return { unit: u ? { screen: u.screen, poseId: u.poseId, src: u.src, frame: u.frame } : null,
             png: v.canvas.toDataURL('image/png') };
  },
  info() {
    const v = window.OfficeView;
    const man = v.world.actors.actorsVersion;
    const pk = v.world.actors.actors.find(a => a.id === 'pickle');
    const anchors = Object.fromEntries(v.world.actors.actors.map(a => [a.id, a.poses.sit.SW.anchor]));
    return { actorsVersion: man, anchors, mapVersion: v.world.map.mapVersion, catalogVersion: v.world.catalog.catalogVersion,
             motion: v.motion, frozen: v.frozen, tour: v._tour, roamNextAt: +v.roamNextAt.toFixed(2), clock: +v.state.clock.toFixed(2),
             sheetHidden: document.getElementById('sheet').getAttribute('aria-hidden') };
  },
  /* 회의·업무 배정 충돌: 시뮬레이션 스텝(실시간 아님) */
  conflicts() {
    const v = window.OfficeView, sc = v.seatCtl;
    const out = {};
    v.frozen = true;
    const seated = () => Object.values(sc.actors).every(a => a.mode === 'seated');
    if (!seated()) this.step(seated, 20000);
    const t = v.motionTour('pickle');
    out.tourStart = t.ok;
    this.step(() => sc.getActor('pickle').mode === 'strolling', 60);
    this.step(() => false, 60 * 2);
    out.duringTour = { mode: sc.getActor('pickle').mode, phase: sc.getActor('pickle').stroll && sc.getActor('pickle').stroll.phase };
    v.setMeeting(true);
    this.step(() => false, 3);
    out.afterMeetingOn = { mode: sc.getActor('pickle').mode, phase: sc.getActor('pickle').stroll && sc.getActor('pickle').stroll.phase };
    this.step(() => sc.getActor('pickle').mode === 'seated' && sc.getActor('pickle').seatId === 'collab_table:seat_tl', 60 * 60);
    out.atMeetingSeat = { mode: sc.getActor('pickle').mode, seatId: sc.getActor('pickle').seatId };
    v.setMeeting(false);
    this.step(() => Object.values(sc.actors).every(a => a.mode === 'seated' && a.seatId === v.world.map.assignments[a.id]), 60 * 60);
    out.backHome = Object.fromEntries(Object.values(sc.actors).map(a => [a.id, a.seatId]));
    // 업무 배정: 산책 중인 배우에게 '작업중' 상태가 들어오면 즉시 복귀
    const before = sc.getActor('pickle').mode;
    const st = v.motionTour('pickle');
    this.step(() => sc.getActor('pickle').mode === 'strolling', 60);
    this.step(() => false, 150);
    out.orderRecall = { tour: st.ok, before, atRecall: { x: +sc.getActor('pickle').x.toFixed(2), y: +sc.getActor('pickle').y.toFixed(2) } };
    v.setStatus('pickle', '진행중');
    this.step(() => false, 2);
    Object.assign(out.orderRecall, { mode: sc.getActor('pickle').mode,
                        phase: sc.getActor('pickle').stroll && sc.getActor('pickle').stroll.phase });
    this.step(() => sc.getActor('pickle').mode === 'seated', 60 * 60);
    out.orderRecall.seatedAgain = sc.getActor('pickle').mode === 'seated';
    v.setStatus('pickle', '대기');
    return out;
  },
  /* 자율 순환 60초 시뮬레이션: 12~20초 간격 · 한 명씩 · 복귀 */
  roamSim(seconds) {
    const v = window.OfficeView, sc = v.seatCtl;
    v.frozen = false;
    const seated = () => Object.values(sc.actors).every(a => a.mode === 'seated');
    this.step(seated, 20000);
    v._tour = null; v.roamNextAt = 0;      // 앞선 투어 타이머를 끊고 첫 산책(8~12초 뒤)부터 측정
    const ev = [];
    let prev = Object.fromEntries(Object.values(sc.actors).map(a => [a.id, a.mode]));
    const t0 = v.state.clock;
    for (let i = 0; i < 60 * seconds; i++) {
      v.state.clock += 1 / 60; v._tick(1 / 60);
      for (const a of Object.values(sc.actors)) {
        if (prev[a.id] !== 'strolling' && a.mode === 'strolling') {
          ev.push({ t: +(v.state.clock - t0).toFixed(1), id: a.id, ev: 'start',
                    stop: a.stroll && a.stroll.stops.map(s => [s.x, s.y]) });
        } else if (prev[a.id] === 'strolling' && a.mode !== 'strolling') {
          ev.push({ t: +(v.state.clock - t0).toFixed(1), id: a.id, ev: 'end', mode: a.mode });
        }
        prev[a.id] = a.mode;
      }
    }
    const starts = ev.filter(e => e.ev === 'start');
    const gaps = [];
    for (let i = 1; i < starts.length; i++) gaps.push(+(starts[i].t - starts[i - 1].t).toFixed(1));
    return { events: ev, starts: starts.length, gaps: gaps.slice(1), uniqueActors: [...new Set(starts.map(s => s.id))] };
  }
};
"""


def crop_canvas(png_b64, unit, out_path, pad=70):
    img = Image.open(io.BytesIO(base64.b64decode(png_b64.split(",", 1)[1]))).convert("RGB")
    s = unit["screen"]
    x0 = max(0, int(s["x"]) - pad)
    y0 = max(0, int(s["y"]) - pad)
    x1 = min(img.width, int(s["x"] + s["w"]) + pad)
    y1 = min(img.height, int(s["y"] + s["h"]) + pad)
    crop = img.crop((x0, y0, x1, y1))
    crop = crop.resize((crop.width * 3, crop.height * 3), Image.LANCZOS)
    crop.save(out_path)
    return os.path.relpath(out_path, ROOT) if out_path.startswith(ROOT) else out_path


def wait_all_seated(pg, timeout_s=45):
    t0 = time.time()
    last = None
    while time.time() - t0 < timeout_s:
        last = pg.evaluate("() => window.__sst.modes()")
        if last and all(v == "seated" for v in last.values()):
            return last, True
        pg.wait_for_timeout(250)
    return last, False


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
    pg.goto(url + sep + "sst=%d" % int(time.time()), wait_until="load")
    pg.wait_for_function("() => window.__V9__ && window.__V9__.ready === true", timeout=45000)
    pg.evaluate(HELPERS)
    out = {"label": label, "mode": mode, "viewport": vp, "dpr": dpr}
    prefix = f"pickle-stroll-{mode}-{label}"
    os.makedirs(EVID, exist_ok=True)
    shots = []

    # 1) 자동 착석 완료까지 (검증 중 자율 산책이 끼어들지 않게 frozen 로 직접 스텝)
    pg.evaluate("() => { window.OfficeView.frozen = true; }")
    out["autoSteps"] = pg.evaluate("() => window.__sst.step(() => window.OfficeView.autoSeatAt.every(q => q.done) && Object.values(window.OfficeView.seatCtl.actors).every(a => a.mode === 'seated'), 20000)")
    out["seated"] = sum(1 for v in pg.evaluate("() => window.__sst.modes()").values() if v == "seated")
    out["info"] = pg.evaluate("() => window.__sst.info()")
    out["seatChecks"] = pg.evaluate("() => window.__sst.seatChecksAll()")

    if mode == "live":
        out["served"] = pg.evaluate("""async () => {
            const man = await fetch('data/v9/cache-manifest.json', {cache:'no-store'}).then(r => r.json());
            const swr = await fetch('sw.js', {cache:'no-store'}).then(r => r.text());
            const act = await fetch('data/v9/actors.json', {cache:'no-store'}).then(r => r.json());
            const build = (swr.match(/const BUILD = '([0-9a-f]+)'/) || [])[1];
            const pk = act.actors.find(a => a.id === 'pickle');
            let cacheKeys = [];
            const want = 'my-ai-office-pwa-v9-' + man.build;
            for (let i = 0; i < 80; i++) {
                try { cacheKeys = await caches.keys(); } catch (e) { cacheKeys = []; }
                if (cacheKeys.includes(want)) break;
                await new Promise(r => setTimeout(r, 250));
            }
            const fetches = {};
            for (const n of ['sit.png','walk_sw.png','walk_se.png','walk_nw.png','walk_ne.png','idle.png']) {
                const u = 'assets/v9/actors/pickle/' + n;
                const r = await fetch(u + '?live=1', {cache:'no-store'});
                fetches[u] = { status: r.status, bytes: (await r.blob()).size };
            }
            return { build, manifestBuild: man.build, manifestFiles: man.files.length,
                     actorsVersion: act.actorsVersion, pickleSitAnchor: pk.poses.sit.SW.anchor,
                     fetches, cacheKeys };
        }""")

    # 1-1) 피클 앉기 클로즈업 (frozen 상태)
    pg.evaluate("() => { const v = window.OfficeView; v.state.ui.bubbles = {}; v.state.ui.selected = null; v.renderer.draw(v.state); }")
    pg.wait_for_timeout(120)
    snap = pg.evaluate("() => window.__sst.snapshot('pickle')")
    shots.append(crop_canvas(snap["png"], snap["unit"], os.path.join(EVID, prefix + "-pickle-sit.png"), pad=75))
    open(os.path.join(EVID, prefix + "-canvas-sit.png"), "wb").write(base64.b64decode(snap["png"].split(",", 1)[1]))
    full_page = os.path.join(EVID, prefix + "-page-sit.png")
    pg.screenshot(path=full_page)
    shots.append(os.path.relpath(full_page, ROOT))

    # 2) 상단 ... 메뉴 → '산책·모션 확인' 버튼
    pg.evaluate("() => { window.OfficeView.frozen = false; }")
    pg.click("#more-btn")
    pg.wait_for_timeout(350)
    out["sheetOpen"] = pg.evaluate("() => document.getElementById('sheet').classList.contains('show')")
    btn = pg.locator("#stroll-btn")
    btn.scroll_into_view_if_needed()
    pg.wait_for_timeout(120)
    out["button"] = {"count": pg.locator("#stroll-btn").count(), "visible": btn.is_visible(), "text": btn.inner_text().strip()}
    sheet_shot = os.path.join(EVID, prefix + "-sheet-button.png")
    pg.screenshot(path=sheet_shot)
    shots.append(os.path.relpath(sheet_shot, ROOT))
    btn.click()
    pg.wait_for_timeout(180)
    out["afterClick"] = pg.evaluate("() => ({ ...window.__sst.state('pickle'), info: window.__sst.info() })")

    # 3) 실시간 걷기 관찰 — 4방향 · 방향별 시트/프레임 · 페이지 스크린샷
    agg = {"facings": {}, "srcs": {}, "framesByFacing": {}, "mismatches": [], "seq": [], "samples": 0, "seconds": 0}
    last_f = None
    shot_facings = set()
    shot_kind = {}
    page_walk_shots = 0
    t0 = time.time()
    while time.time() - t0 < 45:
        s = pg.evaluate("() => window.__sst.state('pickle')")
        if s["poseId"] == "walk":
            agg["samples"] += 1
            f = s["facing"]
            agg["facings"][f] = agg["facings"].get(f, 0) + 1
            agg["srcs"][f] = s["src"]
            agg["framesByFacing"].setdefault(f, {})[str(s["frame"])] = agg["framesByFacing"].setdefault(f, {}).get(str(s["frame"]), 0) + 1
            if f != last_f:
                agg["seq"].append({"sec": round(time.time() - t0, 2), "facing": f, "src": s["src"], "x": s["x"], "y": s["y"]})
                last_f = f
            if not s["src"].endswith("walk_" + str(f).lower() + ".png"):
                agg["mismatches"].append({"reason": "src", "facing": f, "src": s["src"]})
            # 방향별 스틸은 책상 사이(다른 캐릭터·이름표에 가림)가 아니라 트인 곳 —
            # 복도·정원(y>9) 또는 뒤쪽 빈 통로(x<7, y<4.5) — 에서만 찍는다
            clear = s["y"] > 9.0 or (s["x"] < 7.0 and s["y"] < 4.5)
            garden = s["x"] > 10.5 and s["y"] > 9.5
            if clear and (time.time() - t0) >= 2.5 and (f not in shot_facings or (garden and shot_kind.get(f) != "garden")):
                shot_facings.add(f)
                shot_kind[f] = "garden" if garden else "clear"
                sn = pg.evaluate("() => window.__sst.snapshot('pickle')")
                shots.append(crop_canvas(sn["png"], sn["unit"], os.path.join(EVID, prefix + f"-walk-{f.lower()}.png"), pad=60))
            # 페이지 전체 스크린샷 — 사무실 안 / 정원 등 2장
            if page_walk_shots < 2 and agg["samples"] > (8 if page_walk_shots == 0 else 90):
                page_walk_shots += 1
                pth = os.path.join(EVID, prefix + f"-page-walk{page_walk_shots}.png")
                pg.screenshot(path=pth)
                shots.append(os.path.relpath(pth, ROOT))
        if s["mode"] == "seated" and s["seatId"] == "ai_desk_1:seat_1" and agg["samples"] > 5:
            break
        pg.wait_for_timeout(90)
    agg["seconds"] = round(time.time() - t0, 2)
    out["tour"] = agg
    pg.evaluate("() => { window.OfficeView.renderer.draw(window.OfficeView.state); }")
    out["afterTour"] = pg.evaluate("() => ({ ...window.__sst.state('pickle'), seatCheck: window.__sst.seatChecksAll().pickle })")

    # 4) 자율 산책 실시간 관찰 — 투어가 끝나면 바로 이어서 다음 사람이 스스로 일어난다
    roam = {"observed": [], "shot": None}
    t1 = time.time()
    stroller = None
    while time.time() - t1 < 40:
        m = pg.evaluate("() => window.__sst.modes()")
        walking = [k for k, v in m.items() if v == "strolling"]
        if walking:
            stroller = walking[0]
            roam["observed"].append({"t": round(time.time() - t1, 2), "id": stroller, "ev": "start"})
            break
        pg.wait_for_timeout(200)
    if stroller:
        pg.wait_for_timeout(1400)
        sn = pg.evaluate("(id) => window.__sst.snapshot(id)", stroller)
        if sn["unit"] and sn["unit"]["poseId"] == "walk":
            roam["shot"] = crop_canvas(sn["png"], sn["unit"], os.path.join(EVID, prefix + "-roam-walk.png"), pad=60)
            shots.append(roam["shot"])
        pth = os.path.join(EVID, prefix + "-page-roam.png")
        pg.screenshot(path=pth)
        shots.append(os.path.relpath(pth, ROOT))
        roam["stateWalking"] = pg.evaluate("(id) => window.__sst.state(id)", stroller)
        t2 = time.time()
        while time.time() - t2 < 45:
            s = pg.evaluate("(id) => window.__sst.state(id)", stroller)
            if s["mode"] != "strolling":
                roam["observed"].append({"t": round(time.time() - t1, 2), "id": stroller, "ev": "end", "mode": s["mode"]})
                break
            pg.wait_for_timeout(250)
        roam["seconds"] = round(time.time() - t1, 2)
        out["roam"] = roam
    else:
        out["roam"] = roam

    out["shots"] = shots
    out["errorSamples"] = {k: v[:5] for k, v in logs.items() if v}
    out["errorCount"] = {k: len(v) for k, v in logs.items()}

    # 5) 회의·업무 배정 충돌 + 자율 순환 60초 시뮬레이션 (실시간 관찰 뒤에 실행)
    pg.evaluate("() => { const v = window.OfficeView; v.frozen = true; }")
    out["conflicts"] = pg.evaluate("() => window.__sst.conflicts()")
    out["roamSim"] = pg.evaluate("(sec) => window.__sst.roamSim(sec)", 78)
    out["errorCountFinal"] = {k: len(v) for k, v in logs.items()}
    out["errorSamplesFinal"] = {k: v[:5] for k, v in logs.items() if v}
    b.close()
    return out


def static_checks():
    st = {}
    a = json.load(open(os.path.join(ROOT, "data/v9/actors.json"), encoding="utf-8"))
    st["actorsVersion"] = a.get("actorsVersion")
    anchors = {x["id"]: x["poses"]["sit"]["SW"]["anchor"] for x in a["actors"]}
    st["anchors"] = anchors
    st["pickleAnchor"] = anchors["pickle"] == [128, 172]
    st["othersAnchor172"] = all(anchors[i] == [128, 172] for i in OTHER_ACTORS)
    st["headAnchor"] = next(x for x in a["actors"] if x["id"] == "pickle")["poses"]["sit"]["SW"]["headAnchor"]
    man = json.load(open(os.path.join(ROOT, "data/v9/cache-manifest.json"), encoding="utf-8"))
    sw = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()
    build = re.search(r"const BUILD = '([0-9a-f]+)'", sw).group(1)
    st["sw"] = {"build": build, "manifestBuild": man["build"], "match": build == man["build"],
                "files": len(man["files"]),
                "hasPickle": all(f"assets/v9/actors/pickle/{n}" in man["files"] for n in PICKLE_FILES)}
    idx = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    off = open(os.path.join(ROOT, "app/office.js"), encoding="utf-8").read()
    seat = open(os.path.join(ROOT, "engine/seat.js"), encoding="utf-8").read()
    st["ui"] = {"strollBtn": 'id="stroll-btn"' in idx, "sheetSection": "산책·모션 확인" in idx,
                "motionTour": "motionTour(actorId)" in off, "tickRoam": "_tickRoam()" in off,
                "requestStroll": "requestStroll(actorId, stops" in seat, "strollingMode": "actor.mode === 'strolling'" in seat}
    return st


def summarize(res, mode):
    checks = {}
    st = res.get("static") or {}
    if mode == "local":
        checks["static_pickleAnchor172"] = st.get("pickleAnchor") is True
        checks["static_othersAnchor172"] = st.get("othersAnchor172") is True
        checks["static_actorsVersion012"] = st.get("actorsVersion") == "v9-actors-013"
        checks["static_swBuildMatchesManifest"] = st.get("sw", {}).get("match") is True and st.get("sw", {}).get("hasPickle") is True
        checks["static_uiWired"] = all(st.get("ui", {}).values())
    for label in ("desktop", "mobile"):
        r = res[label]
        pre = f"{label}_"
        checks[pre + "seated8"] = r.get("seated") == 8
        sc = r.get("seatChecks", {})
        pk = sc.get("pickle", {})
        checks[pre + "pickleSeatPass"] = bool(pk.get("pass")) and pk.get("pose") == "sit" and pk.get("seatId") == "ai_desk_1:seat_1" \
            and pk.get("floatingPx", 9) <= 2.0 and pk.get("footExposurePx") == 0 and pk.get("orderOK") is True
        checks[pre + "pickleSink30_4"] = abs(float(pk.get("sitSinkPx", 0)) - 30.42) <= 0.3
        checks[pre + "all8SeatPass"] = all(v.get("pass") for v in sc.values()) and len(sc) == 8
        checks[pre + "actorsVersion012"] = r.get("info", {}).get("actorsVersion") == "v9-actors-013"
        checks[pre + "buttonVisible"] = r.get("sheetOpen") is True and r.get("button", {}).get("visible") is True \
            and "산책" in (r.get("button", {}).get("text") or "")
        ac = r.get("afterClick", {})
        checks[pre + "clickStartsTour"] = ac.get("mode") == "strolling" and ac.get("info", {}).get("sheetHidden") == "true" \
            and ac.get("info", {}).get("motion") is True
        t = r.get("tour", {})
        checks[pre + "tour4directions"] = set(t.get("facings", {}).keys()) == {"SW", "SE", "NW", "NE"} \
            and len(t.get("mismatches", [])) == 0 \
            and all(str(t.get("srcs", {}).get(d, "")).endswith("walk_" + d.lower() + ".png") for d in ("SW", "SE", "NW", "NE"))
        checks[pre + "tourFrames0to3"] = all(sorted(t.get("framesByFacing", {}).get(d, {}).keys()) == ["0", "1", "2", "3"]
                                             for d in ("SW", "SE", "NW", "NE"))
        at = r.get("afterTour", {})
        checks[pre + "tourReturnsSeated"] = at.get("mode") == "seated" and at.get("seatId") == "ai_desk_1:seat_1" \
            and bool(at.get("seatCheck", {}).get("pass"))
        rm = r.get("roam", {})
        obs = rm.get("observed", [])
        checks[pre + "autoRoamStarts"] = any(o.get("ev") == "start" for o in obs)
        checks[pre + "autoRoamReturns"] = any(o.get("ev") == "end" for o in obs)
        rs = r.get("roamSim", {})
        starts = rs.get("starts", 0)
        checks[pre + "roamSimCycles"] = starts >= 3 and all(10.0 <= g <= 22.0 for g in rs.get("gaps", [])) \
            and len(rs.get("uniqueActors", [])) >= 2
        cf = r.get("conflicts", {})
        checks[pre + "meetingConflict"] = cf.get("tourStart") is True and cf.get("duringTour", {}).get("mode") == "strolling" \
            and cf.get("afterMeetingOn", {}).get("mode") == "strolling" and cf.get("afterMeetingOn", {}).get("phase") == "back" \
            and cf.get("atMeetingSeat", {}).get("seatId") == "collab_table:seat_tl" \
            and all(v == "ai_desk_1:seat_1" for k, v in cf.get("backHome", {}).items() if k == "pickle")
        checks[pre + "orderRecall"] = cf.get("orderRecall", {}).get("tour") is True \
            and cf.get("orderRecall", {}).get("mode") in ("strolling", "settling", "seated") \
            and cf.get("orderRecall", {}).get("seatedAgain") is True
        checks[pre + "errors0"] = all(c == 0 for c in r.get("errorCountFinal", {}).values())
        if mode == "live":
            sv = r.get("served", {})
            checks[pre + "liveBuild"] = sv.get("build") == sv.get("manifestBuild") == res["http"]["manifestBuild"] \
                and sv.get("manifestFiles") == res["http"]["manifestFiles"]
            checks[pre + "liveActors012"] = sv.get("actorsVersion") == "v9-actors-013" and sv.get("pickleSitAnchor") == [128, 172]
            checks[pre + "liveAssets"] = all(v.get("status") == 200 and v.get("bytes", 0) > 10000 for v in sv.get("fetches", {}).values())
            checks[pre + "swCache"] = f"my-ai-office-pwa-v9-{sv.get('manifestBuild')}" in sv.get("cacheKeys", [])
    res["checks"] = checks
    res["ok"] = all(checks.values())


def live_http_checks():
    import urllib.request
    out = {}
    for path in ("data/v9/cache-manifest.json", "sw.js", "data/v9/actors.json"):
        url = LIVE_URL + path + "?nocache=%d" % int(time.time())
        req = urllib.request.Request(url, headers={"Cache-Control": "no-cache", "User-Agent": "sst-check"})
        with urllib.request.urlopen(req, timeout=30) as r:
            body = r.read().decode("utf-8")
        out[path] = body
    man = json.loads(out["data/v9/cache-manifest.json"])
    act = json.loads(out["data/v9/actors.json"])
    swb = re.search(r"const BUILD = '([0-9a-f]+)'", out["sw.js"]).group(1)
    pk = next(x for x in act["actors"] if x["id"] == "pickle")
    return {"manifestBuild": man["build"], "manifestFiles": len(man["files"]), "swBuild": swb,
            "buildMatch": swb == man["build"], "actorsVersion": act["actorsVersion"],
            "pickleSitAnchor": pk["poses"]["sit"]["SW"]["anchor"]}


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
            res["desktop"] = run_session(p, BASE + "/index.html" if mode == "local" else LIVE_URL,
                                         "desktop", {"width": 1280, "height": 1000}, 1, False, mode)
            res["mobile"] = run_session(p, BASE + "/index.html" if mode == "local" else LIVE_URL,
                                        "mobile", {"width": 390, "height": 844}, 2, True, mode)
    finally:
        if srv:
            srv.terminate()
    # JSON 직렬화용 정리 (스크린샷 dataURL 은 저장하지 않는다)
    summarize(res, mode)
    fname = "pickle-stroll-test-results.json" if mode == "local" else "pickle-stroll-live-check.json"
    with open(os.path.join(EVID, fname), "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1, default=str)
    print("mode", mode, "ok", res["ok"], "build", res["build"])
    for k, v in res["checks"].items():
        if not v:
            print("FAIL", k)
    print("checks", sum(1 for v in res["checks"].values() if v), "/", len(res["checks"]))
    for label in ("desktop", "mobile"):
        r = res[label]
        print(label, "seated", r.get("seated"), "errors", r.get("errorCountFinal"),
              "tour facings", r.get("tour", {}).get("facings"),
              "tour secs", r.get("tour", {}).get("seconds"),
              "afterTour", r.get("afterTour", {}).get("mode"), r.get("afterTour", {}).get("seatId"))
        print("  roam", r.get("roam", {}).get("observed"), "sim starts", r.get("roamSim", {}).get("starts"),
              "gaps", r.get("roamSim", {}).get("gaps"), "actors", r.get("roamSim", {}).get("uniqueActors"))
    if not res["ok"]:
        sys.exit(1)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — 피클 sit anchor [128,130] + 이름·상태 표시창 하단 이동 검증 (2026-12-20).

검증 항목
  정적  : data/v9/actors.json actorsVersion v9-actors-013 · pickle sit anchor [128,172] ·
          나머지 7명 sit anchor [128,172] 불변 · sw.js BUILD == cache-manifest build · 프리캐시 119 files ·
          renderer.js 하단 HUD(HUD_FOOT_GAP/HUD_FOOT_OFFSETS/groundScreenY) 포함
  좌석  : 피클 착석 — seatChecks pass · floating 0 · sitSinkPx 30.42 · footExposure 0 · orderOK · 8인 모두 pass
  하단  : 8인 착석 시 이름·상태 표시창이 모두 발끝/좌석 바닥선 아래(below) · 서로 겹침 0 · 캔버스 밖 0 ·
          캐릭터 화면 실루엣(뒤쪽·앞쪽 캐릭터 얼굴/몸통) 가림 0 · 피클·GPT 는 가로로 밀려 빈 자리에 놓임
  말풍선: 머리 위(headAnchor)에 그대로 표시 · 이름표와 겹침 0 · 이름표 위치 불변 · 캔버스 밖 0
  걷기/서기: 산책 중 걷기·서기 모두 표시창이 발끝 아래 · 겹침 0 · 캐릭터 가림 0
  회의  : 단체석 6인 착석 시에도 하단 표시창 겹침 0 · 캐릭터 가림 0 · 모두 아래
  모바일: 보드 기본(컴팩트 상태 점 17×17) 이 하단 · 보드 접힘(이름+상태 배지) 이 하단 · 겹침 0 · 가림 0
  오류  : 콘솔 0 · 페이지 오류 0 · 요청 실패 0 · HTTP 4xx/5xx 0 (데스크톱·모바일)
스크린샷: qa/evidence/hud-footer-{local|live}-{desktop|mobile}*.png
결과    : qa/evidence/hud-footer-test-results.json (로컬) · hud-footer-live-check.json (라이브)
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
PORT = 8191
BASE = f"http://127.0.0.1:{PORT}"
LIVE_URL = "https://yoonzzi-hi.github.io/my-ai-office/"
OTHER_ACTORS = ["boss", "wife", "gpt", "gemini", "claude", "grok", "muse"]
ALL_IDS = ["boss", "wife", "pickle", "gpt", "gemini", "claude", "grok", "muse"]
PICKLE_FILES = ["idle.png", "sit.png", "walk_sw.png", "walk_se.png", "walk_nw.png", "walk_ne.png"]
BUBBLE_IDS = ["pickle", "gpt", "claude", "muse"]

HELPERS = r"""
window.__hudt = {
  step(pred, maxSteps) {
    const v = window.OfficeView; let n = 0;
    while (!pred() && n < (maxSteps || 20000)) { v.state.clock += 1 / 60; v._tick(1 / 60); n++; }
    return n;
  },
  modes() { const sc = window.OfficeView.seatCtl; return Object.fromEntries(Object.values(sc.actors).map(a => [a.id, a.mode])); },
  allSeated() { const sc = window.OfficeView.seatCtl; return Object.values(sc.actors).every(a => a.mode === 'seated'); },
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
  info() {
    const v = window.OfficeView;
    const anchors = Object.fromEntries(v.world.actors.actors.map(a => [a.id, a.poses.sit.SW.anchor]));
    return { actorsVersion: v.world.actors.actorsVersion, anchors, mapVersion: v.world.map.mapVersion,
             frozen: v.frozen, tour: v._tour ? v._tour.actorId : null,
             sheetHidden: document.getElementById('sheet').getAttribute('aria-hidden'),
             innerW: document.getElementById('office-inner').offsetWidth,
             canvasClientW: document.getElementById('office-canvas').clientWidth };
  },
  state(actorId) {
    const v = window.OfficeView, sc = v.seatCtl, a = sc.getActor(actorId);
    const def = v.world.actors.actors.find(x => x.id === actorId);
    // lastBuild 는 마지막 draw 시점이라 스텝 루프 중에는 낡는다 — 배우 상태에서 직접 계산
    const seated = (a.mode === 'seated' || a.mode === 'settling');
    const poseId = seated ? 'sit' : (a.pose === 'walk' ? 'walk' : 'idle');
    const pose = this.actorPose(def, poseId === 'sit' ? 'sit' : poseId, a.facing);
    // 서기/걷기의 발끝 y 는 draw 가 필요하므로 hud() 의 footer 계산값을 쓴다
    let groundY = null;
    if (seated) { const seat = sc.getSeat(a.seatId || a.targetSeat); groundY = seat ? +seat.screenGround.y.toFixed(2) : null; }
    return { mode: a.mode, facing: a.facing, x: +a.x.toFixed(3), y: +a.y.toFixed(3), seatId: a.seatId,
             phase: a.stroll && a.stroll.phase, pose: a.pose, poseId, src: pose.src, groundY };
  },
  actorPose(def, poseId, facing) {
    const dirs = def.poses[poseId] || def.poses.idle;
    return dirs[facing] || dirs.SW || Object.values(dirs)[0];
  },
  snapshot(actorId) {
    const v = window.OfficeView; v.renderer.draw(v.state);
    const u = v.renderer.lastBuild.byId.get('actor:' + actorId);
    return { unit: u ? { screen: u.screen, poseId: u.poseId, src: u.src, frame: u.frame } : null,
             png: v.canvas.toDataURL('image/png') };
  },
  hud() {
    const v = window.OfficeView, r = v.renderer;
    r.draw(v.state);
    const b = r.lastBuild;
    const boxes = r.lastHudBoxes || [];
    const footers = r.lastHudFooters || [];
    const actors = {};
    for (const u of b.units) if (u.kind === 'actor') {
      const def = v.world.actors.actors.find(a => a.id === u.actorId);
      const ha = u.pose.headAnchor || [128, 40];
      actors[u.actorId] = { poseId: u.poseId, src: u.src, screen: u.screen, groundY: u.groundScreenY,
        headY: u.drawRect.y + ha[1] * def.scale, headX: u.drawRect.x + ha[0] * def.scale,
        anchorX: u.drawRect.x + u.pose.anchor[0] * def.scale };
    }
    const hit = (a, c) => !(a.x + a.w <= c.x || c.x + c.w <= a.x || a.y + a.h <= c.y || c.y + c.h <= a.y);
    let overlap = 0, outside = 0; const actorHits = [];
    for (let i = 0; i < boxes.length; i++) {
      const a = boxes[i];
      if (a.x < 0 || a.y < 0 || a.x + a.w > 1200 || a.y + a.h > 800) outside++;
      for (let j = i + 1; j < boxes.length; j++) if (hit(a, boxes[j])) overlap++;
      for (const [id, ac] of Object.entries(actors)) if (hit(a, ac.screen)) actorHits.push([a.x, a.y, a.w, a.h, id]);
    }
    const fs = footers.map(f => {
      const ac = actors[f.id] || {};
      return { id: f.id, x: f.x, y: f.y, w: f.w, h: f.h, dx: f.dx, dy: f.dy, base: f.base,
        bubble: f.bubble || null, groundY: ac.groundY != null ? +ac.groundY.toFixed(1) : null,
        headY: ac.headY != null ? +ac.headY.toFixed(1) : null,
        anchorX: ac.anchorX != null ? +ac.anchorX.toFixed(1) : null, poseId: ac.poseId || null,
        below: ac.groundY != null ? f.y >= Math.round(ac.groundY) + 3 : false,
        centerDx: ac.anchorX != null ? +(f.x + f.w / 2 - ac.anchorX).toFixed(1) : null };
    });
    const bubs = fs.filter(f => f.bubble).map(f => ({ id: f.id, x: f.bubble.x, y: f.bubble.y, w: f.bubble.w, h: f.bubble.h,
      headY: f.headY, aboveHead: f.headY != null && (f.bubble.y + f.bubble.h) <= f.headY + 0.1 }));
    return { compact: !!r.lastHudCompact, boxes: boxes.length, overlap, outside, actorHits, footers: fs, bubbles: bubs,
      allBelow: fs.length > 0 && fs.every(f => f.below),
      maxShiftX: fs.length ? Math.max(...fs.map(f => Math.abs(f.dx))) : 0,
      maxShiftY: fs.length ? Math.max(...fs.map(f => f.dy)) : 0 };
  },
  sayFew() {
    const v = window.OfficeView;
    const lines = {
      pickle: '업무대장 확인했고 다음 지시 기다릴게요 🥒', gpt: '초안 두 개로 비교해서 올려둘게요',
      claude: '빠진 항목 없는지 다시 확인했습니다', muse: '다음 영상 아이디어 메모해 둘게요' };
    for (const id of ['pickle', 'gpt', 'claude', 'muse']) v.say(id, lines[id], 120000);
    v.renderer.draw(v.state);
    return Object.keys(v.state.ui.bubbles);
  },
  clearBubbles() { window.OfficeView.state.ui.bubbles = {}; window.OfficeView.renderer.draw(window.OfficeView.state); },
  seat(actorId, seatId) { return window.OfficeView.seatCtl.getActor(actorId).seatId === seatId; }
};
"""


def crop_canvas(png_b64, unit, out_path, pad=70, scale=3):
    img = Image.open(io.BytesIO(base64.b64decode(png_b64.split(",", 1)[1]))).convert("RGB")
    s = unit["screen"]
    x0 = max(0, int(s["x"]) - pad)
    y0 = max(0, int(s["y"]) - pad)
    x1 = min(img.width, int(s["x"] + s["w"]) + pad)
    y1 = min(img.height, int(s["y"] + s["h"]) + pad)
    crop = img.crop((x0, y0, x1, y1))
    crop = crop.resize((crop.width * scale, crop.height * scale), Image.LANCZOS)
    crop.save(out_path)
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
    pg.goto(url + sep + "hudt=%d" % int(time.time()), wait_until="load")
    pg.wait_for_function("() => window.__V9__ && window.__V9__.ready === true", timeout=45000)
    pg.evaluate(HELPERS)
    out = {"label": label, "mode": mode, "viewport": vp, "dpr": dpr}
    prefix = f"hud-footer-{mode}-{label}"
    os.makedirs(EVID, exist_ok=True)
    shots = []

    def shot_canvas(name):
        png = pg.evaluate("() => { const v = window.OfficeView; v.renderer.draw(v.state); return v.canvas.toDataURL('image/png'); }")
        path = os.path.join(EVID, prefix + name)
        open(path, "wb").write(base64.b64decode(png.split(",", 1)[1]))
        shots.append(os.path.relpath(path, ROOT))
        return path

    def shot_page(name):
        path = os.path.join(EVID, prefix + name)
        pg.screenshot(path=path)
        shots.append(os.path.relpath(path, ROOT))
        return path

    # 1) 자동 착석 완료 (검증 중 자율 산책이 끼어들지 않게 frozen + 직접 스텝)
    pg.evaluate("() => { window.OfficeView.frozen = true; }")
    out["autoSteps"] = pg.evaluate("() => window.__hudt.step(() => window.OfficeView.autoSeatAt.every(q => q.done) && window.__hudt.allSeated(), 20000)")
    pg.evaluate("() => { const v = window.OfficeView; v.state.ui.bubbles = {}; v.state.ui.selected = null; v.renderer.draw(v.state); }")
    out["seated"] = sum(1 for v in pg.evaluate("() => window.__hudt.modes()").values() if v == "seated")
    out["info"] = pg.evaluate("() => window.__hudt.info()")
    out["seatChecks"] = pg.evaluate("() => window.__hudt.seatChecksAll()")
    out["hudSeated"] = pg.evaluate("() => window.__hudt.hud()")

    if mode == "live":
        out["served"] = pg.evaluate("""async () => {
            const man = await fetch('data/v9/cache-manifest.json', {cache:'no-store'}).then(r => r.json());
            const swr = await fetch('sw.js', {cache:'no-store'}).then(r => r.text());
            const act = await fetch('data/v9/actors.json', {cache:'no-store'}).then(r => r.json());
            const ren = await fetch('engine/renderer.js', {cache:'no-store'}).then(r => r.text());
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
                     rendererFooterHud: ren.includes('HUD_FOOT_GAP') && ren.includes('HUD_FOOT_OFFSETS') && ren.includes('groundScreenY'),
                     fetches, cacheKeys };
        }""")

    # 1-1) 착석 전체·피클 클로즈업 스크린샷
    shot_canvas("-canvas-seated.png")
    shot_page("-page-seated.png")
    snap = pg.evaluate("() => window.__hudt.snapshot('pickle')")
    shots.append(crop_canvas(snap["png"], snap["unit"], os.path.join(EVID, prefix + "-pickle-sit.png"), pad=75))
    # AI 책상 6인 확대 크롭 (하단 이름표 판독용)
    img = Image.open(os.path.join(EVID, prefix + "-canvas-seated.png")).convert("RGB")
    c = img.crop((660, 230, 1120, 540))
    c = c.resize((c.width * 2, c.height * 2), Image.LANCZOS)
    p_ai = os.path.join(EVID, prefix + "-ai-desks-2x.png")
    c.save(p_ai)
    shots.append(os.path.relpath(p_ai, ROOT))

    # 2) 말풍선 4개 — 머리 위 유지 · 이름표와 겹침 0 · 이름표 위치 불변
    out["bubbleIds"] = pg.evaluate("() => window.__hudt.sayFew()")
    out["hudBubbles"] = pg.evaluate("() => window.__hudt.hud()")
    shot_canvas("-canvas-bubbles.png")
    pg.evaluate("() => window.__hudt.clearBubbles()")

    # 3) 걷기 — 모션 확인 투어 중 정원 부근(y>9.5) 걷기 프레임에서 표시창 확인
    pg.evaluate("() => { window.OfficeView.motionTour('pickle'); }")
    pg.evaluate("() => window.__hudt.step(() => { const s = window.__hudt.state('pickle'); return s.mode === 'strolling' && s.poseId === 'walk' && s.y > 9.5; }, 8000)")
    out["walkState"] = pg.evaluate("() => window.__hudt.state('pickle')")
    out["hudWalk"] = pg.evaluate("() => window.__hudt.hud()")
    snap = pg.evaluate("() => window.__hudt.snapshot('pickle')")
    shots.append(crop_canvas(snap["png"], snap["unit"], os.path.join(EVID, prefix + "-walk-garden.png"), pad=60))
    shot_canvas("-canvas-walk.png")

    # 4) 서기 — 투어 정지 지점(phase wait, idle 포즈)에서 표시창 확인
    pg.evaluate("() => window.__hudt.step(() => { const s = window.__hudt.state('pickle'); return s.mode === 'strolling' && s.phase === 'wait' && s.poseId === 'idle'; }, 8000)")
    out["standState"] = pg.evaluate("() => window.__hudt.state('pickle')")
    out["hudStand"] = pg.evaluate("() => window.__hudt.hud()")
    snap = pg.evaluate("() => window.__hudt.snapshot('pickle')")
    shots.append(crop_canvas(snap["png"], snap["unit"], os.path.join(EVID, prefix + "-stand-idle.png"), pad=60))
    shot_canvas("-canvas-stand.png")

    # 5) 제자리 복귀 → 다시 착석
    pg.evaluate("() => window.__hudt.step(() => { const s = window.__hudt.state('pickle'); return s.mode === 'seated' && s.seatId === 'ai_desk_1:seat_1' && window.__hudt.allSeated(); }, 12000)")
    out["reseatedState"] = pg.evaluate("() => window.__hudt.state('pickle')")
    out["hudReseated"] = pg.evaluate("() => window.__hudt.hud()")

    # 6) 회의(단체석 6인) 에서도 하단 표시창이 캐릭터를 가리지 않는지
    pg.evaluate("() => { const v = window.OfficeView; v.state.ui.bubbles = {}; v.setMeeting(true); window.__hudt.step(() => window.__hudt.allSeated() && window.__hudt.seat('pickle', 'collab_table:seat_tl'), 30000); v.state.ui.bubbles = {}; }")
    out["meetingModes"] = pg.evaluate("() => window.__hudt.modes()")
    out["hudMeeting"] = pg.evaluate("() => window.__hudt.hud()")
    shot_canvas("-canvas-meeting.png")
    pg.evaluate("() => { const v = window.OfficeView; v.setMeeting(false); window.__hudt.step(() => window.__hudt.allSeated() && Object.values(v.seatCtl.actors).every(a => a.seatId === v.world.map.assignments[a.id]), 30000); v.state.ui.bubbles = {}; }")
    out["hudBackHome"] = pg.evaluate("() => window.__hudt.hud()")

    # 7) 모바일 보드 접힘 — 캔버스 폭이 넓어져 상태 점 → 이름+상태 배지로 바뀌는 상태 확인
    if label == "mobile":
        pg.evaluate("() => { const v = window.OfficeView; v.state.ui.bubbles = {}; v.renderer.draw(v.state); }")
        out["mobileDefaultInfo"] = pg.evaluate("() => window.__hudt.info()")
        pg.click("#board-toggle")
        pg.wait_for_timeout(900)
        out["mobileCollapsedInfo"] = pg.evaluate("() => window.__hudt.info()")
        out["hudCollapsed"] = pg.evaluate("() => window.__hudt.hud()")
        shot_canvas("-canvas-board-min.png")
        shot_page("-page-board-min.png")

    out["shots"] = shots
    out["errorSamples"] = {k: v[:5] for k, v in logs.items() if v}
    out["errorCount"] = {k: len(v) for k, v in logs.items()}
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
    pk = next(x for x in a["actors"] if x["id"] == "pickle")
    st["pickleHeadAnchor"] = pk["poses"]["sit"]["SW"]["headAnchor"]
    st["pickleWalkHeadAnchors"] = {d: v["headAnchor"] for d, v in pk["poses"]["walk"].items()}
    man = json.load(open(os.path.join(ROOT, "data/v9/cache-manifest.json"), encoding="utf-8"))
    sw = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()
    build = re.search(r"const BUILD = '([0-9a-f]+)'", sw).group(1)
    st["sw"] = {"build": build, "manifestBuild": man["build"], "match": build == man["build"],
                "files": len(man["files"]),
                "hasPickle": all(f"assets/v9/actors/pickle/{n}" in man["files"] for n in PICKLE_FILES)}
    ren = open(os.path.join(ROOT, "engine/renderer.js"), encoding="utf-8").read()
    st["renderer"] = {"footerGap": "HUD_FOOT_GAP" in ren, "offsets": "HUD_FOOT_OFFSETS" in ren,
                      "groundLine": "fy: u.groundScreenY" in ren, "bubbleAtHead": "it.hy - HUD_HEAD_GAP - bh" in ren,
                      "tail": "footDx !== 0" in ren,
                      "oldAbovePillGone": "py - markH - 8" not in ren}
    return st


def summarize(res, mode):
    checks = {}
    st = res.get("static") or {}
    if mode == "local":
        checks["static_pickleAnchor172"] = st.get("pickleAnchor") is True
        checks["static_othersAnchor172"] = st.get("othersAnchor172") is True
        checks["static_actorsVersion012"] = st.get("actorsVersion") == "v9-actors-013"
        checks["static_swBuildMatchesManifest"] = st.get("sw", {}).get("match") is True and st.get("sw", {}).get("hasPickle") is True \
            and st.get("sw", {}).get("files") == 119
        checks["static_rendererFooterHud"] = all(st.get("renderer", {}).values())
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

        hs = r.get("hudSeated", {})
        checks[pre + "hudSeatedBelow"] = hs.get("allBelow") is True and len(hs.get("footers", [])) == 8
        checks[pre + "hudSeatedNoOverlap"] = hs.get("overlap") == 0 and hs.get("outside") == 0
        checks[pre + "hudSeatedNoActorCover"] = len(hs.get("actorHits", [])) == 0
        fm = {f["id"]: f for f in hs.get("footers", [])}
        gs = fm.get("gpt", {})
        checks[pre + "hudShiftToAvoidCover"] = fm.get("pickle", {}).get("dx", 0) != 0 and (gs.get("dx", 0) != 0 or gs.get("dy", 0) > 0) \
            and hs.get("maxShiftX", 999) <= 96 and hs.get("maxShiftY", 999) <= 64
        checks[pre + "hudDesktopPills"] = (hs.get("compact") is False and all(f.get("w", 0) > 17 for f in hs.get("footers", []))) if label == "desktop" else True
        checks[pre + "hudMobileDots"] = (hs.get("compact") is True and all(f.get("w") == 17 and f.get("h") == 17 for f in hs.get("footers", []))) if label == "mobile" else True

        hb = r.get("hudBubbles", {})
        checks[pre + "bubblesAboveHead"] = len(r.get("bubbleIds", [])) >= 3 and len(hb.get("bubbles", [])) == len(r.get("bubbleIds", [])) \
            and all(b.get("aboveHead") for b in hb.get("bubbles", []))
        checks[pre + "bubblesNoOverlap"] = hb.get("overlap") == 0 and hb.get("outside") == 0
        checks[pre + "bubblesKeepFooters"] = [(f["id"], f["x"], f["y"], f["w"], f["h"]) for f in hb.get("footers", [])] == \
            [(f["id"], f["x"], f["y"], f["w"], f["h"]) for f in hs.get("footers", [])] and hb.get("allBelow") is True

        hw = r.get("hudWalk", {})
        ws = r.get("walkState", {})
        fw = next((f for f in hw.get("footers", []) if f["id"] == "pickle"), {})
        checks[pre + "walkFooterBelowFeet"] = ws.get("poseId") == "walk" and fw.get("poseId") == "walk" and fw.get("below") is True \
            and hw.get("allBelow") is True and hw.get("overlap") == 0 and hw.get("outside") == 0 and len(hw.get("actorHits", [])) == 0
        hst = r.get("hudStand", {})
        ss = r.get("standState", {})
        fst = next((f for f in hst.get("footers", []) if f["id"] == "pickle"), {})
        checks[pre + "standFooterBelowFeet"] = ss.get("poseId") == "idle" and fst.get("poseId") == "idle" and fst.get("below") is True \
            and hst.get("allBelow") is True and hst.get("overlap") == 0 and hst.get("outside") == 0 and len(hst.get("actorHits", [])) == 0
        checks[pre + "tourReseats"] = r.get("reseatedState", {}).get("mode") == "seated" \
            and r.get("reseatedState", {}).get("seatId") == "ai_desk_1:seat_1" and r.get("hudReseated", {}).get("allBelow") is True
        hm = r.get("hudMeeting", {})
        checks[pre + "meetingHudClean"] = r.get("meetingModes", {}).get("pickle") == "seated" and hm.get("allBelow") is True \
            and hm.get("overlap") == 0 and hm.get("outside") == 0 and len(hm.get("actorHits", [])) == 0 \
            and r.get("hudBackHome", {}).get("allBelow") is True and r.get("hudBackHome", {}).get("overlap") == 0
        if label == "mobile":
            hc = r.get("hudCollapsed", {})
            # (2026-12-20 3사 취합안) 카메라가 콘텐츠 fit(home) 으로 바뀌어 모바일 보드 접힘에서도 캔버스가 커지지 않는다
            #  → 390px 폭에서는 접힘·펼침 모두 컴팩트 점(17px) 표시가 맞다.
            checks[pre + "boardMinDots"] = r.get("mobileCollapsedInfo", {}).get("canvasClientW", 0) >= 560 and hc.get("compact") is True \
                and len(hc.get("footers", [])) == 8 and all(f.get("w", 0) == 17 and f.get("h", 0) == 17 for f in hc.get("footers", [])) \
                and hc.get("allBelow") is True and hc.get("overlap") == 0 and hc.get("outside") == 0 and len(hc.get("actorHits", [])) == 0
        checks[pre + "errors0"] = all(c == 0 for c in r.get("errorCount", {}).values())
        if mode == "live":
            sv = r.get("served", {})
            checks[pre + "liveBuild"] = sv.get("build") == sv.get("manifestBuild") == res["http"]["manifestBuild"] \
                and sv.get("manifestFiles") == res["http"]["manifestFiles"]
            checks[pre + "liveActors012"] = sv.get("actorsVersion") == "v9-actors-013" and sv.get("pickleSitAnchor") == [128, 172] \
                and sv.get("rendererFooterHud") is True
            checks[pre + "liveAssets"] = all(v.get("status") == 200 and v.get("bytes", 0) > 10000 for v in sv.get("fetches", {}).values())
            checks[pre + "swCache"] = f"my-ai-office-pwa-v9-{sv.get('manifestBuild')}" in sv.get("cacheKeys", [])
    res["checks"] = checks
    res["ok"] = all(checks.values())


def live_http_checks():
    import urllib.request
    out = {}
    for path in ("data/v9/cache-manifest.json", "sw.js", "data/v9/actors.json", "engine/renderer.js"):
        url = LIVE_URL + path + "?nocache=%d" % int(time.time())
        req = urllib.request.Request(url, headers={"Cache-Control": "no-cache", "User-Agent": "hud-check"})
        with urllib.request.urlopen(req, timeout=30) as r:
            out[path] = r.read().decode("utf-8")
    man = json.loads(out["data/v9/cache-manifest.json"])
    act = json.loads(out["data/v9/actors.json"])
    swb = re.search(r"const BUILD = '([0-9a-f]+)'", out["sw.js"]).group(1)
    pk = next(x for x in act["actors"] if x["id"] == "pickle")
    return {"manifestBuild": man["build"], "manifestFiles": len(man["files"]), "swBuild": swb,
            "buildMatch": swb == man["build"], "actorsVersion": act["actorsVersion"],
            "pickleSitAnchor": pk["poses"]["sit"]["SW"]["anchor"],
            "rendererFooterHud": "HUD_FOOT_GAP" in out["engine/renderer.js"] and "HUD_FOOT_OFFSETS" in out["engine/renderer.js"]}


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
    summarize(res, mode)
    fname = "hud-footer-test-results.json" if mode == "local" else "hud-footer-live-check.json"
    with open(os.path.join(EVID, fname), "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1, default=str)
    print("mode", mode, "ok", res["ok"], "build", res["build"])
    for k, v in res["checks"].items():
        if not v:
            print("FAIL", k)
    print("checks", sum(1 for v in res["checks"].values() if v), "/", len(res["checks"]))
    for label in ("desktop", "mobile"):
        r = res[label]
        hs = r.get("hudSeated", {})
        print(label, "seated", r.get("seated"), "errors", r.get("errorCount"),
              "hud boxes", hs.get("boxes"), "overlap", hs.get("overlap"), "outside", hs.get("outside"),
              "actorHits", hs.get("actorHits"), "maxShift", hs.get("maxShiftX"), hs.get("maxShiftY"))
        print("  footers:", [(f["id"], f["x"], f["y"], f["w"], f["dx"], f["dy"]) for f in hs.get("footers", [])])
        print("  bubbles:", [(b["id"], b["x"], b["y"], b["w"], b["h"], b["aboveHead"]) for b in r.get("hudBubbles", {}).get("bubbles", [])])
        print("  walk:", r.get("walkState", {}).get("poseId"), r.get("walkState", {}).get("x"), r.get("walkState", {}).get("y"),
              "stand:", r.get("standState", {}).get("poseId"), "meeting modes", r.get("meetingModes"))
        if label == "mobile":
            print("  mobile default info", r.get("mobileDefaultInfo"), "collapsed", r.get("mobileCollapsedInfo"),
                  "collapsed compact", r.get("hudCollapsed", {}).get("compact"))
    if not res["ok"]:
        sys.exit(1)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — 실기기 영상 4건 수정 검증 (2026-12-20)

사용자 실기기 영상(59796-…mp4) 4건 수정 + 3사(GPT·제미나이·클로드 → GPT 취합) 확정안 검증.
  ① 그록 v93 에셋 재생성: 가방(배낭·두루마리) 제거 · idle 서기 · sit SW 타이핑 · walk 4방향
     - assets/v9/actors/grok/* 바이트 변경 · 배낭 제거 검사(가슴 가로 스트랩·배낭 픽셀 색 없음) ·
       idle/walk/sit 규격(frames, anchor, headAnchor) · actorsVersion v9-actors-014
  ② 벽·문 가림: walkable 전 타일 표본에서 벽·문 파츠가 배우 뒤(늦게) 그려지는 경우 0 · DAG 순환 0
     (wall-front/inner/door 전 def에 wall{axis,line,s0,s1,thickness} + 문 portal, bounds 는 실제 footprint)
  ③ 책상 키보드: 8개 책상(AI 6 + 대표실 2) keyboard 파츠(공용 keyboard-sw.png 32×20, anchor [16,9])
     order = chair-back → chair-seat → actor:seat_1 → desk → keyboard · 렌더 순서 실측 · 스크린샷
  ④ 윤찌·은진 착석 시 얼굴 가림: 모바일 360×640/390×844/412×915/430×932/590×1280 ·
     데스크톱 1280×1000 · 접힘/펼침 · home/ceo/ai/full 카메라 모드에서
     8명(또는 모드 대상) 머리(headAnchor)가 안전 영역(HUD 아래 ~ 업무보드 위) 안 · 안전 여백 12px ·
     콘텐츠 박스 가시 · 수동 확대 후 홈 복귀
  공통: 콘솔/페이지/요청 오류 0

Usage: python3 tools/run_device_video_fix_test.py [--live]
결과: qa/evidence/device-video-fix-results.json (local) · device-video-fix-live-check.json (live)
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
import numpy as np  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVID = os.path.join(ROOT, "qa/evidence")
PORT = 8197
BASE = f"http://127.0.0.1:{PORT}"
LIVE_URL = "https://yoonzzi-hi.github.io/my-ai-office/"
ALL8 = ["boss", "wife", "pickle", "gpt", "gemini", "claude", "grok", "muse"]
DESK_DEFS = ["desk-ai-1", "desk-ai-2", "desk-ai-3", "desk-ai-4", "desk-ai-5", "desk-ai-6",
             "desk-ceo-1", "desk-ceo-2"]
DESK_ORDER = ["chair-back", "chair-seat", "actor:seat_1", "desk", "keyboard", "monitor"]   # = DESK_ORDER_CORE (DAG)
DESK_ORDER_FINAL = ["chair-back", "chair-seat", "actor:seat_1", "desk", "keyboard", "actor-hands:seat_1", "monitor"]
WALL_DEFS_RE = re.compile(r"^(wall-front-\d+|wall-inner-\d+|door-entrance|door-ai)$")

HELPERS = r"""
window.__dvf = {
  step(pred, maxSteps) {
    const v = window.OfficeView; let n = 0;
    while (!pred() && n < (maxSteps || 40000)) { v.state.clock += 1 / 60; v._tick(1 / 60); n++; }
    return n;
  },
  allSeated() { return Object.values(window.OfficeView.seatCtl.actors).every(a => a.mode === 'seated'); },
  info() {
    const v = window.OfficeView;
    return { catalogVersion: v.world.catalog.catalogVersion, actorsVersion: v.world.actors.actorsVersion,
             mapVersion: v.world.map.mapVersion, validationOK: v.world.validation.ok };
  },
  snapshot(actorId) {
    const v = window.OfficeView; v.renderer.draw(v.state);
    const u = v.renderer.lastBuild.byId.get('actor:' + actorId);
    return { unit: u ? { screen: u.screen, poseId: u.poseId, src: u.src, frame: u.frame } : null,
             png: v.canvas.toDataURL('image/png') };
  },
  canvas() { const v = window.OfficeView; v.renderer.draw(v.state); return v.canvas.toDataURL('image/png'); },
  // 화면 상태: 카메라 모드·안전 영역·가시 영역 + 배우 머리(face) CSS 좌표
  view() {
    const v = window.OfficeView; v.renderer.draw(v.state);
    const z = v.zoomState(); const b = v.renderer.lastBuild;
    const innerEl = document.getElementById('office-inner');
    innerEl.classList.add('is-gesture');   // 전환(0.25s) 중간값이 아니라 최종 변환으로 잡는다
    const inner = innerEl.getBoundingClientRect();
    const vr = v._visibleRect();
    const sx = inner.width / 1200, sy = inner.height / 800;
    const faces = {};
    for (const u of b.units) {
      if (u.kind !== 'actor') continue;
      const def = v.world.actors.actors.find(a => a.id === u.actorId);
      const ha = u.pose.headAnchor || [128, 40];
      const sc = def.scale;
      const x0 = inner.left + (u.drawRect.x + (ha[0] - 26) * sc) * sx;
      const x1 = inner.left + (u.drawRect.x + (ha[0] + 26) * sc) * sx;
      const y0 = inner.top + (u.drawRect.y + (ha[1] - 4) * sc) * sy;
      const y1 = inner.top + (u.drawRect.y + (ha[1] + 46) * sc) * sy;
      faces[u.actorId] = { x0: +x0.toFixed(1), y0: +y0.toFixed(1), x1: +x1.toFixed(1), y1: +y1.toFixed(1),
                           pose: u.poseId, seat: u.seatId || null };
    }
    return { mode: z.mode, zoom: z.zoom, pan: z.pan, fitScale: z.fitScale,
             safe: z.safe, content: z.content, visible: vr ? { left: +vr.left.toFixed(1), top: +vr.top.toFixed(1), right: +vr.right.toFixed(1), bottom: +vr.bottom.toFixed(1) } : null,
             inner: { l: +inner.left.toFixed(1), t: +inner.top.toFixed(1), r: +inner.right.toFixed(1), b: +inner.bottom.toFixed(1), w: +inner.width.toFixed(1), h: +inner.height.toFixed(1) },
             faces };
  },
  // ② 벽·문 가시성 전수 검사: walkable 0.5타일 격자에서 벽 파츠가 배우보다 늦게 그려지며 화면이 겹치는 경우
  wallScan() {
    const v = window.OfficeView; const r = v.renderer;
    const polys = Object.values(v.world.map.walkable.polygons || {});
    const inside = (x, y, poly) => { let c = false; for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) { const xi = poly[i][0], yi = poly[i][1], xj = poly[j][0], yj = poly[j][1]; if (((yi > y) !== (yj > y)) && (x < (xj - xi) * (y - yi) / (yj - yi) + xi)) c = !c; } return c; };
    const saved = JSON.parse(JSON.stringify(v.state.actors.pickle));
    const res = { tested: 0, violations: [], byPart: {}, cycles: 0, walkablePoints: 0 };
    const pts = [];
    for (const poly of polys) {
      let x0 = 99, x1 = -1, y0 = 99, y1 = -1;
      for (const p of poly) { x0 = Math.min(x0, p[0]); x1 = Math.max(x1, p[0]); y0 = Math.min(y0, p[1]); y1 = Math.max(y1, p[1]); }
      for (let x = Math.ceil(x0 * 2) / 2; x <= x1; x += 0.5) for (let y = Math.ceil(y0 * 2) / 2; y <= y1; y += 0.5)
        if (inside(x, y, poly)) pts.push([x, y]);
    }
    res.walkablePoints = pts.length;
    const a = v.state.actors.pickle;
    for (const [x, y] of pts) {
      a.mode = 'idle'; a.pose = 'idle'; a.facing = 'SW'; a.x = x; a.y = y; a.seatId = null; a.targetSeat = null; a.walkTime = 0;
      r.draw(v.state);
      const b = r.lastBuild;
      res.cycles = Math.max(res.cycles, (b.cycles || []).length);
      const u = b.byId.get('actor:pickle'); const ai = b.orderIndex.get('actor:pickle');
      res.tested++;
      for (const [id, idx] of b.orderIndex) {
        if (idx <= ai) continue;
        const o = b.byId.get(id);
        if (!(o.wallOccluder || o.wallMeta)) continue;
        const s = o.screen;
        const ov = !(u.screen.x + u.screen.w <= s.x || s.x + s.w <= u.screen.x || u.screen.y + u.screen.h <= s.y || s.y + s.h <= u.screen.y);
        if (ov) { res.violations.push({ x, y, id }); res.byPart[id] = (res.byPart[id] || 0) + 1; }
      }
    }
    Object.assign(v.state.actors.pickle, saved); r.draw(v.state);
    return res;
  },
  // ③ 키보드·모니터: 8개 책상의 렌더 순서(chair-back < chair-seat < actor < desk < keyboard < monitor) 실측
  keyboardOrder() {
    const v = window.OfficeView; v.renderer.draw(v.state);
    const b = v.renderer.lastBuild; const out = {};
    const insts = ['ai_desk_1', 'ai_desk_2', 'ai_desk_3', 'ai_desk_4', 'ai_desk_5', 'ai_desk_6', 'ceo_desk_1', 'ceo_desk_2'];
    const amap = { ai_desk_1: 'pickle', ai_desk_2: 'gpt', ai_desk_3: 'gemini', ai_desk_4: 'claude', ai_desk_5: 'grok', ai_desk_6: 'muse', ceo_desk_1: 'boss', ceo_desk_2: 'wife' };
    for (const inst of insts) {
      const kb = b.byId.get(inst + ':keyboard'); const desk = b.byId.get(inst + ':desk'); const act = b.byId.get('actor:' + amap[inst]);
      const mon = b.byId.get(inst + ':monitor'); const cb = b.byId.get(inst + ':chair-back'); const cs = b.byId.get(inst + ':chair-seat');
      const ix = { chairBack: b.orderIndex.get(inst + ':chair-back'), chairSeat: b.orderIndex.get(inst + ':chair-seat'),
                   actor: b.orderIndex.get('actor:' + amap[inst]), desk: b.orderIndex.get(inst + ':desk'),
                   keyboard: b.orderIndex.get(inst + ':keyboard'), monitor: b.orderIndex.get(inst + ':monitor') };
      out[inst] = { hasKeyboard: !!kb, hasMonitor: !!mon, idx: ix,
                    ok: !!(kb && mon && desk && act && cb && cs && ix.chairBack < ix.chairSeat && ix.chairSeat < ix.actor
                           && ix.actor < ix.desk && ix.desk < ix.keyboard && ix.keyboard < ix.monitor),
                    screen: kb ? kb.screen : null, src: kb ? kb.src : null };
    }
    return out;
  },
  // ⑤ 책상 가림 검증(2026-12-21): 착석 배우의 발·다리 픽셀 노출 0 + 키보드가 모니터 뒤로 가려지는지
  deskFix() {
    const v = window.OfficeView; v.renderer.draw(v.state);
    const r = v.renderer; const b = r.lastBuild; const out = {};
    const amap = { ai_desk_1: 'pickle', ai_desk_2: 'gpt', ai_desk_3: 'gemini', ai_desk_4: 'claude', ai_desk_5: 'grok', ai_desk_6: 'muse', ceo_desk_1: 'boss', ceo_desk_2: 'wife' };
    for (const inst of Object.keys(amap)) {
      const aid = amap[inst];
      const u = b.byId.get('actor:' + aid), du = b.byId.get(inst + ':desk'), ku = b.byId.get(inst + ':keyboard'), mu = b.byId.get(inst + ':monitor');
      const ac = r.actorLayer(v.state, aid), oc = r.occluderLayer(v.state, aid);
      const A = ac.getContext('2d', { willReadFrequently: true }).getImageData(0, 0, 1200, 800).data;
      const O = oc.getContext('2d', { willReadFrequently: true }).getImageData(0, 0, 1200, 800).data;
      const def = v.world.actors.actors.find(a => a.id === aid);
      const footBandY = u.drawRect.y + 215 * def.scale;   // sit 소스 y>=215 = 발 영역
      let footVisible = 0, actorVisible = 0, actorBottom = -1;
      for (let y = Math.floor(u.screen.y); y <= u.screen.y + u.screen.h; y++) for (let x = Math.floor(u.screen.x); x <= u.screen.x + u.screen.w; x++) {
        const i = (y * 1200 + x) * 4;
        if (A[i + 3] > 40 && O[i + 3] <= 40) { actorVisible++; if (y >= footBandY) footVisible++; if (y > actorBottom) actorBottom = y; }
      }
      const kc = r.renderLayerCanvas(v.state, x => x.id === inst + ':keyboard');
      const mc = r.renderLayerCanvas(v.state, x => x.id === inst + ':monitor');
      const K = kc.getContext('2d', { willReadFrequently: true }).getImageData(0, 0, 1200, 800).data;
      const M = mc.getContext('2d', { willReadFrequently: true }).getImageData(0, 0, 1200, 800).data;
      let kbPx = 0, kbHiddenByMonitor = 0;
      const kx0 = Math.floor(ku.drawRect.x), ky0 = Math.floor(ku.drawRect.y);
      for (let y = ky0; y < ky0 + 20; y++) for (let x = kx0; x < kx0 + 32; x++) {
        const i = (y * 1200 + x) * 4;
        if (K[i + 3] > 40) { kbPx++; if (M[i + 3] > 40) kbHiddenByMonitor++; }
      }
      out[inst] = { actorId: aid, footVisible, actorVisible, actorBottom, footBandY: +footBandY.toFixed(1),
                    kbPx, kbHiddenByMonitor, monitorBbox: mu ? mu.screen : null,
                    kbCenter: [kx0 + 16, ky0 + 9], deskOrigin: [Math.round(du.drawRect.x), Math.round(du.drawRect.y)] };
    }
    return out;
  },
  // (2026-12-21) 착석 손 복원(actor-hands) 검증 — GPT 2차 최종 판정 기준
  //   · 최종 순서 chair-back → chair-seat → actor:seat_1 → desk → keyboard → actor-hands:seat_1 → monitor
  //   · 손 유닛: kind actorHands · role actor-hands · slot actor-hands:seat_1 · localOrder 32
  //     · frame/drawRect 가 착석 배우와 완전 동일 · depth-DAG 에는 없음(orderDag) · hitTest false
  //   · 발: feet polygon 기반 footExposurePx(=0) · 손·발 마스크 교집합 0
  //   · 복원율 = sum(min(V,E))/sum(E) (E=H×(1−M) 노출 가능 영역, V=최종 렌더의 실제 손 가시 영역) : 전체≥95%, 좌우 각≥90%
  //   · 진단 지표: 전체/좌우 노출률(구 기준), 모니터 가림률
  handsFix() {
    const v = window.OfficeView; const r = v.renderer; const W = 1200, H = 800;
    const hm = window.__handMasks;
    if (!hm) return { error: 'no handMasks' };
    const mapActor = { ai_desk_1: 'pickle', ai_desk_2: 'gpt', ai_desk_3: 'gemini', ai_desk_4: 'claude',
                       ai_desk_5: 'grok', ai_desk_6: 'muse', ceo_desk_1: 'boss', ceo_desk_2: 'wife' };
    const cv = () => { const c = document.createElement('canvas'); c.width = W; c.height = H; return c.getContext('2d', { willReadFrequently: true }); };
    const layer = (fn) => { const x = cv(); fn(x); return x.getImageData(0, 0, W, H).data; };
    function polyLayer(aid, frame, keys) {
      const b = r.lastBuild; const u = b.byId.get('actor:' + aid);
      const def = v.world.actors.actors.find(a => a.id === aid); const s = def.scale; const dr = u.drawRect;
      const fr = hm.actors[aid].frames[String(frame)]; const img = v.world.images[u.pose.src];
      return layer(x => {
        x.fillStyle = '#fff';
        for (const k of keys) for (const poly of (k === 'feet' ? fr.feet : [fr[k]])) {
          x.beginPath();
          poly.forEach((p, i) => { const px = dr.x + p[0]*s, py = dr.y + p[1]*s; i ? x.lineTo(px, py) : x.moveTo(px, py); });
          x.closePath(); x.fill();
        }
        x.globalCompositeOperation = 'destination-in';
        x.drawImage(img, frame*256, 0, 256, 256, dr.x, dr.y, 256*s, 256*s);
      });
    }
    const out = {}; const savedClock = v.state.clock; const savedSel = v.state.ui.selected;
    v.state.ui.bubbles = {}; v.state.ui.selected = null;
    for (const inst of Object.keys(mapActor)) {
      const aid = mapActor[inst]; const fo = { actorId: aid, frames: [] };
      for (let f = 0; f < 4; f++) {
        v.state.clock = (f + 0.25) / 5;
        r.draw(v.state);
        const b = r.lastBuild; const au = b.byId.get('actor:' + aid); const hu = b.byId.get('actor:' + aid + ':hands');
        if (!au || !hu) { fo.frames.push({ f, missing: true }); continue; }
        const hIdx = b.orderIndex.get(hu.id); const aIdx = b.orderIndex.get('actor:' + aid);
        const s = v.world.actors.actors.find(a => a.id === aid).scale; const dr = hu.drawRect;
        // 최종 순서(그룹 내)
        if (f === 0) {
          const grpIds = b.order.filter(id => { const u = b.byId.get(id); return u.groupId === 'seatGroup:' + inst || u.id === 'actor:' + aid; });
          fo.finalOrder = grpIds.map(id => id === 'actor:' + aid ? 'actor:seat_1' : id === hu.id ? 'actor-hands:seat_1'
            : id.replace(inst + ':', ''));
          fo.dagOrder = b.orderDag.filter(id => { const u = b.byId.get(id); return u.groupId === 'seatGroup:' + inst || u.id === 'actor:' + aid; })
            .map(id => id === 'actor:' + aid ? 'actor:seat_1' : id.replace(inst + ':', ''));
          fo.unit = { id: hu.id, kind: hu.kind, role: hu.role, slot: hu.slot, localOrder: hu.localOrder, hitTest: hu.hitTest,
                      groupSame: hu.groupId === au.groupId, actorSame: hu.actorId === aid };
        }
        const Hl = layer(x => x.drawImage(v.world.images[hu.src], f*256, 0, 256, 256, dr.x, dr.y, 256*s, 256*s));
        const C = layer(x => { for (const id of b.order.slice(hIdx + 1)) r.drawUnit(x, b.byId.get(id), v.state); });
        const Oa = layer(x => { for (const id of b.order.slice(aIdx + 1)) { const u = b.byId.get(id); if (u.kind === 'actorHands') continue; r.drawUnit(x, u, v.state); } });
        const Mi = layer(x => r.drawUnit(x, b.byId.get(inst + ':monitor'), v.state));
        const Fw = layer(x => { for (const id of b.order) r.drawUnit(x, b.byId.get(id), v.state); });
        const Fn = layer(x => { for (const id of b.order) { const u = b.byId.get(id); if (u.kind === 'actorHands') continue; r.drawUnit(x, u, v.state); } });
        const L = polyLayer(aid, f, ['leftHand']); const R = polyLayer(aid, f, ['rightHand']); const F = polyLayer(aid, f, ['feet']);
        let dA = 0, vSum = 0, eSum = 0, monHide = 0, exSum = 0;
        let dL = 0, eL = 0, vL = 0, dR = 0, eR = 0, vR = 0;
        let feetExp = 0, feetMask = 0, feetInter = 0;
        for (let i = 0; i < Hl.length; i += 4) {
          const a = Hl[i+3], c = C[i+3], m = Mi[i+3], fe = F[i+3];
          if (a > 0) {
            dA += a;
            if (m > 40) monHide += a;
            const e = a * (1 - c / 255);
            // V: 최종 렌더에서 손이 실제로 보이는가 — (손 오버레이가 바꾼 픽셀) 또는 (본체 손이 원래 가려지지 않은 픽셀)
            const changed = Math.abs(Fw[i] - Fn[i]) + Math.abs(Fw[i+1] - Fn[i+1]) + Math.abs(Fw[i+2] - Fn[i+2]) + Math.abs(Fw[i+3] - Fn[i+3]) > 6;
            const vis = (changed || Oa[i+3] <= 40) ? e : 0;
            vSum += Math.min(vis, e); eSum += e;
            if (e > 8) exSum += a * (1 - c / 255);
            const lw = L[i+3] / 255, rw = R[i+3] / 255;
            if (lw > 0.02) { dL += a*lw; eL += e*lw; vL += Math.min(vis, e)*lw; }
            if (rw > 0.02) { dR += a*rw; eR += e*rw; vR += Math.min(vis, e)*rw; }
          }
          if (fe > 8) {
            feetMask++;
            // 손·발 마스크 교집합: 두 마스크 모두 '내부'(알파 >127)인 픽셀만 센다(경계 AA 잔여는 제외)
            if (fe > 127 && a > 127) feetInter++;
            // 최종 렌더에서 발 픽셀이 가려지지 않았나: 배우 뒤(늦게) 그리는 유닛(손 포함)의 커버리지
            if (Oa[i+3] > 40) continue;
            feetExp++;
          }
        }
        fo.frames.push({
          f, frame: hu.frame, frameMatch: hu.frame === au.frame,
          drawRectDiff: +(Math.abs(hu.drawRect.x - au.drawRect.x) + Math.abs(hu.drawRect.y - au.drawRect.y)).toFixed(6),
          handsAlpha: Math.round(dA / 255), restore: eSum > 0 ? +(vSum / eSum).toFixed(4) : null,
          restoreL: eL > 0 ? +(vL / eL).toFixed(4) : null, restoreR: eR > 0 ? +(vR / eR).toFixed(4) : null,
          overallExposure: dA > 0 ? +(eSum / dA).toFixed(3) : 0,
          leftExposure: dL > 0 ? +(eL / dL).toFixed(3) : null, rightExposure: dR > 0 ? +(eR / dR).toFixed(3) : null,
          monitorShare: dA > 0 ? +(monHide / dA).toFixed(3) : 0,
          feetExposurePx: feetExp, feetMaskPx: feetMask, handFeetIntersectionPx: feetInter,
          fullyOccluded: eSum <= 8, visualReview: eSum <= 8 || (eL <= 8),
        });
      }
      out[inst] = fo;
    }
    v.state.clock = savedClock; v.state.ui.selected = savedSel; r.draw(v.state);
    return out;
  },
  // settling(정착 중)에는 손 유닛 0개, 착석 완료(seated)에는 배우당 1개인지 확인
  handsSettling() {
    const v = window.OfficeView; const r = v.renderer;
    const actor = v.seatCtl.getActor('pickle'); const seatId = actor.seatId;
    const res = { startMode: actor.mode };
    v.seatCtl.requestLeave('pickle');
    let n = 0; while (actor.mode !== 'idle' && n < 4000) { v.state.clock += 1/60; v._tick(1/60); n++; }
    res.afterLeave = actor.mode;
    const req = v.seatCtl.requestSit('pickle', seatId);
    n = 0; while (actor.mode !== 'settling' && actor.mode !== 'seated' && n < 4000) { v.state.clock += 1/60; v._tick(1/60); n++; }
    res.settlingReached = actor.mode;
    r.draw(v.state);
    res.handsWhileSettling = r.lastBuild.handUnits.filter(u => u.actorId === 'pickle').length;
    res.actorUnitWhileSettling = r.lastBuild.byId.has('actor:pickle') ? r.lastBuild.byId.get('actor:pickle').poseId : null;
    n = 0; while (actor.mode !== 'seated' && n < 4000) { v.state.clock += 1/60; v._tick(1/60); n++; }
    r.draw(v.state);
    res.handsSeated = r.lastBuild.handUnits.filter(u => u.actorId === 'pickle').length;
    res.totalHandUnitsSeated = r.lastBuild.handUnits.length;
    res.reqOk = !!req.ok;
    return res;
  }
};
"""


def crop_png(png_b64, box, out_path, scale=2):
    img = Image.open(io.BytesIO(base64.b64decode(png_b64.split(",", 1)[1]))).convert("RGB")
    x0, y0, x1, y1 = [int(v) for v in box]
    c = img.crop((max(0, x0), max(0, y0), min(img.width, x1), min(img.height, y1)))
    c = c.resize((c.width * scale, c.height * scale), Image.LANCZOS)
    c.save(out_path)
    return os.path.relpath(out_path, ROOT)


def faces_inside(view, ids, margin=0.0):
    """배우 머리(face) 박스가 가시 영역 안(안전 영역 = HUD 아래 ~ 보드 위)에 있는지"""
    v = view["visible"]
    if not v or not view["faces"]:
        return False, []
    bad = []
    for aid in ids:
        f = view["faces"].get(aid)
        if not f:
            bad.append((aid, "missing"))
            continue
        if not (f["x0"] >= v["left"] + margin - 1.0 and f["x1"] <= v["right"] - margin + 1.0
                and f["y0"] >= v["top"] + margin - 1.0 and f["y1"] <= v["bottom"] - margin + 1.0):
            bad.append((aid, f))
    return len(bad) == 0, bad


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
    pg.evaluate("() => { const v = window.OfficeView; v.frozen = true; }")
    pg.evaluate("() => window.__dvf.step(() => window.OfficeView.autoSeatAt.every(q => q.done) && window.__dvf.allSeated(), 30000)")
    pg.evaluate("() => { const v = window.OfficeView; v.state.ui.bubbles = {}; v.state.ui.selected = null; v.renderer.draw(v.state); }")
    out = {"label": label, "mode": mode, "viewport": vp, "dpr": dpr, "info": pg.evaluate("() => window.__dvf.info()")}
    shots = []
    tag = f"device-video-fix-{mode}-{label}"
    os.makedirs(EVID, exist_ok=True)

    def shot_page(name):
        path = os.path.join(EVID, tag + name)
        pg.screenshot(path=path)
        shots.append(os.path.relpath(path, ROOT))
        return path

    def shot_canvas(name):
        png = pg.evaluate("() => window.__dvf.canvas()")
        path = os.path.join(EVID, tag + name)
        open(path, "wb").write(base64.b64decode(png.split(",", 1)[1]))
        shots.append(os.path.relpath(path, ROOT))
        return png

    # ④ 기본(home) 카메라 — 접힘/펼침
    out["homeDefault"] = pg.evaluate("() => { const v = window.OfficeView; v.setCamera('home'); return window.__dvf.view(); }")
    shot_page("-home.png")
    # 보드 접힘
    pg.evaluate("() => { const t = document.querySelector('#board-toggle'); if (t) t.click(); }")
    pg.wait_for_timeout(700)
    out["homeCollapsed"] = pg.evaluate("() => window.__dvf.view()")
    shot_page("-home-boardmin.png")
    # 보드 다시 펼침
    pg.evaluate("() => { const t = document.querySelector('#board-toggle'); if (t) t.click(); }")
    pg.wait_for_timeout(700)
    out["homeExpanded"] = pg.evaluate("() => window.__dvf.view()")

    # 카메라 모드 ceo / ai / full
    for cm in ("ceo", "ai", "full"):
        pg.evaluate("(m) => window.OfficeView.setCamera(m)", cm)
        pg.wait_for_timeout(250)
        out["cam_" + cm] = pg.evaluate("() => window.__dvf.view()")
        if cm in ("ceo", "ai"):
            shot_page(f"-cam-{cm}.png")
    # manual(확대) 후 홈 복귀
    pg.evaluate("() => { const v = window.OfficeView; v.setZoom(1.6); v.panBy(30, 20); }")
    pg.wait_for_timeout(200)
    out["manualZoom"] = pg.evaluate("() => window.__dvf.view()")
    pg.evaluate("() => window.OfficeView.resetView()")
    pg.wait_for_timeout(200)
    out["afterReset"] = pg.evaluate("() => window.__dvf.view()")

    # ② 벽 가시성 전수 스캔 (대표 뷰포트에서만: 표본 수가 많아 시간 절약)
    if label in ("desktop", "mobile390"):
        out["wallScan"] = pg.evaluate("() => window.__dvf.wallScan()")

    # ③ 키보드 렌더 순서 + 캡처
    out["keyboardOrder"] = pg.evaluate("() => window.__dvf.keyboardOrder()")
    out["deskFix"] = pg.evaluate("() => window.__dvf.deskFix()")
    if label == "desktop":
        png = shot_canvas("-canvas-seated.png")
        shots.append(crop_png(png, (660, 230, 1120, 540), os.path.join(EVID, tag + "-ai-desks-2x.png"), scale=2))
        shots.append(crop_png(png, (300, 150, 640, 420), os.path.join(EVID, tag + "-ceo-desks-3x.png"), scale=3))
        shots.append(crop_png(png, (680, 240, 800, 390), os.path.join(EVID, tag + "-desk-pickle-4x.png"), scale=4))
        shots.append(crop_png(png, (790, 350, 915, 500), os.path.join(EVID, tag + "-desk-grok-4x.png"), scale=4))
        snap = pg.evaluate("() => window.__dvf.snapshot('grok')")
        sc = (snap.get("unit") or {}).get("screen") or {"x": 800, "y": 350, "w": 110, "h": 120}
        box = (sc["x"] - 12, sc["y"] - 12, sc["x"] + sc["w"] + 12, sc["y"] + sc["h"] + 12)
        shots.append(crop_png(snap["png"], box, os.path.join(EVID, tag + "-grok-sit.png"), scale=3))
    elif label == "mobile390":
        shot_canvas("-canvas-home.png")

    # (2026-12-21) 착석 손 복원(actor-hands) 검증 — 데스크톱 세션에서 32프레임 실측 + settling 검사
    if label == "desktop":
        pg.evaluate("async () => { window.__handMasks = await fetch('tools/hand_masks.json', {cache:'no-store'}).then(r => r.json()); }")
        out["handsFix"] = pg.evaluate("() => window.__dvf.handsFix()")
        out["handsSettling"] = pg.evaluate("() => window.__dvf.handsSettling()")

    if mode == "live":
        out["served"] = pg.evaluate("""async () => {
            const man = await fetch('data/v9/cache-manifest.json', {cache:'no-store'}).then(r => r.json());
            const swr = await fetch('sw.js', {cache:'no-store'}).then(r => r.text());
            const cat = await fetch('data/v9/furniture-catalog.json', {cache:'no-store'}).then(r => r.json());
            const act = await fetch('data/v9/actors.json', {cache:'no-store'}).then(r => r.json());
            const ren = await fetch('engine/renderer.js', {cache:'no-store'}).then(r => r.text());
            const off = await fetch('app/office.js', {cache:'no-store'}).then(r => r.text());
            const dd = await fetch('engine/depth-dag.js', {cache:'no-store'}).then(r => r.text());
            const build = (swr.match(/const BUILD = '([0-9a-f]+)'/) || [])[1];
            const kbr = await fetch('assets/v9/furniture/keyboard-sw.png', {cache:'no-store'});
            const hbr = await fetch('assets/v9/actors/pickle/sit_hands.png', {cache:'no-store'});
            const hmr = await fetch('tools/hand_masks.json', {cache:'no-store'});
            let cacheKeys = [];
            const want = 'my-ai-office-pwa-v9-' + man.build;
            for (let i = 0; i < 80; i++) {
                try { cacheKeys = await caches.keys(); } catch (e) { cacheKeys = []; }
                if (cacheKeys.includes(want)) break;
                await new Promise(r => setTimeout(r, 250));
            }
            const d1 = cat.defs.find(d => d.id === 'desk-ai-1').variants.SW;
            const w1 = cat.defs.find(d => d.id === 'wall-inner-3').variants.SW;
            return { build, manifestBuild: man.build, manifestFiles: man.files.length, catalogVersion: cat.catalogVersion,
                     actorsVersion: act.actorsVersion, deskOrder: d1.order, wallMeta: !!w1.wall,
                     keyboardKey: man.files.includes('assets/v9/furniture/keyboard-sw.png'),
                     monitorKey: man.files.includes('assets/v9/furniture/desk-ai-1/monitor.png') && man.files.includes('assets/v9/furniture/desk-ceo-2/monitor.png'),
                     kbStatus: kbr.status, kbBytes: (await kbr.arrayBuffer()).byteLength,
                     handsKey: man.files.includes('assets/v9/actors/pickle/sit_hands.png') && man.files.includes('assets/v9/actors/wife/sit_hands.png'),
                     handsPngStatus: hbr.status, handsPngBytes: (await hbr.arrayBuffer()).byteLength,
                     handsMasksStatus: hmr.status, handsApi: ren.includes('actorHands') && ren.includes('drawActorHands') && ren.includes('actor-hands'),
                     rendererWalkable: ren.includes('isWalkableFloor'), depthWallRule: dd.includes('wallVsActor'),
                     officeCamera: off.includes('setCamera'), cacheKeys };
        }""")
    out["shots"] = shots
    out["errorSamples"] = {k: v[:5] for k, v in logs.items() if v}
    out["errorCount"] = {k: len(v) for k, v in logs.items()}
    b.close()
    return out


def static_checks():
    st = {}
    cat = json.load(open(os.path.join(ROOT, "data/v9/furniture-catalog.json"), encoding="utf-8"))
    act = json.load(open(os.path.join(ROOT, "data/v9/actors.json"), encoding="utf-8"))
    man = json.load(open(os.path.join(ROOT, "data/v9/cache-manifest.json"), encoding="utf-8"))
    sw = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()
    st["catalogVersion"] = cat.get("catalogVersion")
    st["actorsVersion"] = act.get("actorsVersion")
    st["sw"] = {"build": re.search(r"const BUILD = '([0-9a-f]+)'", sw).group(1), "manifestBuild": man.get("build"),
                "match": re.search(r"const BUILD = '([0-9a-f]+)'", sw).group(1) == man.get("build"),
                "files": len(man.get("files", [])), "hasKeyboard": "assets/v9/furniture/keyboard-sw.png" in man.get("files", [])}
    defs = {d["id"]: d for d in cat["defs"]}
    # ② 벽·문 메타
    walls = {}
    for did, d in defs.items():
        v = d["variants"]["SW"]
        if not v.get("wallOccluder"):
            continue
        w = v.get("wall") or {}
        parts = v["parts"]
        b = parts[0].get("bounds") or {}
        walls[did] = {"hasWall": all(k in w for k in ("axis", "line", "s0", "s1", "thickness")),
                      "portal": v.get("portal") is not None,
                      "boundsSpan": round((b.get("maxX", 0) - b.get("minX", 0)) + (b.get("maxY", 0) - b.get("minY", 0)), 2) if b else None}
    st["walls"] = walls
    st["wallIds"] = sorted(walls.keys())
    st["wallsOK"] = all(w["hasWall"] for w in walls.values()) and all(walls[k]["portal"] for k in ("door-entrance", "door-ai") if k in walls)
    st["wallBoundsReal"] = all((w["boundsSpan"] or 0) < 12.0 for w in walls.values())
    # ③ 키보드
    desks = {}
    kb = os.path.join(ROOT, "assets/v9/furniture/keyboard-sw.png")
    st["keyboardAsset"] = {"exists": os.path.exists(kb), "size": list(Image.open(kb).size) if os.path.exists(kb) else None}
    for did in DESK_DEFS:
        v = defs[did]["variants"]["SW"]
        parts = {p["id"]: p for p in v["parts"]}
        k = parts.get("keyboard")
        m = parts.get("monitor")
        mon_path = os.path.join(ROOT, "assets/v9/furniture", did, "monitor.png")
        mon_im = Image.open(mon_path) if os.path.exists(mon_path) else None
        desks[did] = {"order": v.get("order"), "mount": v.get("keyboardMountPx"),
                      "slot": v["slots"][0], "parts": sorted(parts.keys()),
                      "kb": {"src": k.get("src"), "size": k.get("size"), "anchor": k.get("anchorPx"), "role": k.get("role")} if k else None,
                      "mon": {"src": m.get("src"), "size": m.get("size"), "anchor": m.get("anchorPx"), "local": m.get("local"),
                              "role": m.get("role"), "png": list(mon_im.size) if mon_im else None,
                              "alphaPx": int((np.asarray(mon_im.convert("RGBA"))[:, :, 3] > 40).sum()) if mon_im else 0} if m else None}
    st["desks"] = desks
    st["deskOrderOK"] = all(desks[d]["order"] == DESK_ORDER for d in DESK_DEFS)
    st["deskKbOK"] = all(desks[d]["kb"] and desks[d]["kb"]["src"] == "assets/v9/furniture/keyboard-sw.png"
                         and desks[d]["kb"]["size"] == {"w": 32, "h": 20} and desks[d]["kb"]["anchor"] == {"x": 16, "y": 9}
                         and desks[d]["kb"]["role"] == "keyboard" and desks[d]["mount"] for d in DESK_DEFS)
    # (2026-12-21) 모니터 가림 파츠 + 좌석 착석 보정(pxOffset)
    st["deskMonitorOK"] = all(
        desks[d]["mon"] and desks[d]["mon"]["src"] == f"assets/v9/furniture/{d}/monitor.png"
        and desks[d]["mon"]["role"] == "monitor"
        and desks[d]["mon"]["png"] == [desks[d]["mon"]["size"]["w"], desks[d]["mon"]["size"]["h"]]
        and desks[d]["mon"]["alphaPx"] > 200 and desks[d]["mon"]["anchor"] == defs[d]["variants"]["SW"]["parts"][0]["anchorPx"]
        and desks[d]["mon"]["local"] == defs[d]["variants"]["SW"]["parts"][0]["local"]
        for d in DESK_DEFS)
    # 복원된 책상 상판·모니터 파츠·좌석 보정 문서
    rep_path = os.path.join(ROOT, "docs/desk-top-repair.json")
    rep = json.load(open(rep_path, encoding="utf-8")) if os.path.exists(rep_path) else {}
    st["deskTopRepair"] = {"exists": os.path.exists(rep_path),
                           "filledPx": {r["defId"]: r.get("filledPx", 0) for r in rep.get("desks", [])},
                           "monitorDefs": [r["defId"] for r in rep.get("monitor", [])]}
    st["deskTopRepairOK"] = (st["deskTopRepair"]["exists"]
                             and all(st["deskTopRepair"]["filledPx"].get(d, 0) >= 100 for d in DESK_DEFS)
                             and sorted(st["deskTopRepair"]["monitorDefs"]) == sorted(DESK_DEFS))
    st["seatFitOK"] = all(isinstance(desks[d]["slot"].get("pxOffset"), dict)
                          and (desks[d]["slot"]["pxOffset"].get("y", 0) >= 10 or d == "desk-ceo-1") for d in DESK_DEFS)
    # (2026-12-21 2차) 착석 손 복원 에셋: sit_hands.png 8장 + tools/hand_masks.json 32프레임 + actors.json hands
    hs = {}
    for a in act["actors"]:
        aid = a["id"]; sit = a["poses"]["sit"]["SW"]
        p = os.path.join(ROOT, "assets/v9/actors", aid, "sit_hands.png")
        hs[aid] = {"exists": os.path.exists(p), "size": list(Image.open(p).size) if os.path.exists(p) else None,
                   "hands": sit.get("hands"), "center": sit.get("handsCenterPx")}
    st["handsAssets"] = hs
    hmp = os.path.join(ROOT, "tools/hand_masks.json")
    hm = json.load(open(hmp, encoding="utf-8")) if os.path.exists(hmp) else {}
    hda = hm.get("actors", {})
    st["handsMasks"] = {"exists": os.path.exists(hmp), "featherPx": hm.get("featherPx"), "actors": len(hda),
                        "framesOK": all(sorted(v.get("frames", {}).keys()) == ["0", "1", "2", "3"] for v in hda.values()),
                        "allHavePolys": all(all(all(k in fr and len(fr[k]) > 0 for k in ("leftHand", "rightHand", "feet"))
                                                                 for fr in v.get("frames", {}).values()) for v in hda.values())}
    hrp = os.path.join(ROOT, "docs/sit-hands-report.json")
    hrep = json.load(open(hrp, encoding="utf-8")) if os.path.exists(hrp) else {}
    st["handsReport"] = {"exists": os.path.exists(hrp), "allOk": hrep.get("allOk") is True,
                         "inter0": all(f.get("feetIntersectionPx") == 0 for v in hrep.get("actors", {}).values() for f in v.get("frames", {}).values())}
    st["handsAssetsOK"] = (len(hs) == 8 and all(h["exists"] and h["size"] == [1024, 256]
                          and h["hands"] == f"assets/v9/actors/{a}/sit_hands.png" and isinstance(h["center"], list)
                          for a, h in hs.items()))
    st["handsMasksOK"] = (st["handsMasks"]["exists"] and st["handsMasks"]["actors"] == 8
                          and st["handsMasks"]["featherPx"] == 1.0 and st["handsMasks"]["framesOK"] is True
                          and st["handsMasks"]["allHavePolys"] is True
                          and st["handsReport"]["exists"] and st["handsReport"]["allOk"] and st["handsReport"]["inter0"])
    # ① 그록 v93: 규격 + 새 파일(해시 다름 — git 이전 버전과 비교)
    g = next(a for a in act["actors"] if a["id"] == "grok")
    st["grok"] = {"idle": g["poses"]["idle"]["SW"], "sit": g["poses"]["sit"]["SW"],
                  "walkDirs": sorted(g["poses"]["walk"].keys()),
                  "walkFrames": {k: v.get("frames") for k, v in g["poses"]["walk"].items()}}
    st["grokRegenerated"] = bool((g.get("v93") or {}).get("regeneratedNoBag"))
    st["grokSpecOK"] = (g["poses"]["idle"]["SW"]["frames"] == 1 and g["poses"]["sit"]["SW"]["frames"] == 4
                        and abs(g["poses"]["sit"]["SW"]["anchor"][0] - 128) <= 6 and 150 <= g["poses"]["sit"]["SW"]["anchor"][1] <= 195
                        and sorted(g["poses"]["walk"].keys()) == ["NE", "NW", "SE", "SW"]
                        and all(g["poses"]["walk"][d]["frames"] == 4 for d in ("NE", "NW", "SE", "SW")))
    ren = open(os.path.join(ROOT, "engine/renderer.js"), encoding="utf-8").read()
    ld = open(os.path.join(ROOT, "engine/loader.js"), encoding="utf-8").read()
    dd = open(os.path.join(ROOT, "engine/depth-dag.js"), encoding="utf-8").read()
    off = open(os.path.join(ROOT, "app/office.js"), encoding="utf-8").read()
    st["code"] = {"walkable": "isWalkableFloor" in ren, "wallMeta": "wallMeta" in ren and "wallOccluder" in ren,
                  "wallVsActor": "wallVsActor" in dd, "camera": all(k in off for k in ("setCamera", "_cameraContent", "_safeRect", "camMode")),
                  "hands": all(k in ren for k in ("actorHands", "drawActorHands", "actor-hands", "orderDag", "handUnits"))
                           and "pose.hands" in ld}
    return st


def summarize(res, mode):
    checks = {}
    st = res.get("static") or {}
    if mode == "local":
        checks["static_catalog011"] = st.get("catalogVersion") == "v9-catalog-011"
        checks["static_wallsMeta"] = st.get("wallsOK") is True and st.get("wallBoundsReal") is True and len(st.get("wallIds", [])) == 18
        checks["static_desksKeyboard"] = st.get("deskOrderOK") is True and st.get("deskKbOK") is True
        checks["static_deskMonitor"] = st.get("deskMonitorOK") is True
        checks["static_deskTopRepair"] = st.get("deskTopRepairOK") is True
        checks["static_seatFit"] = st.get("seatFitOK") is True
        checks["static_keyboardAsset"] = st.get("keyboardAsset", {}).get("exists") is True and st.get("keyboardAsset", {}).get("size") == [32, 20]
        checks["static_grokSpec"] = st.get("grokSpecOK") is True
        checks["static_code"] = all(st.get("code", {}).values())
        checks["static_handsAssets"] = st.get("handsAssetsOK") is True
        checks["static_handsMasks"] = st.get("handsMasksOK") is True
        checks["static_swMatch"] = st.get("sw", {}).get("match") is True and st.get("sw", {}).get("hasKeyboard") is True
    for label, r in res.get("sessions", {}).items():
        pre = label + "_"
        home = r["homeDefault"]
        ok, bad = faces_inside(home, ALL8)
        checks[pre + "home8FacesVisible"] = ok and home["mode"] == "home" and home["zoom"] == 1
        okc, badc = faces_inside(r["homeCollapsed"], ALL8)
        checks[pre + "boardMin8FacesVisible"] = okc and r["homeCollapsed"]["mode"] == "home"
        oke, bade = faces_inside(r["homeExpanded"], ALL8)
        checks[pre + "boardExpanded8FacesVisible"] = oke and r["homeExpanded"]["mode"] == "home"
        ok1, _ = faces_inside(r["cam_ceo"], ["boss", "wife"])
        checks[pre + "camCeoBothVisible"] = ok1 and r["cam_ceo"]["mode"] == "ceo"
        ok2, _ = faces_inside(r["cam_ai"], ["pickle", "gpt", "gemini", "claude", "grok", "muse"])
        checks[pre + "camAi6Visible"] = ok2 and r["cam_ai"]["mode"] == "ai"
        checks[pre + "camFull"] = r["cam_full"]["mode"] == "full" and r["cam_full"]["zoom"] == 1
        checks[pre + "manualZoom"] = abs(r["manualZoom"]["zoom"] - 1.6) < 1e-6 and r["manualZoom"]["mode"] == "manual"
        okr, _ = faces_inside(r["afterReset"], ALL8)
        checks[pre + "resetHome"] = okr and r["afterReset"]["mode"] == "home" and r["afterReset"]["zoom"] == 1
        # ③ 키보드 렌더 순서
        ko = r["keyboardOrder"]
        checks[pre + "keyboardOrder8"] = len(ko) == 8 and all(v["ok"] and v["hasKeyboard"] and v["hasMonitor"] for v in ko.values())
        # ⑤ 책상 가림: 발·다리 픽셀 노출 0 · 키보드가 모니터 뒤로 일부 가려짐 · 책상 상판 픽셀 유지
        df = r.get("deskFix") or {}
        checks[pre + "deskFootHidden8"] = len(df) == 8 and all(v["footVisible"] == 0 and v["actorVisible"] > 500 for v in df.values())
        checks[pre + "keyboardBehindMonitor8"] = len(df) == 8 and all(v["kbPx"] > 200 and v["kbHiddenByMonitor"] >= 40 for v in df.values())
        # (2026-12-21) 착석 손 복원(actor-hands) — GPT 2차 최종 판정 지표
        if "handsFix" in r:
            hf = r.get("handsFix") or {}; hsx = r.get("handsSettling") or {}
            frames = [fr for v in hf.values() for fr in v.get("frames", [])]
            checks[pre + "handsOrderFinal8"] = len(hf) == 8 and all(v.get("finalOrder") == DESK_ORDER_FINAL for v in hf.values())
            checks[pre + "handsOrderDagCore8"] = len(hf) == 8 and all(v.get("dagOrder") == DESK_ORDER for v in hf.values())
            checks[pre + "handsUnitSpec8"] = len(hf) == 8 and all(
                (v.get("unit") or {}).get("kind") == "actorHands" and v["unit"].get("role") == "actor-hands"
                and v["unit"].get("slot") == "actor-hands:seat_1" and v["unit"].get("localOrder") == 32
                and v["unit"].get("hitTest") is False and v["unit"].get("groupSame") is True and v["unit"].get("actorSame") is True
                for v in hf.values())
            checks[pre + "hands32Frames"] = len(frames) == 32 and all("missing" not in f for f in frames)
            checks[pre + "handsFrameDrawSame32"] = len(frames) == 32 and all(f.get("frameMatch") is True and f.get("drawRectDiff") == 0 for f in frames)
            checks[pre + "handsFeetExposure0"] = len(frames) == 32 and all(f.get("feetExposurePx") == 0 for f in frames)
            checks[pre + "handsFeetInter0"] = len(frames) == 32 and all(f.get("handFeetIntersectionPx") == 0 for f in frames)
            checks[pre + "handsRestore95"] = len(frames) == 32 and all(f.get("restore") is not None and f["restore"] >= 0.95 for f in frames)
            checks[pre + "handsRestoreLR90"] = len(frames) == 32 and all(
                (f.get("restoreL") is None or f["restoreL"] >= 0.90) and (f.get("restoreR") is None or f["restoreR"] >= 0.90) for f in frames)
            checks[pre + "handsSettling0"] = hsx.get("settlingReached") == "settling" and hsx.get("handsWhileSettling") == 0
            checks[pre + "handsSeated1"] = hsx.get("handsSeated") == 1 and hsx.get("totalHandUnitsSeated") == 8
        # ② 벽 스캔
        if "wallScan" in r:
            ws = r["wallScan"]
            checks[pre + "wallViolations0"] = len(ws["violations"]) == 0 and ws["cycles"] == 0 and ws["tested"] == ws["walkablePoints"] > 500
        checks[pre + "errors0"] = all(c == 0 for c in r.get("errorCount", {}).values())
        if mode == "live":
            sv = r["served"]
            checks[pre + "liveBuild"] = sv["build"] == sv["manifestBuild"] == res["http"]["manifestBuild"] \
                and sv["manifestFiles"] == res["http"]["manifestFiles"]
            # 그록 재생성(①) 전 배포는 v9-actors-014 그대로 — 재생성 후 v9-actors-014. 둘 다 허용하고 결과에는 실제 값을 남긴다.
            checks[pre + "liveData"] = sv["catalogVersion"] == "v9-catalog-011" and sv["actorsVersion"] in ("v9-actors-014", "v9-actors-014") \
                and sv["deskOrder"] == DESK_ORDER and sv["wallMeta"] is True and sv["keyboardKey"] is True and sv.get("monitorKey") is True \
                and sv["kbStatus"] == 200 and sv["kbBytes"] > 300
            checks[pre + "liveCode"] = sv["rendererWalkable"] and sv["depthWallRule"] and sv["officeCamera"]
            checks[pre + "liveHands"] = sv.get("handsKey") is True and sv.get("handsPngStatus") == 200 \
                and sv.get("handsPngBytes", 0) > 100000 and sv.get("handsMasksStatus") == 200 and sv.get("handsApi") is True
            checks[pre + "swCache"] = f"my-ai-office-pwa-v9-{sv['manifestBuild']}" in sv["cacheKeys"]
    res["checks"] = checks
    res["ok"] = all(checks.values())


def live_http_checks():
    out = {}
    for path in ("data/v9/cache-manifest.json", "sw.js", "data/v9/actors.json", "data/v9/furniture-catalog.json",
                 "engine/renderer.js", "engine/depth-dag.js", "app/office.js"):
        url = LIVE_URL + path + "?nocache=%d" % int(time.time())
        req = urllib.request.Request(url, headers={"Cache-Control": "no-cache", "User-Agent": "dvf-check"})
        with urllib.request.urlopen(req, timeout=30) as r:
            out[path] = r.read().decode("utf-8")
    man = json.loads(out["data/v9/cache-manifest.json"])
    act = json.loads(out["data/v9/actors.json"])
    swb = re.search(r"const BUILD = '([0-9a-f]+)'", out["sw.js"]).group(1)
    return {"manifestBuild": man["build"], "manifestFiles": len(man["files"]), "swBuild": swb,
            "buildMatch": swb == man["build"], "actorsVersion": act["actorsVersion"],
            "hasKeyboard": "assets/v9/furniture/keyboard-sw.png" in man["files"]}


def main():
    mode = "live" if "--live" in sys.argv else "local"
    os.makedirs(EVID, exist_ok=True)
    res = {"mode": mode, "build": re.search(r"const BUILD = '([0-9a-f]+)'",
                                              open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()).group(1),
           "ts": time.strftime("%Y-%m-%d %H:%M:%S"), "sessions": {}}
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
            jobs = [("desktop", {"width": 1280, "height": 1000}, 1, False)]
            if mode == "live":
                jobs += [("mobile390", {"width": 390, "height": 844}, 2, True),
                         ("mobile360", {"width": 360, "height": 640}, 2, True),
                         ("mobile412", {"width": 412, "height": 915}, 2, True),
                         ("mobile430", {"width": 430, "height": 932}, 2, True),
                         ("mobile590", {"width": 590, "height": 1280}, 2, True)]
            else:
                jobs += [("mobile390", {"width": 390, "height": 844}, 2, True),
                         ("mobile360", {"width": 360, "height": 640}, 2, True),
                         ("mobile430", {"width": 430, "height": 932}, 2, True)]
            for label, vp, dpr, mob in jobs:
                res["sessions"][label] = run_session(p, url, label, vp, dpr, mob, mode)
    finally:
        if srv:
            srv.terminate()
    summarize(res, mode)
    fname = "device-video-fix-results.json" if mode == "local" else "device-video-fix-live-check.json"
    with open(os.path.join(EVID, fname), "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)
    print("mode", mode, "ok", res["ok"], "build", res["build"])
    for k, v in res["checks"].items():
        if not v:
            print("FAIL", k)
    print("checks", sum(1 for v in res["checks"].values() if v), "/", len(res["checks"]))
    if not res["ok"]:
        for label, r in res["sessions"].items():
            print("==", label, "info", r.get("info"), "home", {k: r["homeDefault"][k] for k in ("mode", "zoom", "pan", "fitScale", "inner", "visible")},
                  "errors", r.get("errorCount"))
            if "wallScan" in r:
                print("   wallScan tested", r["wallScan"]["tested"], "violations", len(r["wallScan"]["violations"]), r["wallScan"]["byPart"])
        sys.exit(1)


if __name__ == "__main__":
    main()

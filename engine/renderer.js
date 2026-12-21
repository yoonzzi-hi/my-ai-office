// MY AI OFFICE v9.0 — renderer.js
// Draws the scene in layer order (reconstruction-plan §2.1):
//   L0 room base -> L2 contact shadows -> L3 depth-DAG units ->
//   L4 environment multiply -> L5 emissives + weather (clipped) -> HUD -> debug.
// Positions come only from the locked projection + catalog/actor data.

import { toScreen, toGrid, DEFAULT_PROJECTION } from './projection.js';
import { orderRenderUnits, edgeList } from './depth-dag.js';

const W = 1200, H = 800;

/** (2026-12-20) 의자 레이어 규칙 — 좌석 그룹 안에서 role:'chair' 파츠(등받이·좌판·팔걸이)는
 *  자기가 감싸는 좌석(coversSlots)에 앉은 배우보다 '뒤(먼저)' 그려야 한다.
 *  SW(↙) 45° 뷰에서 chair-seat 파츠에는 좌판과 함께 팔걸이가 합성돼 있어, 이 파츠가 배우
 *  뒤(늦게)에 그려지면 팔걸이가 캐릭터 몸통·얼굴 위로 겹친다(피클 ai_desk_1 18px, 회의 근거리
 *  의자 3석). 반면 책상/테이블(role:'desk')은 원거리 착석 배우의 하단을 가리는 게 자연스러우므로
 *  variant.order 에 적힌 자리를 그대로 따른다. 카탈로그 순서가 규칙과 어긋나도 여기서 바로잡는다.
 *  - coversSlots 가 없으면 슬롯이 하나뿐인 가구(책상·스툴·벤치)는 그 슬롯 하나를 감싸는 것으로 본다.
 *  - NE 등 다른 방향 변형을 추가할 때도 같은 규칙(의자는 배우 뒤)을 쓰되, 의자가 카메라 쪽에
 *    물리적으로 놓이는 변형이면 그 좌석을 coversSlots 에서 빼고 별도 order 로 분리한다.
 */
export function normalizeSeatGroupOrder(entries, variant) {
  const partDefs = new Map((variant.parts || []).map(p => [p.id, p]));
  const slots = (variant.slots || []).map(s => s.id);
  const covers = (pd) => pd.coversSlots || (slots.length === 1 ? slots : []);
  const out = entries.slice();
  for (let ai = 0; ai < out.length; ai++) {
    const actor = out[ai];
    if (!actor.slotId) continue;
    const behind = [];
    for (let k = ai + 1; k < out.length; k++) {
      const e = out[k];
      if (!e.partId) continue;
      const pd = partDefs.get(e.partId);
      if (pd && pd.role === 'chair' && covers(pd).includes(actor.slotId)) behind.push(e);
    }
    if (!behind.length) continue;
    for (const e of behind) out.splice(out.indexOf(e), 1);
    out.splice(ai, 0, ...behind);   // 배우 바로 앞(뒤쪽 레이어)으로 옮긴다
  }
  return out;
}

function roundRectPath(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.lineTo(x + w - r, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + r);
  ctx.lineTo(x + w, y + h - r);
  ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  ctx.lineTo(x + r, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - r);
  ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y);
  ctx.closePath();
}

// HUD 배치(2026-12-20): 이름·상태 표시창은 캐릭터 하단(발끝/좌석 바닥선 아래),
// 말풍선은 기존처럼 머리 위(headAnchor)에 둔다.
const HUD_FOOT_GAP = 4;      // 좌석 바닥선/발끝 아래로 띄우는 간격(px)
const HUD_HEAD_GAP = 4;      // 말풍선 꼬리 끝에서 머리 상단까지 간격(px)
const HUD_EDGE = 4;          // 캔버스 가장자리 여백
// 하단 표시창 후보 오프셋 — 가로 이동을 먼저, 그다음 아래로 밀어 낸다.
// (뒤쪽 책상 캐릭터의 이름표가 앞줄 캐릭터를 가리지 않도록 가까운 빈 자리를 찾는다)
const HUD_FOOT_OFFSETS = (() => {
  const a = [];
  for (let dy = 0; dy <= 64; dy += 4) {
    for (let dx = -96; dx <= 96; dx += 4) {
      a.push({ dx, dy, cost: Math.abs(dx) + dy * 2.0 });
    }
  }
  a.sort((p, q) => p.cost - q.cost || Math.abs(p.dx) - Math.abs(q.dx) || p.dy - q.dy);
  return a;
})();

function intersects(a, b) {
  return !(a.x + a.w <= b.x || b.x + b.w <= a.x || a.y + a.h <= b.y || b.y + b.h <= a.y);
}

/** (2026-12-20 3사 취합안) 바닥의 걸을 수 있는 통행 구역(폴리곤) 안인가 — 벽·문 가시성 판정의
 *  '가시 통행 타일' 규칙(②)에 쓴다. 배우가 실제로 설 수 있는 곳이면 벽에 덮이지 않는다. */
export function isWalkableFloor(map, x, y) {
  const w = (map && map.walkable) || {};
  let polys = [];
  if (Array.isArray(w.polygons)) polys = w.polygons;
  else if (w.polygons && typeof w.polygons === 'object') polys = Object.values(w.polygons);
  if (!polys.length && w.polygon) polys = [w.polygon];
  const inPoly = (poly) => {
    let inside = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const xi = poly[i][0], yi = poly[i][1], xj = poly[j][0], yj = poly[j][1];
      if (((yi > y) !== (yj > y)) && (x < (xj - xi) * (y - yi) / (yj - yi) + xi)) inside = !inside;
    }
    return inside;
  };
  // 통행 폴리곤 경계의 아주 큰 여유(0.15타일)는 안쪽으로 보고 판정한다(경계 바로 위 정지도 가시)
  for (const poly of polys) {
    if (inPoly(poly)) return true;
    // 경계 근사: 정점까지 거리가 0.2타일 이내인 점도 통행 경계 위로 간주
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const x1 = poly[j][0], y1 = poly[j][1], x2 = poly[i][0], y2 = poly[i][1];
      const dx = x2 - x1, dy = y2 - y1;
      const l2 = dx * dx + dy * dy || 1e-9;
      let t = ((x - x1) * dx + (y - y1) * dy) / l2;
      t = Math.max(0, Math.min(1, t));
      if (Math.hypot(x - (x1 + dx * t), y - (y1 + dy * t)) <= 0.2) return true;
    }
  }
  return false;
}

function wrapText(ctx, text, maxWidth, maxLines = 2) {
  const words = String(text).split(/\s+/).filter(Boolean);
  const lines = [];
  let cur = '';
  let cut = false;
  for (let w of words) {
    // 한 단어(한글 문장부호 없는 80자 등)가 폭을 넘으면 글자 단위로 쪼갠다
    while (ctx.measureText(w).width > maxWidth && w.length > 1) {
      let n = w.length;
      while (n > 1 && ctx.measureText(w.slice(0, n)).width > maxWidth) n--;
      if (cur) { lines.push(cur); cur = ''; }
      lines.push(w.slice(0, n));
      w = w.slice(n);
      if (lines.length >= maxLines) { cut = true; break; }
    }
    if (cut) break;
    const t = cur ? cur + ' ' + w : w;
    if (ctx.measureText(t).width > maxWidth && cur) {
      lines.push(cur);
      cur = w;
      if (lines.length >= maxLines) { cut = true; break; }
    } else cur = t;
  }
  if (!cut && lines.length < maxLines && cur) lines.push(cur);
  const kept = lines.slice(0, maxLines);
  const li = kept.length - 1;
  if (li >= 0 && (cut || ctx.measureText(kept[li]).width > maxWidth)) {
    let last = kept[li];
    while (ctx.measureText(last + '…').width > maxWidth && last.length > 1) last = last.slice(0, -1);
    kept[li] = last + '…';
  }
  return kept.length ? kept : [''];
}

export class Renderer {
  constructor(world, canvas) {
    this.world = world;
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.seats = new Map();
    this.frameBoundsCache = new Map();
  }

  setSeats(seats) { this.seats = seats; }

  get proj() { return this.world.map.projection || DEFAULT_PROJECTION; }

  getFrameBounds(src, frame) {
    const key = src + '#' + frame;
    if (this.frameBoundsCache.has(key)) return this.frameBoundsCache.get(key);
    const img = this.world.images[src];
    const c = document.createElement('canvas');
    c.width = 256; c.height = 256;
    const x = c.getContext('2d', { willReadFrequently: true });
    x.drawImage(img, frame * 256, 0, 256, 256, 0, 0, 256, 256);
    const d = x.getImageData(0, 0, 256, 256).data;
    let minX = 256, minY = 256, maxX = -1, maxY = -1;
    for (let yy = 0; yy < 256; yy++) {
      for (let xx = 0; xx < 256; xx++) {
        if (d[(yy * 256 + xx) * 4 + 3] > 16) {
          if (xx < minX) minX = xx; if (xx > maxX) maxX = xx;
          if (yy < minY) minY = yy; if (yy > maxY) maxY = yy;
        }
      }
    }
    const b = { minX, minY, maxX, maxY };
    this.frameBoundsCache.set(key, b);
    return b;
  }

  actorPose(actorDef, poseId, facing) {
    const dirs = actorDef.poses[poseId] || actorDef.poses.idle;
    return dirs[facing] || dirs.SW || Object.values(dirs)[0];
  }

  buildUnits(state) {
    const proj = this.proj;
    const units = [];
    const seatGroups = [];

    // --- furniture parts ---
    for (const inst of this.world.map.furniture || []) {
      const def = this.world.catalog.defs.find(d => d.id === inst.defId);
      const variant = def?.variants?.[inst.facing];
      if (!variant) continue;
      for (const part of variant.parts) {
        const anchorS = toScreen({ x: inst.x + part.local.x, y: inst.y + part.local.y, z: part.local.z }, proj);
        const drawRect = {
          x: anchorS.x - part.anchorPx.x,
          y: anchorS.y - part.anchorPx.y,
          w: part.size.w, h: part.size.h,
        };
        const ab = this.world.alpha[part.src];
        const screen = {
          x: drawRect.x + ab.minX, y: drawRect.y + ab.minY,
          w: ab.maxX - ab.minX + 1, h: ab.maxY - ab.minY + 1,
        };
        const bounds = {
          minX: inst.x + part.bounds.minX, maxX: inst.x + part.bounds.maxX,
          minY: inst.y + part.bounds.minY, maxY: inst.y + part.bounds.maxY,
          minZ: part.bounds.minZ, maxZ: part.bounds.maxZ,
        };
        units.push({
          id: `${inst.id}:${part.id}`, kind: 'part', role: part.role, part, inst,
          src: part.src, drawRect, screen, bounds,
          groundScreenY: toScreen({ x: inst.x + part.local.x, y: inst.y + part.local.y }, proj).y,
          localOrder: part.localOrder ?? 0,
          groupId: `seatGroup:${inst.id}`,
          // (2026-12-20 3사 취합안) 벽·문 가림 파츠는 전용 월드 기하(벽선·구간·출입구)를 함께 싣는다
          wallOccluder: !!variant.wallOccluder,
          wallMeta: variant.wallOccluder && variant.wall
            ? { axis: variant.wall.axis, line: variant.wall.line, s0: variant.wall.s0, s1: variant.wall.s1,
                thickness: variant.wall.thickness, portal: variant.portal || null }
            : null,
        });
      }
      // seat group order template (resolved against present units below)
      seatGroups.push({ id: `seatGroup:${inst.id}`, instId: inst.id, inst, variant });
    }

    // --- actor unit(s) ---
    for (const actorDef of this.world.actors.actors) {
      const actor = state.actors[actorDef.id];
      if (!actor) continue;
      const scale = actorDef.scale;
      const seatKey = actor.seatId || (actor.mode === 'settling' ? actor.targetSeat : null);
      const isSeated = (actor.mode === 'seated' || actor.mode === 'settling' || actor.pose === 'sit') && seatKey;
      if (isSeated && this.seats.has(seatKey)) {
        const seat = this.seats.get(seatKey);
        const pose = this.actorPose(actorDef, 'sit', seat.facing);
        // (2026-12-20) sit 다중 프레임: 피클 타이핑 4프레임처럼 frames>1·fps>0 이면
        //   state.clock 기준으로 프레임을 순환한다 (frozen 이면 clock 이 멈춰 정지).
        const sitFrame = (pose.frames > 1 && pose.fps > 0)
          ? (Math.floor((state.clock || 0) * pose.fps) % pose.frames)
          : 0;
        const drawRect = {
          x: seat.contact.x - pose.anchor[0] * scale,
          y: seat.contact.y - pose.anchor[1] * scale,
          w: 256 * scale, h: 256 * scale,
        };
        const fb = this.getFrameBounds(pose.src, sitFrame);
        const screen = {
          x: drawRect.x + fb.minX * scale, y: drawRect.y + fb.minY * scale,
          w: (fb.maxX - fb.minX + 1) * scale, h: (fb.maxY - fb.minY + 1) * scale,
        };
        units.push({
          id: `actor:${actorDef.id}`, kind: 'actor', actorId: actorDef.id, poseId: 'sit', pose, frame: sitFrame,
          src: pose.src, drawRect, screen,
          bounds: {
            minX: seat.ground.x - 0.36, maxX: seat.ground.x + 0.36,
            minY: seat.ground.y - 0.22, maxY: seat.ground.y + 0.22,
            minZ: 0, maxZ: 1.30,
          },
          groundScreenY: seat.screenGround.y,
          localOrder: 20,
          groupId: `seatGroup:${seat.furnitureId}`,
          seatId: seat.id,
          ground: { x: seat.ground.x, y: seat.ground.y },
          onWalkable: true,       // 착석 좌석은 통행 가능 구역으로 본다(가시 통행 타일)
          // (2026-12-21) 착석 손 복원(actor-hands) 후보 — v9.0 호환(활성 actors 에 hands 가 있을 때만)
          handsSettled: actor.mode === 'seated',
          handsSrc: (actor.mode === 'seated' && pose.hands && this.world.images[pose.hands]) ? pose.hands : null,
          // (2026-12-21 v9.1) 책상 위 양손 레이어(paws) — 착석 완료(mode==='seated')일 때만, 책상 있는 좌석 그룹에서만 그린다
          pawsSettled: actor.mode === 'seated',
          pawsSrc: (actor.mode === 'seated' && pose.paws && this.world.images[pose.paws.src]) ? pose.paws.src : null,
          pawsPose: pose.paws || null,
          seatSlotId: seat.slotId || 'seat_1',
        });
      } else {
        const poseId = actor.pose === 'walk' ? 'walk' : 'idle';
        const pose = this.actorPose(actorDef, poseId, actor.facing);
        const frame = poseId === 'walk' ? (Math.floor((actor.walkTime || 0) * pose.fps) % pose.frames) : 0;
        const g = toScreen({ x: actor.x, y: actor.y, z: 0 }, proj);
        const drawRect = {
          x: g.x - pose.anchor[0] * scale,
          y: g.y - pose.anchor[1] * scale,
          w: 256 * scale, h: 256 * scale,
        };
        const fb = this.getFrameBounds(pose.src, frame);
        const screen = {
          x: drawRect.x + fb.minX * scale, y: drawRect.y + fb.minY * scale,
          w: (fb.maxX - fb.minX + 1) * scale, h: (fb.maxY - fb.minY + 1) * scale,
        };
        units.push({
          id: `actor:${actorDef.id}`, kind: 'actor', actorId: actorDef.id, poseId, pose, frame,
          src: pose.src, drawRect, screen,
          bounds: {
            minX: actor.x - 0.34, maxX: actor.x + 0.34,
            minY: actor.y - 0.18, maxY: actor.y + 0.22,
            minZ: 0, maxZ: 1.35,
          },
          groundScreenY: g.y,
          localOrder: 20,
          groupId: null,
          ground: { x: actor.x, y: actor.y },
          onWalkable: isWalkableFloor(this.world.map, actor.x, actor.y),
        });
      }
    }

    // resolve seat-group orders: part ids + seated actor id (if present)
    const present = new Set(units.map(u => u.id));
    const resolvedGroups = [];
    for (const grp of seatGroups) {
      const entries = [];
      for (const o of grp.variant.order) {
        if (o.startsWith('actor:')) {
          const slotId = o.slice(6);
          const seatId = `${grp.instId}:${slotId}`;
          const seatedActor = Object.values(state.actors).find(a =>
            (a.seatId === seatId && a.mode === 'seated') ||
            (a.mode === 'settling' && a.targetSeat === seatId));
          const actorUnitId = seatedActor ? 'actor:' + seatedActor.id : null;
          if (actorUnitId && present.has(actorUnitId)) entries.push({ unitId: actorUnitId, slotId });
        } else {
          const id = `${grp.instId}:${o}`;
          if (present.has(id)) entries.push({ unitId: id, partId: o });
        }
      }
      // 의자 파츠는 감싸는 좌석의 배우보다 먼저(뒤) — 팔걸이가 캐릭터 위로 올라오지 않게
      const orderIds = normalizeSeatGroupOrder(entries, grp.variant).map(e => e.unitId);
      if (orderIds.length > 1) resolvedGroups.push({ id: grp.id, order: orderIds });
    }

    const orderResult = orderRenderUnits(units, { seatGroups: resolvedGroups });
    const baseById = new Map(units.map(u => [u.id, u]));
    // (2026-12-21) 착석 손 복원 유닛(actor-hands) — GPT 최종 승인안(제미나이·클로드 → GPT)
    //   kind:'actorHands' · role:'actor-hands' · slot:'actor-hands:seat_1' · localOrder:32
    //   · 착석 완료(mode==='seated') 상태에서만 생성한다(settling·이동·정지 중에는 0개)
    //   · drawRect·frame 은 착석 배우와 완전히 같은 스냅샷을 쓴다(위치·프레임 차이 0)
    //   · depth-DAG 에는 넣지 않고, 정렬이 끝난 뒤 같은 좌석 그룹의 monitor 바로 앞에 삽입한다
    //     (최종 순서: chair-back → chair-seat → actor:seat_1 → desk → keyboard → actor-hands:seat_1 → monitor)
    //   · desk·keyboard 가 실제로 가린 손 영역만 복원하도록 그 둘의 가림 rect 를 함께 싣는다
    //   · 이름표·선택 표시·히트테스트·좌석 점유 계산에는 참여하지 않는다(hitTest:false, kind!=='actor')
    const handUnits = [];
    for (const au of units) {
      if (au.kind !== 'actor' || au.poseId !== 'sit' || !au.handsSettled || !au.handsSrc) continue;
      const instId = String(au.groupId || '').replace(/^seatGroup:/, '');
      const maskParts = [`${instId}:desk`, `${instId}:keyboard`]
        .map(id => baseById.get(id)).filter(Boolean)
        .map(pu => ({ src: pu.src, x: Math.round(pu.drawRect.x), y: Math.round(pu.drawRect.y) }));
      handUnits.push({
        id: `actor:${au.actorId}:hands`, kind: 'actorHands', role: 'actor-hands',
        slot: `actor-hands:${au.seatSlotId || 'seat_1'}`,
        localOrder: 32, groupId: au.groupId, actorId: au.actorId, src: au.handsSrc,
        frame: au.frame, drawRect: au.drawRect, screen: au.screen, bounds: au.bounds,
        groundScreenY: au.groundScreenY, pose: au.pose, seatId: au.seatId,
        handOwnerUnitId: au.id, maskParts, hitTest: false,
      });
    }
    const orderFinal = orderResult.order.slice();
    for (const hu of handUnits) {
      let at = orderFinal.findIndex(id => {
        const pu = baseById.get(id);
        return pu && pu.groupId === hu.groupId && pu.role === 'monitor';
      });
      if (at < 0) {
        let last = -1;
        orderFinal.forEach((id, k) => { const pu = baseById.get(id); if (pu && pu.groupId === hu.groupId) last = k; });
        at = last + 1;
      }
      orderFinal.splice(at, 0, hu.id);
    }
    // (2026-12-21 v9.1) 표준 책상 세트 — 파생 레이어 유닛을 같은 좌석 그룹 안에 고정 순서로 끼운다:
    //   chair-back → chair-seat → actor → desk → desk-contact-ao → keyboard → paws-shadow → actor-paws → monitor
    //   · desk-contact-ao: 책상 상판 뒤 모서리(T→R) 접촉 AO (topSurfaceQuad 안으로 클립)
    //   · paws-shadow: sit_paws 알파를 아래로 dy 만큼 내리고 blur 해서 topSurfaceQuad 안에만 깐 그림자
    //   · actor-paws: sit_paws.png 4프레임(actor 와 같은 drawRect·frame) — desk·keyboard 다음, monitor 앞
    const derivedUnits = [];
    for (const grp of seatGroups) {
      const variant = grp.variant || {};
      const effects = variant.effects || {};
      const gid = `seatGroup:${grp.instId}`;
      const deskU = baseById.get(`${grp.instId}:desk`);
      const monId = `${grp.instId}:monitor`;
      const kbId = `${grp.instId}:keyboard`;
      if (!deskU || !Array.isArray(variant.topSurfaceQuad) || variant.topSurfaceQuad.length !== 4) continue;
      // topSurfaceQuad 는 desk 파츠 drawRect 좌상단 기준 logical px 오프셋(L,T,R,B) — 실제 그려지는 책상 스프라이트와 정확히 정합
      const dq = deskU.drawRect;
      const dqx = Math.round(dq.x), dqy = Math.round(dq.y);
      const quad = variant.topSurfaceQuad.map(([qx, qy]) => [dqx + qx, dqy + qy]);
      const ao = effects.deskContactAO;
      if (ao && ao.enabled) {
        const u = {
          id: `${grp.instId}:desk-contact-ao`, kind: 'deskContactAO', role: 'desk-contact-ao',
          groupId: gid, localOrder: 30.5, effects: ao, quad,
          drawRect: deskU.drawRect, screen: deskU.screen, bounds: deskU.bounds,
          groundScreenY: deskU.groundScreenY, hitTest: false,
        };
        derivedUnits.push(u);
        const at = orderFinal.indexOf(`${grp.instId}:desk`);
        if (at >= 0) orderFinal.splice(at + 1, 0, u.id);
      }
      const au = units.find(u => u.kind === 'actor' && u.groupId === gid && u.pawsSettled && u.pawsSrc);
      if (!au) continue;
      const sh = effects.pawsContactShadow;
      let insAt = orderFinal.indexOf(monId);
      if (insAt < 0) {
        const kbAt = orderFinal.indexOf(kbId);
        insAt = kbAt >= 0 ? kbAt + 1 : orderFinal.length;
      }
      const insertIds = [];
      if (sh && sh.enabled) {
        const su = {
          id: `actor:${au.actorId}:paws-shadow`, kind: 'actorPawsShadow', role: 'paws-shadow',
          groupId: gid, actorId: au.actorId, slot: `paws-shadow:${au.seatSlotId || 'seat_1'}`,
          localOrder: 31.5, src: au.pawsSrc, frame: au.frame, drawRect: au.drawRect, screen: au.screen,
          bounds: au.bounds, groundScreenY: au.groundScreenY, pose: au.pose, seatId: au.seatId,
          effects: sh, quad, hitTest: false,
        };
        derivedUnits.push(su); insertIds.push(su.id);
      }
      const pu = {
        id: `actor:${au.actorId}:paws`, kind: 'actorPaws', role: 'actor-paws',
        groupId: gid, actorId: au.actorId, slot: `actor-paws:${au.seatSlotId || 'seat_1'}`,
        localOrder: 32, src: au.pawsSrc, frame: au.frame, drawRect: au.drawRect, screen: au.screen,
        bounds: au.bounds, groundScreenY: au.groundScreenY, pose: au.pose, seatId: au.seatId,
        hitTest: false,
      };
      derivedUnits.push(pu); insertIds.push(pu.id);
      orderFinal.splice(insAt, 0, ...insertIds);
    }
    const byId = new Map(baseById);
    for (const hu of handUnits) byId.set(hu.id, hu);
    for (const du of derivedUnits) byId.set(du.id, du);
    const allUnits = units.concat(handUnits, derivedUnits);
    const orderIndex = new Map(orderFinal.map((id, i) => [id, i]));
    return {
      units: allUnits, baseUnits: units, byId, seatGroups: resolvedGroups, ...orderResult,
      orderDag: orderResult.order, order: orderFinal, handUnits, derivedUnits, orderIndex,
    };
  }

  /** (2026-12-21) 착석 손 복원(actorHands) — 원본 sit.png 의 손 영역(sit_hands.png)을
   *  desk·keyboard 가 실제로 가린 자리에만 복원한다.
   *  · 원본 sit.png 에도 손이 있으므로 그대로 덧그리면 반투명 경계가 두꺼워진다 → 오프스크린 버퍼에서
   *    sit_hands 알파에 desk·keyboard 합집합 알파 마스크를 destination-in 으로 씌운다.
   *  · 메인 캔버스에 destination-in 을 직접 쓰지 않는다. monitor 는 이 유닛 뒤에 그려져 계속 덮는다. */
  drawActorHands(ctx, u, state) {
    const img = this.world.images[u.src];
    if (!img) return;
    const cell = u.pose.cell || [256, 256];
    const dr = u.drawRect;
    const ox = Math.floor(dr.x), oy = Math.floor(dr.y);
    const w = Math.ceil(dr.x + dr.w) - ox + 2, h = Math.ceil(dr.y + dr.h) - oy + 2;
    if (!this.handsBuf || this.handsBuf.width < w || this.handsBuf.height < h) {
      this.handsBuf = document.createElement('canvas');
      this.handsBuf.width = Math.max(w, 128); this.handsBuf.height = Math.max(h, 128);
    }
    if (!this.handsMaskBuf || this.handsMaskBuf.width < w || this.handsMaskBuf.height < h) {
      this.handsMaskBuf = document.createElement('canvas');
      this.handsMaskBuf.width = Math.max(w, 128); this.handsMaskBuf.height = Math.max(h, 128);
    }
    const buf = this.handsBuf, bx = buf.getContext('2d');
    bx.setTransform(1, 0, 0, 1, 0, 0);
    bx.globalAlpha = 1;
    bx.globalCompositeOperation = 'source-over';
    bx.clearRect(0, 0, buf.width, buf.height);
    bx.drawImage(img, u.frame * cell[0], 0, cell[0], cell[1], dr.x - ox, dr.y - oy, dr.w, dr.h);
    const mk = this.handsMaskBuf, mx = mk.getContext('2d');
    mx.setTransform(1, 0, 0, 1, 0, 0);
    mx.globalAlpha = 1;
    mx.globalCompositeOperation = 'source-over';
    mx.clearRect(0, 0, mk.width, mk.height);
    for (const mp of (u.maskParts || [])) {
      const mimg = this.world.images[mp.src];
      if (mimg) mx.drawImage(mimg, mp.x - ox, mp.y - oy);
    }
    bx.globalCompositeOperation = 'destination-in';
    bx.drawImage(mk, 0, 0);
    bx.globalCompositeOperation = 'source-over';
    ctx.drawImage(buf, 0, 0, w, h, ox, oy, w, h);
  }

  /** (2026-12-21 v9.1) 책상 상판 뒤 모서리(T→R) 접촉 AO — topSurfaceQuad 안으로 클립한 얇은 선. */
  drawDeskContactAO(ctx, u) {
    const e = u.effects, q = u.quad;
    if (!e || !e.enabled || !q || q.length !== 4) return;
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(q[0][0], q[0][1]);
    for (let i = 1; i < q.length; i++) ctx.lineTo(q[i][0], q[i][1]);
    ctx.closePath();
    ctx.clip();
    ctx.filter = `blur(${e.blurPx != null ? e.blurPx : 0.8}px)`;
    ctx.strokeStyle = `rgba(${e.color[0]},${e.color[1]},${e.color[2]},${e.alpha})`;
    ctx.lineWidth = e.widthPx || 1.5;
    ctx.lineCap = 'round';
    const off = (e.widthPx || 1.5) * 0.5;
    ctx.beginPath();
    ctx.moveTo(q[1][0] + off * 0.2, q[1][1] + off);
    ctx.lineTo(q[2][0] + off * 0.2, q[2][1] + off);
    ctx.stroke();
    ctx.restore();
  }

  /** (2026-12-21 v9.1) 양손 접촉 그림자 — sit_paws 알파를 tint 후 아래로 dy 내리고 blur 해서 topSurfaceQuad 안에만 깐다. */
  drawActorPawsShadow(ctx, u) {
    const e = u.effects, q = u.quad, img = this.world.images[u.src];
    if (!e || !e.enabled || !img || !q || q.length !== 4) return;
    const cell = (u.pose && u.pose.cell) || [256, 256];
    const dr = u.drawRect;
    const w = Math.max(1, Math.ceil(dr.w)), h = Math.max(1, Math.ceil(dr.h));
    if (!this.pawsShadowBuf || this.pawsShadowBuf.width < w || this.pawsShadowBuf.height < h) {
      this.pawsShadowBuf = document.createElement('canvas');
      this.pawsShadowBuf.width = Math.max(w, 128); this.pawsShadowBuf.height = Math.max(h, 128);
    }
    const buf = this.pawsShadowBuf, bx = buf.getContext('2d');
    bx.setTransform(1, 0, 0, 1, 0, 0);
    bx.globalCompositeOperation = 'source-over';
    bx.globalAlpha = 1;
    bx.clearRect(0, 0, buf.width, buf.height);
    bx.drawImage(img, u.frame * cell[0], 0, cell[0], cell[1], 0, 0, dr.w, dr.h);
    bx.globalCompositeOperation = 'source-in';
    bx.fillStyle = `rgb(${e.color[0]},${e.color[1]},${e.color[2]})`;
    bx.fillRect(0, 0, dr.w, dr.h);
    bx.globalCompositeOperation = 'source-over';
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(q[0][0], q[0][1]);
    for (let i = 1; i < q.length; i++) ctx.lineTo(q[i][0], q[i][1]);
    ctx.closePath();
    ctx.clip();
    ctx.globalAlpha = e.alpha != null ? e.alpha : 0.3;
    ctx.filter = `blur(${e.blurPx != null ? e.blurPx : 2.2}px)`;
    ctx.drawImage(buf, 0, 0, dr.w, dr.h, dr.x, dr.y + (e.dy || 0), dr.w, dr.h);
    ctx.restore();
  }

  /** (2026-12-21 v9.1) 책상 위 양손 레이어(actor-paws) — 착석 배우와 같은 drawRect·frame 으로 sit_paws.png 를 그린다. */
  drawActorPaws(ctx, u) {
    const img = this.world.images[u.src];
    if (!img) return;
    const cell = (u.pose && u.pose.cell) || [256, 256];
    const s = this.world.actors.actors.find(a => a.id === u.actorId).scale;
    ctx.drawImage(img, u.frame * cell[0], 0, cell[0], cell[1], u.drawRect.x, u.drawRect.y, cell[0] * s, cell[1] * s);
  }

  drawUnit(ctx, u, state) {
    if (u.kind === 'part') {
      ctx.drawImage(this.world.images[u.src], Math.round(u.drawRect.x), Math.round(u.drawRect.y));
      return;
    }
    if (u.kind === 'actorHands') { this.drawActorHands(ctx, u, state); return; }
    if (u.kind === 'deskContactAO') { this.drawDeskContactAO(ctx, u); return; }
    if (u.kind === 'actorPawsShadow') { this.drawActorPawsShadow(ctx, u); return; }
    if (u.kind === 'actorPaws') { this.drawActorPaws(ctx, u); return; }
    // actor
    const img = this.world.images[u.src];
    const cell = u.pose.cell;
    const s = this.world.actors.actors.find(a => a.id === u.actorId).scale;
    ctx.drawImage(
      img, u.frame * cell[0], 0, cell[0], cell[1],
      u.drawRect.x, u.drawRect.y, cell[0] * s, cell[1] * s
    );
  }

  /** contact shadow / ambient occlusion ellipse (L2 of the layer order).
   *  `core` gives the tight, darker pool that makes a leg or a foot sit *on*
   *  the floor instead of hovering above it. */
  drawShadows(ctx, state, preset, built) {
    const proj = this.proj;
    const sh = preset.shadow || { alpha: 0.16, offsetX: 0, offsetY: 3 };
    const alpha0 = sh.alpha || 0.16;
    const aoOn = this.aoEnabled !== false;
    this.lastShadowInfo = { furniture: 0, legs: 0, seats: 0, actors: 0 };
    const ellipse = (cx, cy, rx, ry, alpha, opts = {}) => {
      const ox = opts.offsetX != null ? opts.offsetX : (sh.offsetX || 0);
      const oy = opts.offsetY != null ? opts.offsetY : (sh.offsetY || 0);
      ctx.save();
      ctx.translate(cx + ox, cy + oy);
      ctx.scale(rx, ry);
      const g = ctx.createRadialGradient(0, 0, opts.core ? 0.42 : 0.15, 0, 0, 1);
      const col = opts.color || '92, 70, 44';
      g.addColorStop(0, `rgba(${col}, ${alpha})`);
      g.addColorStop(opts.core ? 0.62 : 0.7, `rgba(${col}, ${alpha * (opts.core ? 0.72 : 0.55)})`);
      g.addColorStop(1, `rgba(${col}, 0)`);
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(0, 0, 1, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    };
    for (const inst of this.world.map.furniture || []) {
      const def = this.world.catalog.defs.find(d => d.id === inst.defId);
      const variant = def?.variants?.[inst.facing];
      const fp = variant?.footprint || { w: 2, d: 1 };
      // P2-C: 배경 그림에 이미 그려진 접지 그림자를 쓰는 가구는 추가 AO 타원을 그리지 않는다
      if (variant && variant.noShadow) continue;
      const c = toScreen({ x: inst.x + fp.w / 2, y: inst.y + fp.d / 2 }, proj);
      ellipse(c.x, c.y + 6, 68 * (fp.w / 2) * 0.75, 20, alpha0 * 1.15);
      // AO: one tight pool under every leg (data-driven, furniture-catalog `ao`)
      const ao = variant?.ao;
      if (aoOn) for (const [lx, ly] of (ao?.legs || [])) {
        const p = toScreen({ x: inst.x + lx, y: inst.y + ly }, proj);
        const r = ao.legRadiusPx || 11;
        this.lastShadowInfo.legs++;
        ellipse(p.x, p.y, r, r * 0.44, alpha0 * (ao.legAlphaScale || 1.9),
          { core: true, offsetX: 0, offsetY: 1.2 });
      }
      // the whole slab also holds a soft body pool that hugs the footprint edge
      if (aoOn && ao?.bodyPool !== false) {
        ellipse(c.x, c.y + 5, 74 * (fp.w / 2) * 0.72, 15, alpha0 * 0.55,
          { core: true, offsetX: 0, offsetY: 0 });
      }
      this.lastShadowInfo.furniture++;
    }
    for (const seat of this.seats.values()) {
      ellipse(seat.screenGround.x, seat.screenGround.y, 34, 13, alpha0);
      if (aoOn) {
        this.lastShadowInfo.seats++;
        ellipse(seat.screenGround.x, seat.screenGround.y, 20, 8, alpha0 * 0.85,
          { core: true, offsetX: 0, offsetY: 1 });
      }
    }
    for (const a of Object.values(state.actors)) {
      if (a.mode === 'seated' || a.pose === 'sit') continue;
      const g = toScreen({ x: a.x, y: a.y }, proj);
      ellipse(g.x, g.y, 24, 9, alpha0 * 0.95);
      if (aoOn) {
        this.lastShadowInfo.actors++;
        // AO under both feet: the sprite's contact span is 36px wide at scale .55
        ellipse(g.x, g.y, 13.5, 5.4, alpha0 * 1.5, { core: true, offsetX: 0, offsetY: 1 });
      }
    }
  }

  /** the window glass mask (data/v9/map.json → weatherAreas[].mask),
   *  cached as a scratch canvas the size of the mask crop */
  glassLayer() {
    const area = (this.world.map.weatherAreas || []).find(a => a.mask && this.world.images[a.mask.src]);
    if (!area) return null;
    const m = area.mask;
    if (!this._glassLayer || this._glassMask !== m) {
      const c = document.createElement('canvas');
      c.width = m.w; c.height = m.h;
      this._glassLayer = { canvas: c, ctx: c.getContext('2d'), mask: m, img: this.world.images[m.src] };
      this._glassMask = m;
    }
    return this._glassLayer;
  }

  /** clear the glass scratch layer and make it ready to paint (layer origin = mask.x/y) */
  beginGlass() {
    const g = this.glassLayer();
    if (!g) return null;
    const L = g.ctx;
    L.setTransform(1, 0, 0, 1, 0, 0);
    L.globalCompositeOperation = 'source-over';
    L.globalAlpha = 1;
    L.clearRect(0, 0, g.canvas.width, g.canvas.height);
    L.translate(-g.mask.x, -g.mask.y);
    return g;
  }

  /** clip whatever was painted on the scratch layer to the glass panes and stamp it */
  endGlass(ctx) {
    const g = this.glassLayer();
    if (!g) return;
    const L = g.ctx;
    L.setTransform(1, 0, 0, 1, 0, 0);
    L.globalAlpha = 1;
    L.globalCompositeOperation = 'destination-in';
    L.drawImage(g.img, 0, 0);
    L.globalCompositeOperation = 'source-over';
    ctx.drawImage(g.canvas, 0, 0, g.canvas.width, g.canvas.height,
      g.mask.x, g.mask.y, g.canvas.width, g.canvas.height);
  }

  drawEmissives(ctx, state, preset, built) {
    // soft light pool in front of every monitor; drawn in screen blend so it
    // spills past the monitor silhouette instead of filling it
    for (const u of built.units) {
      if (u.kind !== 'part' || !u.part.emissive) continue;
      const em = u.part.emissive;
      const cx = u.drawRect.x + (em.cx != null ? em.cx : 160);
      const cy = u.drawRect.y + (em.cy != null ? em.cy : 182);
      const R = (em.radiusPx || 46) * 1.55;
      ctx.save();
      ctx.globalCompositeOperation = 'screen';
      const g = ctx.createRadialGradient(cx, cy, 1, cx, cy, R);
      g.addColorStop(0, 'rgba(255, 236, 176, 0.55)');
      g.addColorStop(0.32, 'rgba(255, 216, 122, 0.30)');
      g.addColorStop(0.68, 'rgba(255, 200, 100, 0.10)');
      g.addColorStop(1, 'rgba(255, 190, 90, 0)');
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(cx, cy, R, 0, Math.PI * 2);
      ctx.fill();
      // small hot core on the monitor face
      const g2 = ctx.createRadialGradient(cx, cy - 18, 1, cx, cy - 18, 16);
      g2.addColorStop(0, 'rgba(255, 248, 214, 0.55)');
      g2.addColorStop(1, 'rgba(255, 232, 160, 0)');
      ctx.fillStyle = g2;
      ctx.beginPath();
      ctx.arc(cx, cy - 18, 16, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }
  }

  drawWeather(ctx, state, preset) {
    const kind = preset.weather;
    if (!kind) return;
    const g = this.beginGlass();
    if (!g) return;
    // particles live on the scratch layer, in logical canvas coordinates, and are
    // cut to the real glass panes at the end: the cream mullions and the frame
    // therefore stay *in front* of the rain/snow (P2-3 창살 깊이)
    const L = g.ctx;
    // P2-C: 창 3개(대표실 1 + AI 사무실 2) 각각의 유리 영역 상자 안에서만 파티클을 뿌린다.
    // 마스크 알파로 잘리므로 창살·창틀·벽에는 그려지지 않는다.
    const area = (this.world.map.weatherAreas || []).find(a => a.mask);
    const wins = (area && area.windows && area.windows.length)
      ? area.windows.map(w => w.bbox)
      : [[g.mask.x, g.mask.y, g.mask.w, g.mask.h]];
    const t = state.clock || 0;
    if (kind === 'rain') {
      const n = preset.weatherCount || 70;
      L.strokeStyle = 'rgba(214, 232, 250, 0.72)';
      L.lineWidth = 1.3;
      L.beginPath();
      for (let i = 0; i < n; i++) {
        const [bx0, by0, bw, bh] = wins[i % wins.length];
        const seed = (i * 9301 + 49297) % 233280 / 233280;
        const seed2 = (i * 4177 + 12345) % 18731 / 18731;
        const sp = 190 + seed * 120;
        const yy = by0 + ((seed2 * bh + t * sp) % bh);
        const xx = bx0 + ((seed * bw + t * 26 + yy * 0.10) % bw);
        const len = 9 + seed2 * 8;
        L.moveTo(xx, yy);
        L.lineTo(xx - len * 0.28, yy + len);
      }
      L.stroke();
    } else if (kind === 'snow') {
      const n = preset.weatherCount || 60;
      L.fillStyle = 'rgba(255, 255, 255, 0.9)';
      for (let i = 0; i < n; i++) {
        const [bx0, by0, bw, bh] = wins[i % wins.length];
        const seed = (i * 7919 + 104729) % 233280 / 233280;
        const seed2 = (i * 3571 + 7919) % 18731 / 18731;
        const sp = 22 + seed * 22;
        const yy = by0 + ((seed2 * bh + t * sp) % bh);
        const xx = bx0 + ((seed * bw + Math.sin(t * 1.4 + i) * 6 + bw) % bw);
        const r = 1.1 + seed2 * 1.7;
        L.beginPath();
        L.arc(xx, yy, r, 0, Math.PI * 2);
        L.fill();
      }
    }
    L.setTransform(1, 0, 0, 1, 0, 0);
    this.endGlass(ctx);
  }

  /** night glass: only what is *outside* the window goes dark — the interior
   *  keeps its warm light. The pane mask (six panes, mullions excluded) makes
   *  the tint follow the real window instead of a diagonal band (P2-4). */
  drawGlassTint(ctx, preset) {
    if (!preset.weatherTint) return;
    const g = this.beginGlass();
    if (!g) return;
    const L = g.ctx;
    const { x, y, w, h } = g.mask;
    const grad = L.createLinearGradient(x, y, x + w * 0.35, y + h);
    const top = preset.weatherTintTop || '#141C33';
    const bot = preset.weatherTint || '#1E2742';
    grad.addColorStop(0, top);
    grad.addColorStop(0.55, preset.weatherTint || '#1E2742');
    grad.addColorStop(1, preset.weatherTintBottom || '#2A3550');
    L.fillStyle = grad;
    L.fillRect(x, y, w, h);
    L.setTransform(1, 0, 0, 1, 0, 0);
    L.globalCompositeOperation = 'destination-in';
    L.drawImage(g.img, 0, 0);
    L.globalCompositeOperation = 'source-over';
    const prev = ctx.globalAlpha;
    ctx.globalAlpha = prev * (preset.weatherTintAlpha != null ? preset.weatherTintAlpha : 0.74);
    ctx.drawImage(g.canvas, 0, 0, g.canvas.width, g.canvas.height, x, y, w, h);
    ctx.globalAlpha = prev;
  }

  /** narrow canvases (mobile) cannot show a 10.5px pill: it lands under 5 CSS px
   *  (2026-12-21) 경계값 600 → 620: 홈 카메라 fit 후 390px 폰 캔버스 폭이 598~601px 로
   *  오가면서 점(dot)↔알약(pill) 표시가 1px 차이로 뒤집히지 않게 여유를 둔다. */
  isCompactHud() {
    const w = this.canvas && this.canvas.clientWidth;
    return !!w && w > 0 && w < 620;
  }

  /** scratch layer for the selection marks (see drawSelection) */
  selectionLayer() {
    if (!this.selLayer) {
      this.selLayer = document.createElement('canvas');
      this.selLayer.width = 512;
      this.selLayer.height = 512;
    }
    return this.selLayer;
  }

  /** tinted copy of the selected character's silhouette, used for the rim glow */
  tintedActor(u) {
    const cell = u.pose.cell;
    const def = this.world.actors.actors.find(a => a.id === u.actorId);
    const s = def.scale;
    const cw = Math.round(cell[0] * s), ch = Math.round(cell[1] * s);
    if (!this.tintLayer) {
      this.tintLayer = document.createElement('canvas');
      this.tintLayer.width = 320;
      this.tintLayer.height = 320;
    }
    const t = this.tintLayer;
    const x = t.getContext('2d');
    x.setTransform(1, 0, 0, 1, 0, 0);
    x.globalCompositeOperation = 'source-over';
    x.clearRect(0, 0, t.width, t.height);
    const img = this.world.images[u.src];
    x.drawImage(img, u.frame * cell[0], 0, cell[0], cell[1], 0, 0, cw, ch);
    x.globalCompositeOperation = 'source-in';
    x.fillStyle = 'rgba(255, 196, 118, 1)';
    x.fillRect(0, 0, cw, ch);
    x.globalCompositeOperation = 'source-over';
    return { canvas: t, w: cw, h: ch };
  }

  /** selection = soft halo + rim light behind the character (painted under the
   *  depth units) and the name plate glow in the HUD. No furniture pixel ever
   *  receives the mark: the furniture silhouettes are cut out of the mark layer. */
  drawSelection(ctx, state, built) {
    const sel = state.ui && state.ui.selected;
    if (!sel) { this.lastSelectionInfo = null; return; }
    const u = built.byId.get('actor:' + sel);
    if (!u) return;
    let gx = u.screen.x + u.screen.w / 2;
    let gy = u.screen.y + u.screen.h;
    const seat = u.seatId && this.seats.get(u.seatId);
    const actor = state.actors && state.actors[sel];
    if (seat) { gx = seat.screenGround.x; gy = seat.screenGround.y; }
    else if (actor) { const g = toScreen({ x: actor.x, y: actor.y }, this.proj); gx = g.x; gy = g.y; }
    const rx = Math.max(20, u.screen.w * 0.42);
    const ry = rx * 0.36;
    const hx = u.screen.x + u.screen.w / 2;
    const hyd = u.screen.y + u.screen.h * 0.42;
    const R = Math.max(40, u.screen.w * 1.05);
    // the floor under a seated character is covered by its own desk and chair:
    // the floor ring only exists while the floor is actually visible (standing / walking)
    const showRing = !seat;

    // mark bounding box (ring + halo + sprite rim), clamped to the canvas
    const bx0 = Math.max(0, Math.floor(Math.min(showRing ? gx - rx : hx - R, hx - R, u.drawRect.x - 6) - 2));
    const by0 = Math.max(0, Math.floor(Math.min(showRing ? gy - ry : hyd - R, hyd - R, u.drawRect.y - 6) - 2));
    const bx1 = Math.min(W, Math.ceil(Math.max(showRing ? gx + rx : hx + R, hx + R, u.drawRect.x + u.drawRect.w + 6) + 2));
    const by1 = Math.min(H, Math.ceil(Math.max(showRing ? gy + ry : hyd + R, hyd + R, u.drawRect.y + u.drawRect.h + 6) + 2));
    const bw = bx1 - bx0, bh = by1 - by0;
    if (bw <= 0 || bh <= 0 || bw > 512 || bh > 512) return;

    const L = this.selectionLayer();
    const lctx = L.getContext('2d');
    lctx.setTransform(1, 0, 0, 1, 0, 0);
    lctx.globalCompositeOperation = 'source-over';
    lctx.globalAlpha = 1;
    lctx.clearRect(0, 0, L.width, L.height);
    lctx.save();
    lctx.translate(-bx0, -by0);
    if (showRing) {
      // warm floor pool under the character
      const pool = lctx.createRadialGradient(gx, gy, 1, gx, gy, rx * 1.15);
      pool.addColorStop(0, 'rgba(255, 196, 118, 0.34)');
      pool.addColorStop(0.62, 'rgba(246, 168, 96, 0.16)');
      pool.addColorStop(1, 'rgba(240, 150, 74, 0)');
      lctx.save();
      lctx.translate(gx, gy);
      lctx.scale(1, ry / rx);
      lctx.fillStyle = pool;
      lctx.beginPath();
      lctx.arc(0, 0, rx * 1.15, 0, Math.PI * 2);
      lctx.fill();
      lctx.restore();
      // the ring itself: clay-coral outer, cream inner highlight
      lctx.beginPath();
      lctx.ellipse(gx, gy, rx, ry, 0, 0, Math.PI * 2);
      lctx.strokeStyle = 'rgba(240, 150, 74, 0.95)';
      lctx.lineWidth = 3;
      lctx.stroke();
      lctx.beginPath();
      lctx.ellipse(gx, gy, Math.max(4, rx - 3.5), Math.max(2, ry - 2.2), 0, 0, Math.PI * 2);
      lctx.strokeStyle = 'rgba(255, 243, 214, 0.78)';
      lctx.lineWidth = 1.6;
      lctx.stroke();
    }
    // soft halo behind the character (screen blend keeps it airy)
    lctx.globalCompositeOperation = 'screen';
    const halo = lctx.createRadialGradient(hx, hyd, R * 0.16, hx, hyd, R);
    halo.addColorStop(0, 'rgba(255, 240, 205, 0.60)');
    halo.addColorStop(0.38, 'rgba(255, 223, 170, 0.34)');
    halo.addColorStop(0.7, 'rgba(255, 206, 140, 0.14)');
    halo.addColorStop(1, 'rgba(255, 200, 130, 0)');
    lctx.fillStyle = halo;
    lctx.beginPath();
    lctx.arc(hx, hyd, R, 0, Math.PI * 2);
    lctx.fill();
    // rim light: the character's own silhouette, grown by 3px and hollowed out
    const tint = this.tintedActor(u);
    const tx = Math.round(u.drawRect.x) - bx0, ty = Math.round(u.drawRect.y) - by0;
    lctx.globalCompositeOperation = 'source-over';
    lctx.globalAlpha = 0.5;
    for (let a = 0; a < 8; a++) {
      const th = (a / 8) * Math.PI * 2;
      lctx.drawImage(tint.canvas, 0, 0, tint.w, tint.h,
        tx + Math.cos(th) * 3.2, ty + Math.sin(th) * 3.2, tint.w, tint.h);
    }
    lctx.globalAlpha = 1;
    lctx.globalCompositeOperation = 'destination-out';
    const img = this.world.images[u.src];
    lctx.drawImage(img, u.frame * u.pose.cell[0], 0, u.pose.cell[0], u.pose.cell[1], tx, ty, tint.w, tint.h);
    lctx.globalCompositeOperation = 'source-over';
    lctx.restore();

    // cut the furniture silhouettes (occupancy, not their bounding boxes) out of
    // the mark layer: the desk top / monitor / chair can never receive the mark
    lctx.setTransform(1, 0, 0, 1, 0, 0);
    lctx.globalCompositeOperation = 'destination-out';
    for (const pu of built.units) {
      if (pu.kind !== 'part') continue;
      if (pu.screen.x + pu.screen.w <= bx0 || bx1 <= pu.screen.x) continue;
      if (pu.screen.y + pu.screen.h <= by0 || by1 <= pu.screen.y) continue;
      const img = this.world.images[pu.src];
      if (!img) continue;
      lctx.drawImage(img, Math.round(pu.drawRect.x) - bx0, Math.round(pu.drawRect.y) - by0);
    }
    lctx.globalCompositeOperation = 'source-over';
    ctx.drawImage(L, 0, 0, bw, bh, bx0, by0, bw, bh);
    // QA hook: what the mark covered this frame
    this.lastSelectionInfo = { actorId: sel, seated: !!seat, ring: showRing, box: [bx0, by0, bw, bh], haloR: Math.round(R) };
  }

  /** status dot for narrow canvases: no pill text that renders below ~5 CSS px */
  drawHudDot(ctx, it, cx, cy, selected) {
    const col = (it.st && it.st.color) ? it.st.color : '#C9B49B';
    ctx.save();
    if (selected) {
      ctx.beginPath();
      ctx.arc(cx, cy, 13.5, 0, Math.PI * 2);
      ctx.strokeStyle = 'rgba(240, 150, 74, 0.95)';
      ctx.lineWidth = 2.4;
      ctx.stroke();
    }
    ctx.beginPath();
    ctx.arc(cx, cy, selected ? 9.5 : 8, 0, Math.PI * 2);
    ctx.fillStyle = col;
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = 'rgba(255, 251, 238, 0.95)';
    ctx.stroke();
    ctx.restore();
  }

  /** 하단 이름·상태 표시창(점/배지)과 머리 위 말풍선, 겹침 회피 포함 (§3.4 · 2026-12-20 하단 이동) */
  drawHUD(ctx, state, built) {
    const ui = state.ui || {};
    const statuses = ui.statuses || {};
    const bubbles = ui.bubbles || {};
    const compact = this.isCompactHud();
    const items = [];
    const actorBoxes = [];
    for (const u of built.units) {
      if (u.kind !== 'actor') continue;
      actorBoxes.push(u.screen);
      const def = this.world.actors.actors.find(a => a.id === u.actorId);
      const sc = def.scale;
      const ha = u.pose.headAnchor || [128, 40];
      items.push({
        id: u.actorId, def, name: def.displayName,
        hx: u.drawRect.x + ha[0] * sc,
        hy: u.drawRect.y + ha[1] * sc,
        fx: u.drawRect.x + u.pose.anchor[0] * sc,   // 발끝·착석 기준점 x
        fy: u.groundScreenY,                        // 발끝(서기/걷기) 또는 좌석 바닥선(앉기) y
        st: statuses[u.actorId] || null,
        bubble: bubbles[u.actorId] || null,
      });
    }
    items.sort((a, b) => a.fy - b.fy);              // 뒤(위)에서 앞(아래) 순으로 자리를 잡는다

    const clampX = (x, w) => Math.max(HUD_EDGE, Math.min(1200 - HUD_EDGE - w, x));
    const placed = [];          // 이미 그린 HUD 박스(하단 표시창 + 말풍선)
    const outBoxes = [];        // this.lastHudBoxes — 실제로 그린 박스들
    const footers = [];         // QA 기록
    for (const it of items) {
      ctx.save();
      let markW, markH, badgeLabel = '', badgeW = 0, nameW = 0;
      if (compact) {
        markW = 17; markH = 17;
      } else {
        ctx.font = '700 10.5px system-ui, sans-serif';
        nameW = ctx.measureText(it.name).width;
        ctx.font = '700 9px system-ui, sans-serif';
        badgeLabel = it.st ? (it.st.label || '') : '';
        badgeW = badgeLabel ? ctx.measureText(badgeLabel).width + 14 : 0;
        markW = Math.round(nameW + 14 + badgeW);
        markH = 16;
      }

      // --- 하단 이름·상태 표시창: 발끝/좌석 바닥선 아래.
      //     다른 캐릭터의 화면 실루엣이나 이미 놓인 HUD 박스와 겹치면 가까운 빈 자리로 밀어 낸다.
      const baseX = Math.round(it.fx - markW / 2);
      const baseTop = Math.round(it.fy) + HUD_FOOT_GAP;
      const blocks = placed.concat(actorBoxes);
      let footBox = null, footDx = 0, footDy = 0;
      for (const o of HUD_FOOT_OFFSETS) {
        const x = baseX + o.dx, y = baseTop + o.dy;
        if (x < HUD_EDGE || y < HUD_EDGE || x + markW > 1200 - HUD_EDGE || y + markH > 800 - HUD_EDGE) continue;
        const r = { x, y, w: markW, h: markH };
        if (blocks.some(b => intersects(b, r))) continue;
        footBox = r; footDx = o.dx; footDy = o.dy; break;
      }
      if (!footBox) {
        footBox = { x: clampX(baseX, markW), y: Math.max(HUD_EDGE, Math.min(800 - HUD_EDGE - markH, baseTop)), w: markW, h: markH };
      }
      const px = footBox.x, py = footBox.y;

      // --- 말풍선: 기존처럼 머리 위(headAnchor). 이름표와 분리되어 있고 서로 겹치면 위로 올린다.
      //     (2026-12-21) 캐릭터 실루엣과도 겹치지 않게 가로로 살짝 밀거나 위로 올린다 —
      //     걷는 캐릭터의 말풍선이 옆 책상 앞 캐릭터의 머리·어깨를 덮지 않도록.
      let bubbleBox = null;
      if (it.bubble) {
        ctx.font = '500 10.5px system-ui, sans-serif';
        const lines = wrapText(ctx, it.bubble.text || it.bubble, 176, 2);
        const bw = Math.round(Math.max(...lines.map(l => ctx.measureText(l).width)) + 18);
        const bh = lines.length * 13 + 12;
        const bx = clampX(Math.round(it.hx - bw / 2), bw);
        const by0 = Math.round(it.hy - HUD_HEAD_GAP - bh);
        const blocksB = placed.concat(actorBoxes);
        const okCand = (x, y) => {
          if (x < HUD_EDGE || y < HUD_EDGE || x + bw > 1200 - HUD_EDGE || y + bh > 800 - HUD_EDGE) return null;
          const cand = { x, y, w: bw, h: bh };
          return blocksB.some(p => intersects(p, cand)) ? null : cand;
        };
        outer: for (let lift = 0; lift <= 99; lift += 9) {
          for (const dx of [0, 12, -12, 24, -24, 36, -36, 48, -48]) {
            const cand = okCand(clampX(bx + dx, bw), Math.max(HUD_EDGE, by0 - lift));
            if (cand) { bubbleBox = Object.assign({ lines }, cand); break outer; }
          }
        }
        if (!bubbleBox) bubbleBox = Object.assign({ lines }, { x: bx, y: Math.max(HUD_EDGE, by0), w: bw, h: bh });
      }
      const bubbleY = bubbleBox ? bubbleBox.y : 0;
      ctx.restore();

      const isSel = ui.selected === it.id;
      ctx.save();
      ctx.textBaseline = 'middle';
      if (compact) {
        this.drawHudDot(ctx, it, px + markW / 2, py + markH / 2, isSel);
      } else {
        // pill — the selected name plate gets the clay-coral fill plus a cream rim
        roundRectPath(ctx, px, py, markW, markH, 8);
        if (isSel) {
          ctx.save();
          ctx.shadowColor = 'rgba(255, 214, 148, 0.85)';
          ctx.shadowBlur = 9;
          ctx.fillStyle = 'rgba(206, 124, 34, 0.96)';
          ctx.fill();
          ctx.restore();
        }
        ctx.fillStyle = isSel ? 'rgba(206, 124, 34, 0.96)' : 'rgba(38, 30, 22, 0.80)';
        ctx.fill();
        if (isSel) {
          roundRectPath(ctx, px + 1.6, py + 1.6, markW - 3.2, markH - 3.2, 7);
          ctx.strokeStyle = 'rgba(255, 246, 224, 0.72)';
          ctx.lineWidth = 1.3;
          ctx.stroke();
        }
        // 가로로 밀어 낸 이름표(예: 피클·GPT)는 자기 캐릭터 쪽을 가리키는 쐐기 꼬리를 단다
        if (footDx !== 0) {
          const tx = Math.max(px + 8, Math.min(px + markW - 8, it.fx));
          ctx.beginPath();
          ctx.moveTo(tx - 4.5, py + 0.5);
          ctx.lineTo(tx, py - 4.5);
          ctx.lineTo(tx + 4.5, py + 0.5);
          ctx.closePath();
          ctx.fillStyle = isSel ? 'rgba(206, 124, 34, 0.96)' : 'rgba(38, 30, 22, 0.80)';
          ctx.fill();
        }
        ctx.font = '700 10.5px system-ui, sans-serif';
        ctx.fillStyle = '#FFF8EC';
        ctx.textAlign = 'left';
        ctx.fillText(it.name, px + 8, py + markH / 2 + 0.5);
        if (badgeLabel) {
          const bx = px + 8 + nameW + 5;
          roundRectPath(ctx, bx, py + 2.5, badgeW, markH - 5, 5.5);
          ctx.fillStyle = it.st.color || '#8B93A3';
          ctx.fill();
          ctx.font = '700 9px system-ui, sans-serif';
          ctx.fillStyle = '#FFFDF6';
          ctx.textAlign = 'center';
          ctx.fillText(badgeLabel, bx + badgeW / 2, py + markH / 2 + 0.5);
        }
      }
      // bubble
      if (bubbleBox) {
        const tx = Math.max(bubbleBox.x + 6, Math.min(bubbleBox.x + bubbleBox.w - 6, it.hx));
        roundRectPath(ctx, bubbleBox.x, bubbleY, bubbleBox.w, bubbleBox.h, 8);
        ctx.fillStyle = 'rgba(255, 253, 246, 0.97)';
        ctx.fill();
        ctx.strokeStyle = 'rgba(150, 120, 84, 0.5)';
        ctx.lineWidth = 1;
        ctx.stroke();
        ctx.beginPath();
        ctx.moveTo(tx - 4.5, bubbleY + bubbleBox.h - 0.5);
        ctx.lineTo(tx, bubbleY + bubbleBox.h + 4.5);
        ctx.lineTo(tx + 4.5, bubbleY + bubbleBox.h - 0.5);
        ctx.closePath();
        ctx.fill();
        ctx.fillStyle = '#4A3A28';
        ctx.font = '500 10.5px system-ui, sans-serif';
        ctx.textAlign = 'center';
        bubbleBox.lines.forEach((line, i) => {
          ctx.fillText(line, bubbleBox.x + bubbleBox.w / 2, bubbleY + 11 + i * 13);
        });
      }
      ctx.restore();
      placed.push(footBox); outBoxes.push(footBox);
      if (bubbleBox) { placed.push({ x: bubbleBox.x, y: bubbleBox.y, w: bubbleBox.w, h: bubbleBox.h }); outBoxes.push({ x: bubbleBox.x, y: bubbleBox.y, w: bubbleBox.w, h: bubbleBox.h }); }
      footers.push({ id: it.id, x: px, y: py, w: markW, h: markH, dx: footDx, dy: footDy, base: [baseX, baseTop], bubble: bubbleBox ? { x: bubbleBox.x, y: bubbleBox.y, w: bubbleBox.w, h: bubbleBox.h } : null });
    }
    // measurement hook for QA (D5): the boxes actually painted this frame
    this.lastHudBoxes = outBoxes;
    this.lastHudCompact = compact;
    this.lastHudFooters = footers;
  }

  drawGrid(ctx, proj) {
    ctx.save();
    ctx.strokeStyle = 'rgba(70, 110, 200, 0.32)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (let i = 0; i <= proj.cols; i++) {
      const a = toScreen({ x: i, y: 0 }, proj), b = toScreen({ x: i, y: proj.rows }, proj);
      ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y);
    }
    for (let j = 0; j <= proj.rows; j++) {
      const a = toScreen({ x: 0, y: j }, proj), b = toScreen({ x: proj.cols, y: j }, proj);
      ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y);
    }
    ctx.stroke();
    // origin + axes
    const o = toScreen({ x: 0, y: 0 }, proj);
    ctx.strokeStyle = 'rgba(210, 90, 40, 0.9)';
    ctx.lineWidth = 2;
    const axx = toScreen({ x: 3, y: 0 }, proj);
    ctx.beginPath(); ctx.moveTo(o.x, o.y); ctx.lineTo(axx.x, axx.y); ctx.stroke();
    ctx.strokeStyle = 'rgba(40, 100, 190, 0.9)';
    const axy = toScreen({ x: 0, y: 3 }, proj);
    ctx.beginPath(); ctx.moveTo(o.x, o.y); ctx.lineTo(axy.x, axy.y); ctx.stroke();
    ctx.fillStyle = 'rgba(30,30,30,0.85)';
    ctx.font = '10px system-ui, sans-serif';
    ctx.fillText(`origin (0,0) = (${o.x.toFixed(0)}, ${o.y.toFixed(0)})`, o.x + 6, o.y - 6);
    ctx.restore();
  }

  drawAnchors(ctx, state, built) {
    ctx.save();
    ctx.font = '10px ui-monospace, monospace';
    const cross = (x, y, color, label, r = 7) => {
      ctx.strokeStyle = color; ctx.fillStyle = color; ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(x - r, y); ctx.lineTo(x + r, y);
      ctx.moveTo(x, y - r); ctx.lineTo(x, y + r);
      ctx.stroke();
      ctx.beginPath(); ctx.arc(x, y, 2.2, 0, Math.PI * 2); ctx.fill();
      if (label) { ctx.fillStyle = 'rgba(255,255,255,0.85)'; ctx.fillText(label, x + 8, y - 6); ctx.fillStyle = color; }
    };
    for (const seat of this.seats.values()) {
      cross(seat.contact.x, seat.contact.y, '#d33', `contact (${seat.contact.x.toFixed(1)}, ${seat.contact.y.toFixed(1)})`);
      cross(seat.screenGround.x, seat.screenGround.y, '#e07b20', `seat ground (${seat.screenGround.x.toFixed(1)}, ${seat.screenGround.y.toFixed(1)})`);
      cross(seat.entryScreen.x, seat.entryScreen.y, '#2e9e5b', `entry (${seat.entryScreen.x.toFixed(1)}, ${seat.entryScreen.y.toFixed(1)})`);
    }
    for (const u of built.units) {
      if (u.kind !== 'actor') continue;
      const s = this.world.actors.actors.find(a => a.id === u.actorId).scale;
      const ax = u.drawRect.x + u.pose.anchor[0] * s;
      const ay = u.drawRect.y + u.pose.anchor[1] * s;
      const ha = u.pose.headAnchor || [128, 40];
      cross(ax, ay, '#b23bd6', `anchor ${u.poseId} (${ax.toFixed(1)}, ${ay.toFixed(1)})`);
      cross(u.drawRect.x + ha[0] * s, u.drawRect.y + ha[1] * s, '#8a5ad6', 'head');
    }
    const probe = state.debug.probe;
    if (probe) {
      const g = toGrid(probe, this.proj);
      cross(probe.x, probe.y, '#111', `probe px(${probe.x.toFixed(0)},${probe.y.toFixed(0)}) grid(${g.x.toFixed(2)},${g.y.toFixed(2)})`, 12);
      ctx.beginPath(); ctx.arc(probe.x, probe.y, 12, 0, Math.PI * 2); ctx.strokeStyle = '#111'; ctx.lineWidth = 1; ctx.stroke();
    }
    ctx.restore();
  }

  drawBounds(ctx, built) {
    ctx.save();
    ctx.font = '10px ui-monospace, monospace';
    built.units.forEach((u) => {
      const idx = built.orderIndex.get(u.id);
      const col = u.kind === 'actor' ? 'rgba(178, 59, 214, 0.9)' : 'rgba(30, 120, 190, 0.85)';
      ctx.strokeStyle = col;
      ctx.lineWidth = 1.2;
      ctx.strokeRect(u.screen.x + 0.5, u.screen.y + 0.5, u.screen.w - 1, u.screen.h - 1);
      ctx.fillStyle = col;
      ctx.fillText(`#${idx} ${u.id}`, u.screen.x + 2, u.screen.y - 3);
    });
    ctx.restore();
  }

  drawSeatDebug(ctx) {
    ctx.save();
    for (const seat of this.seats.values()) {
      ctx.strokeStyle = 'rgba(46, 158, 91, 0.9)';
      ctx.setLineDash([5, 4]);
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(seat.entryScreen.x, seat.entryScreen.y);
      ctx.lineTo(seat.screenGround.x, seat.screenGround.y);
      ctx.stroke();
      ctx.setLineDash([]);
      const inst = this.world.map.furniture.find(f => f.id === seat.furnitureId);
      const def = this.world.catalog.defs.find(d => d.id === inst.defId);
      const fp = def.variants[inst.facing].footprint;
      const pts = [[0, 0], [fp.w, 0], [fp.w, fp.d], [0, fp.d]].map(([dx, dy]) =>
        toScreen({ x: inst.x + dx, y: inst.y + dy }, this.proj));
      ctx.strokeStyle = 'rgba(224, 123, 32, 0.85)';
      ctx.beginPath();
      pts.forEach((p, i) => i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y));
      ctx.closePath();
      ctx.stroke();
    }
    ctx.restore();
  }

  draw(state) {
    const ctx = this.ctx;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.globalAlpha = 1;
    ctx.globalCompositeOperation = 'source-over';
    const preset = (this.world.environments.presets || []).find(e => e.id === state.preset) || this.world.environments.presets[0];

    ctx.drawImage(this.world.images[this.world.map.room.src], 0, 0, W, H);
    const built = this.buildUnits(state);
    this.lastBuild = built;

    this.drawShadows(ctx, state, preset, built);
    this.drawSelection(ctx, state, built);
    for (const id of built.order) this.drawUnit(ctx, built.byId.get(id), state);

    ctx.save();
    ctx.globalCompositeOperation = preset.blend || 'multiply';
    ctx.globalAlpha = preset.opacity;
    ctx.fillStyle = preset.color;
    ctx.fillRect(0, 0, W, H);
    ctx.restore();

    // 밤에만: 창유리 바깥을 차분한 밤 톤으로 (실내 벽·바닥은 건드리지 않는다)
    this.drawGlassTint(ctx, preset);

    if (preset.weatherAdd) {
      ctx.save();
      ctx.globalCompositeOperation = 'screen';
      ctx.globalAlpha = preset.weatherAdd.opacity;
      ctx.fillStyle = preset.weatherAdd.color;
      ctx.fillRect(0, 0, W, H);
      ctx.restore();
    }
    if (preset.emissive) this.drawEmissives(ctx, state, preset, built);
    if (preset.weather) this.drawWeather(ctx, state, preset);
    this.drawHUD(ctx, state, built);

    const dbg = state.debug || {};
    if (dbg.grid) this.drawGrid(ctx, this.proj);
    if (dbg.seat) this.drawSeatDebug(ctx);
    if (dbg.bounds) this.drawBounds(ctx, built);
    if (dbg.anchors) this.drawAnchors(ctx, state, built);
    return built;
  }

  // ------------------------------------------------------------------
  // test helpers (offscreen layers for pixel checks)
  // ------------------------------------------------------------------
  renderLayerCanvas(state, filterFn) {
    const c = document.createElement('canvas');
    c.width = W; c.height = H;
    const x = c.getContext('2d', { willReadFrequently: true });
    const built = this.lastBuild || this.buildUnits(state);
    for (const id of built.order) {
      const u = built.byId.get(id);
      if (filterFn(u)) this.drawUnit(x, u, state);
    }
    return c;
  }

  actorLayer(state, actorId) {
    return this.renderLayerCanvas(state, u => u.kind === 'actor' && u.actorId === actorId);
  }

  occluderLayer(state, actorId) {
    // parts drawn in front of this seated actor (desk-top / monitor / anything later in order)
    const built = this.lastBuild || this.buildUnits(state);
    const id = actorId || (built.units.find(u => u.kind === 'actor') || {}).actorId;
    const actorIdx = built.orderIndex.get('actor:' + id);
    return this.renderLayerCanvas(state, u => u.kind === 'part' && built.orderIndex.get(u.id) > actorIdx);
  }

  /** actor under a logical canvas point (front-most by draw order) */
  hitTest(state, pt) {
    const built = this.lastBuild || this.buildUnits(state);
    let best = null;
    for (const u of built.units) {
      if (u.kind !== 'actor') continue;
      if (pt.x >= u.screen.x && pt.x <= u.screen.x + u.screen.w &&
          pt.y >= u.screen.y && pt.y <= u.screen.y + u.screen.h) {
        if (!best || built.orderIndex.get(u.id) > built.orderIndex.get(best.id)) best = u;
      }
    }
    return best ? best.actorId : null;
  }
}

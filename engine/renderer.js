// MY AI OFFICE v9.0 — renderer.js
// Draws the scene in layer order (reconstruction-plan §2.1):
//   L0 room base -> L2 contact shadows -> L3 depth-DAG units ->
//   L4 environment multiply -> L5 emissives + weather (clipped) -> HUD -> debug.
// Positions come only from the locked projection + catalog/actor data.

import { toScreen, toGrid, DEFAULT_PROJECTION } from './projection.js';
import { orderRenderUnits, edgeList } from './depth-dag.js';

const W = 1200, H = 800;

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

export class Renderer {
  constructor(world, canvas) {
    this.world = world;
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.seats = new Map();
    this.frameBoundsCache = new Map();
    this.temp = document.createElement('canvas');
    this.temp.width = W; this.temp.height = H;
    this.tctx = this.temp.getContext('2d');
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
        });
      }
      // seat group order template (resolved against present units below)
      seatGroups.push({ id: `seatGroup:${inst.id}`, instId: inst.id, variant });
    }

    // --- actor unit(s) ---
    for (const actorDef of this.world.actors.actors) {
      const actor = state.actors[actorDef.id];
      if (!actor) continue;
      const scale = actorDef.scale;
      const isSeated = (actor.mode === 'seated' || actor.pose === 'sit') && actor.seatId;
      if (isSeated && this.seats.has(actor.seatId)) {
        const seat = this.seats.get(actor.seatId);
        const pose = this.actorPose(actorDef, 'sit', seat.facing);
        const drawRect = {
          x: seat.contact.x - pose.anchor[0] * scale,
          y: seat.contact.y - pose.anchor[1] * scale,
          w: 256 * scale, h: 256 * scale,
        };
        const fb = this.getFrameBounds(pose.src, 0);
        const screen = {
          x: drawRect.x + fb.minX * scale, y: drawRect.y + fb.minY * scale,
          w: (fb.maxX - fb.minX + 1) * scale, h: (fb.maxY - fb.minY + 1) * scale,
        };
        units.push({
          id: `actor:${actorDef.id}`, kind: 'actor', actorId: actorDef.id, poseId: 'sit', pose, frame: 0,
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
        });
      }
    }

    // resolve seat-group orders: part ids + seated actor id (if present)
    const present = new Set(units.map(u => u.id));
    const resolvedGroups = [];
    for (const grp of seatGroups) {
      const orderIds = [];
      for (const o of grp.variant.order) {
        if (o.startsWith('actor:')) {
          const slotId = o.slice(6);
          const seatId = `${grp.instId}:${slotId}`;
          const seatedActor = Object.values(state.actors).find(a => a.seatId === seatId && a.mode === 'seated');
          const actorUnitId = seatedActor ? 'actor:' + seatedActor.id : null;
          if (actorUnitId && present.has(actorUnitId)) orderIds.push(actorUnitId);
        } else {
          const id = `${grp.instId}:${o}`;
          if (present.has(id)) orderIds.push(id);
        }
      }
      if (orderIds.length > 1) resolvedGroups.push({ id: grp.id, order: orderIds });
    }

    const orderResult = orderRenderUnits(units, { seatGroups: resolvedGroups });
    const byId = new Map(units.map(u => [u.id, u]));
    const orderIndex = new Map(orderResult.order.map((id, i) => [id, i]));
    return { units, byId, seatGroups: resolvedGroups, ...orderResult, orderIndex };
  }

  drawUnit(ctx, u, state) {
    if (u.kind === 'part') {
      ctx.drawImage(this.world.images[u.src], Math.round(u.drawRect.x), Math.round(u.drawRect.y));
      return;
    }
    // actor
    const img = this.world.images[u.src];
    const cell = u.pose.cell;
    const s = this.world.actors.actors.find(a => a.id === u.actorId).scale;
    ctx.drawImage(
      img, u.frame * cell[0], 0, cell[0], cell[1],
      u.drawRect.x, u.drawRect.y, cell[0] * s, cell[1] * s
    );
  }

  drawShadows(ctx, state, preset, built) {
    const proj = this.proj;
    const sh = preset.shadow || { alpha: 0.16, offsetX: 0, offsetY: 3 };
    const ellipse = (cx, cy, rx, ry, alpha) => {
      ctx.save();
      ctx.translate(cx + (sh.offsetX || 0), cy + (sh.offsetY || 0));
      ctx.scale(rx, ry);
      const g = ctx.createRadialGradient(0, 0, 0.15, 0, 0, 1);
      g.addColorStop(0, `rgba(92, 70, 44, ${alpha})`);
      g.addColorStop(0.7, `rgba(92, 70, 44, ${alpha * 0.55})`);
      g.addColorStop(1, 'rgba(92, 70, 44, 0)');
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(0, 0, 1, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    };
    for (const inst of this.world.map.furniture || []) {
      const def = this.world.catalog.defs.find(d => d.id === inst.defId);
      const fp = def?.variants?.[inst.facing]?.footprint || { w: 2, d: 1 };
      const c = toScreen({ x: inst.x + fp.w / 2, y: inst.y + fp.d / 2 }, proj);
      ellipse(c.x, c.y + 6, 68 * (fp.w / 2) * 0.75, 20, (sh.alpha || 0.16) * 1.15);
    }
    for (const seat of this.seats.values()) {
      ellipse(seat.screenGround.x, seat.screenGround.y, 34, 13, sh.alpha || 0.16);
    }
    for (const a of Object.values(state.actors)) {
      if (a.mode === 'seated' || a.pose === 'sit') continue;
      const g = toScreen({ x: a.x, y: a.y }, proj);
      ellipse(g.x, g.y, 24, 9, (sh.alpha || 0.16) * 0.95);
    }
  }

  drawEmissives(ctx, state, preset, built) {
    const tc = this.tctx;
    for (const u of built.units) {
      if (u.kind !== 'part' || !u.part.emissive) continue;
      tc.setTransform(1, 0, 0, 1, 0, 0);
      tc.globalCompositeOperation = 'source-over';
      tc.clearRect(0, 0, W, H);
      tc.drawImage(this.world.images[u.src], Math.round(u.drawRect.x), Math.round(u.drawRect.y));
      tc.globalCompositeOperation = 'source-atop';
      // glow centred on monitor body area (art anchorPx 160,214; body around y 170)
      const cx = u.drawRect.x + 160;
      const cy = u.drawRect.y + 176;
      const R = u.part.emissive.radiusPx || 46;
      const g = tc.createRadialGradient(cx, cy, 2, cx, cy, R);
      g.addColorStop(0, 'rgba(255, 232, 140, 1)');
      g.addColorStop(0.55, 'rgba(255, 214, 110, 0.75)');
      g.addColorStop(1, 'rgba(255, 200, 90, 0)');
      tc.fillStyle = g;
      tc.fillRect(u.drawRect.x, u.drawRect.y, u.drawRect.w, u.drawRect.h);
      tc.globalCompositeOperation = 'source-over';
      ctx.save();
      ctx.globalCompositeOperation = 'screen';
      ctx.globalAlpha = 0.92;
      ctx.drawImage(this.temp, 0, 0);
      ctx.restore();
    }
  }

  drawWeather(ctx, state, preset) {
    const areas = this.world.map.weatherAreas || [];
    if (!areas.length) return;
    const kind = preset.weather;
    const t = state.clock || 0;
    ctx.save();
    for (const area of areas) {
      ctx.save();
      ctx.beginPath();
      area.polygon.forEach(([x, y], i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y));
      ctx.closePath();
      ctx.clip();
      const xs = area.polygon.map(p => p[0]), ys = area.polygon.map(p => p[1]);
      const bx0 = Math.min(...xs), bx1 = Math.max(...xs), by0 = Math.min(...ys), by1 = Math.max(...ys);
      const bw = bx1 - bx0, bh = by1 - by0;
      if (kind === 'rain') {
        const n = preset.weatherCount || 70;
        ctx.strokeStyle = 'rgba(214, 232, 250, 0.72)';
        ctx.lineWidth = 1.3;
        ctx.beginPath();
        for (let i = 0; i < n; i++) {
          const seed = (i * 9301 + 49297) % 233280 / 233280;
          const seed2 = (i * 4177 + 12345) % 18731 / 18731;
          const sp = 190 + seed * 120;
          const yy = by0 + ((seed2 * bh + t * sp) % bh);
          const xx = bx0 + ((seed * bw + t * 26 + yy * 0.10) % bw);
          const len = 9 + seed2 * 8;
          ctx.moveTo(xx, yy);
          ctx.lineTo(xx - len * 0.28, yy + len);
        }
        ctx.stroke();
      } else if (kind === 'snow') {
        const n = preset.weatherCount || 60;
        ctx.fillStyle = 'rgba(255, 255, 255, 0.9)';
        for (let i = 0; i < n; i++) {
          const seed = (i * 7919 + 104729) % 233280 / 233280;
          const seed2 = (i * 3571 + 7919) % 18731 / 18731;
          const sp = 22 + seed * 22;
          const yy = by0 + ((seed2 * bh + t * sp) % bh);
          const xx = bx0 + ((seed * bw + Math.sin(t * 1.4 + i) * 6 + bw) % bw);
          const r = 1.1 + seed2 * 1.7;
          ctx.beginPath();
          ctx.arc(xx, yy, r, 0, Math.PI * 2);
          ctx.fill();
        }
      }
      ctx.restore();
    }
    ctx.restore();
  }

  drawHUD(ctx, state, built) {
    for (const u of built.units) {
      if (u.kind !== 'actor') continue;
      const s = this.world.actors.actors.find(a => a.id === u.actorId).scale;
      const ha = u.pose.headAnchor || [128, 40];
      const hx = u.drawRect.x + ha[0] * s;
      const hy = u.drawRect.y + ha[1] * s;
      const label = 'GPT';
      ctx.save();
      ctx.font = '600 10px system-ui, sans-serif';
      const w = 34, h = 15;
      const x = hx - w / 2, y = hy - h - 6;
      roundRectPath(ctx, x, y, w, h, 5);
      ctx.fillStyle = 'rgba(28, 34, 46, 0.82)';
      ctx.fill();
      ctx.fillStyle = '#fff';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(label, hx, y + h / 2 + 0.5);
      ctx.restore();
    }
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
    for (const id of built.order) this.drawUnit(ctx, built.byId.get(id), state);

    ctx.save();
    ctx.globalCompositeOperation = preset.blend || 'multiply';
    ctx.globalAlpha = preset.opacity;
    ctx.fillStyle = preset.color;
    ctx.fillRect(0, 0, W, H);
    ctx.restore();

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

  actorLayer(state, actorId = 'gpt') {
    return this.renderLayerCanvas(state, u => u.kind === 'actor' && u.actorId === actorId);
  }

  occluderLayer(state) {
    // parts in front of the seated actor: desk-top / monitor (and anything after actor in order)
    const built = this.lastBuild || this.buildUnits(state);
    const actorIdx = built.orderIndex.get('actor:' + 'gpt');
    return this.renderLayerCanvas(state, u => u.kind === 'part' && built.orderIndex.get(u.id) > actorIdx);
  }
}

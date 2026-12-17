// MY AI OFFICE v9.0 — seat.js
// Seat resolution + simple seat state machine:
//   idle -> (walk) -> toEntry -> seated -> toSpawn -> idle
// Reservation: a seat is reserved for exactly one actor from requestSit until
// the actor completes the exit walk (single occupancy, no double booking).
// Phase 1: single desk/seat, walking is straight-line to the entry point.

import { toScreen } from './projection.js';

export function resolveSeat(instance, catalog, slotId, projection) {
  const def = catalog.defs.find(d => d.id === instance.defId);
  if (!def) throw new Error(`unknown defId ${instance.defId}`);
  const variant = def.variants[instance.facing];
  if (!variant) throw new Error(`no variant ${instance.facing} for ${instance.defId}`);
  const slot = variant.slots.find(s => s.id === slotId);
  if (!slot) throw new Error(`no slot ${slotId} on ${instance.defId}`);
  const ground = {
    x: instance.x + slot.groundLocal.x,
    y: instance.y + slot.groundLocal.y,
    z: 0,
  };
  const g = toScreen(ground, projection);
  const contact = {
    x: g.x + (slot.pxOffset?.x || 0),
    y: g.y - slot.seatHeightPx + (slot.pxOffset?.y || 0),
  };
  const entry = {
    x: instance.x + slot.entryLocal.x,
    y: instance.y + slot.entryLocal.y,
    z: 0,
  };
  return {
    id: `${instance.id}:${slot.id}`,
    furnitureId: instance.id,
    slotId: slot.id,
    ground,
    screenGround: g,
    contact,
    seatHeightPx: slot.seatHeightPx,
    pxOffset: slot.pxOffset || { x: 0, y: 0 },
    entry,
    entryScreen: toScreen(entry, projection),
    facing: slot.facing,
    capacity: slot.capacity,
  };
}

export class SeatController {
  constructor(world) {
    this.world = world;
    this.proj = world.map.projection;
    this.seats = new Map();
    this.reservations = new Map(); // seatId -> actorId
    this.spawns = new Map();
    this.actors = {};
    this.events = [];
    this.speed = 2.6; // tiles / second
    this._seq = 0;
    this._buildSeats();
    this._initActors();
  }

  _buildSeats() {
    for (const inst of this.world.map.furniture || []) {
      const def = this.world.catalog.defs.find(d => d.id === inst.defId);
      const variant = def?.variants?.[inst.facing];
      if (!variant) continue;
      for (const slot of variant.slots || []) {
        const seat = resolveSeat(inst, this.world.catalog, slot.id, this.proj);
        this.seats.set(seat.id, seat);
      }
    }
  }

  _initActors() {
    for (const sp of this.world.map.spawns || []) {
      this.spawns.set(sp.actorId, { x: sp.x, y: sp.y });
    }
    for (const a of this.world.actors.actors) {
      const sp = this.spawns.get(a.id) || { x: 1, y: 1 };
      this.actors[a.id] = {
        id: a.id,
        x: sp.x, y: sp.y,
        pose: 'idle',
        facing: 'SW',
        seatId: null,
        mode: 'idle',        // idle | toEntry | seated | toSpawn
        targetSeat: null,
        walkTime: 0,
        walkDist: 0,
        facingVec: { x: 0, y: 1 },
      };
    }
  }

  _emit(ev) {
    ev.seq = ++this._seq;
    this.events.push(ev);
    if (this.events.length > 500) this.events.shift();
    return ev;
  }

  getSeat(seatId) { return this.seats.get(seatId) || null; }
  reservedBy(seatId) { return this.reservations.get(seatId) || null; }
  occupantOf(seatId) {
    const id = this.reservations.get(seatId);
    if (!id) return null;
    const a = this.actors[id];
    return a && a.mode === 'seated' ? id : null;
  }
  getActor(actorId) { return this.actors[actorId] || null; }
  isSeated(actorId) { return this.actors[actorId]?.mode === 'seated'; }
  seatOfActor(actorId) {
    const a = this.actors[actorId];
    return a && a.seatId ? this.getSeat(a.seatId) : null;
  }

  requestSit(actorId, seatId) {
    const actor = this.actors[actorId];
    const seat = this.seats.get(seatId);
    if (!actor) return { ok: false, reason: 'unknown_actor' };
    if (!seat) return { ok: false, reason: 'unknown_seat' };
    if (actor.mode !== 'idle') return { ok: false, reason: 'actor_busy', mode: actor.mode };
    const holder = this.reservations.get(seatId);
    if (holder && holder !== actorId) return { ok: false, reason: 'seat_reserved', by: holder };
    if (holder === actorId) return { ok: false, reason: 'already_reserved' };
    this.reservations.set(seatId, actorId);
    actor.mode = 'toEntry';
    actor.targetSeat = seatId;
    actor.pose = 'walk';
    actor.walkTime = 0;
    this._emit({ type: 'seatRequested', actorId, seatId });
    return { ok: true, seatId };
  }

  requestLeave(actorId) {
    const actor = this.actors[actorId];
    if (!actor) return { ok: false, reason: 'unknown_actor' };
    if (actor.mode !== 'seated') return { ok: false, reason: 'not_seated', mode: actor.mode };
    actor.mode = 'toSpawn';
    actor.pose = 'walk';
    actor.walkTime = 0;
    this._emit({ type: 'leaveRequested', actorId, seatId: actor.seatId });
    return { ok: true };
  }

  _moveToward(actor, tx, ty, dt) {
    const dx = tx - actor.x, dy = ty - actor.y;
    const dist = Math.hypot(dx, dy);
    const step = this.speed * dt;
    if (dist <= Math.max(step, 1e-4)) {
      actor.x = tx; actor.y = ty;
      actor.walkDist += dist;
      return true; // arrived
    }
    actor.x += dx / dist * step;
    actor.y += dy / dist * step;
    actor.walkDist += step;
    actor.facingVec = { x: dx / dist, y: dy / dist };
    // facing label (+x=SE, -x=NW, +y=SW, -y=NE); Phase1 renders SW sprite only
    actor.facing = Math.abs(dx) >= Math.abs(dy)
      ? (dx >= 0 ? 'SE' : 'NW')
      : (dy >= 0 ? 'SW' : 'NE');
    return false;
  }

  update(dt) {
    const out = [];
    for (const actor of Object.values(this.actors)) {
      if (actor.mode === 'toEntry') {
        const seat = this.getSeat(actor.targetSeat);
        if (!seat) { actor.mode = 'idle'; actor.pose = 'idle'; continue; }
        if (actor.walkTime >= 0 && actor.walkDist === 0 && (actor.x !== seat.entry.x || actor.y !== seat.entry.y)) {
          // walking starts from current position
        }
        const arrived = this._moveToward(actor, seat.entry.x, seat.entry.y, dt);
        actor.walkTime += dt;
        if (arrived) {
          actor.x = seat.ground.x;
          actor.y = seat.ground.y;
          actor.seatId = seat.id;
          actor.mode = 'seated';
          actor.pose = 'sit';
          out.push(this._emit({ type: 'seatChanged', actorId: actor.id, seatId: seat.id, seated: true }));
        }
      } else if (actor.mode === 'seated') {
        actor.pose = 'sit';
      } else if (actor.mode === 'toSpawn') {
        const sp = this.spawns.get(actor.id) || { x: 1, y: 1 };
        const arrived = this._moveToward(actor, sp.x, sp.y, dt);
        actor.walkTime += dt;
        if (arrived) {
          const seatId = actor.seatId;
          actor.seatId = null;
          actor.mode = 'idle';
          actor.pose = 'idle';
          actor.walkDist = 0;
          if (seatId) this.reservations.delete(seatId);
          out.push(this._emit({ type: 'seatChanged', actorId: actor.id, seatId, seated: false }));
        }
      }
    }
    return out;
  }
}

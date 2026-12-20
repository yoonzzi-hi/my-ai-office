// MY AI OFFICE v9.0 — seat.js
// Seat resolution + seat state machine on top of the grid navigator.
//
//   idle --requestSit--> toEntry --(walk path)--> seated
//   seated --requestLeave--> toSpawn --(step out + walk path)--> idle
//   seated --requestStroll--> strolling --(stops + wait)--> settling --> seated
//     (a stroll keeps the actor's own seat reserved; it is used for the 자율 산책
//      and the '산책·모션 확인' tour — see app/office.js)
//
// Reservation rules:
//   - a seat is reserved for exactly one actor from requestSit until the exit
//     walk ends (single occupancy, no double booking)
//   - the entry point of a seat is reserved as well, so two actors never try
//     to snap into adjacent seats through the same tile
//   - a rejected request never changes state; the caller decides what to do
//   - seatChanged is a SCREEN event: it never triggers any work/GAS write.

import { toScreen } from './projection.js';
import { NavigationGrid } from './navigation.js';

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
    zone: instance.zone || null,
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
  constructor(world, opts = {}) {
    this.world = world;
    this.proj = world.map.projection;
    this.nav = opts.nav || new NavigationGrid(world.map, world.catalog, opts.navOptions || {});
    this.seats = new Map();
    this.reservations = new Map();   // seatId -> actorId
    this.entryReservations = new Map(); // "x,y" -> actorId
    this.spawns = new Map();
    this.actors = {};
    this.events = [];
    this.speed = opts.speed ?? 2.4;  // tiles / second
    this.turnSpeed = opts.turnSpeed ?? 0.22;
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
    const assigned = new Map(); // actorId -> seatId
    for (const [actorId, seatId] of Object.entries(this.world.map.assignments || {})) {
      assigned.set(actorId, seatId);
    }
    for (const a of this.world.actors.actors) {
      const sp = this.spawns.get(a.id) || { x: 1, y: 1 };
      this.actors[a.id] = {
        id: a.id,
        x: sp.x, y: sp.y,
        pose: 'idle',
        facing: 'SW',
        seatId: null,
        homeSeatId: assigned.get(a.id) || null,
        mode: 'idle',          // idle | toEntry | seated | toSpawn
        targetSeat: null,
        path: [],
        pathIndex: 0,
        walkTime: 0,
        walkDist: 0,
        facingVec: { x: 0, y: 1 },
        waited: 0,
        blocked: 0,
      };
    }
  }

  _emit(ev) {
    ev.seq = ++this._seq;
    ev.t = Date.now();
    this.events.push(ev);
    if (this.events.length > 800) this.events.shift();
    return ev;
  }

  getSeat(seatId) { return this.seats.get(seatId) || null; }
  reservedBy(seatId) { return this.reservations.get(seatId) || null; }
  entryKey(seat) { return seat.entry.x.toFixed(2) + ',' + seat.entry.y.toFixed(2); }
  entryReservedBy(seat) { return this.entryReservations.get(this.entryKey(seat)) || null; }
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
  actorAtSeat(slotId) {
    return Object.values(this.actors).find(a => a.seatId === slotId && a.mode === 'seated') || null;
  }

  _release(actor) {
    const seatId = actor.seatId;
    if (seatId) {
      if (this.reservations.get(seatId) === actor.id) this.reservations.delete(seatId);
      const seat = this.getSeat(seatId);
      if (seat && this.entryReservations.get(this.entryKey(seat)) === actor.id) {
        this.entryReservations.delete(this.entryKey(seat));
      }
    }
    actor.seatId = null;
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
    const entryHolder = this.entryReservedBy(seat);
    if (entryHolder && entryHolder !== actorId) return { ok: false, reason: 'entry_reserved', by: entryHolder };
    const path = this.nav.findPath({ x: actor.x, y: actor.y }, seat.entry);
    if (!path) return { ok: false, reason: 'no_path' };
    this.reservations.set(seatId, actorId);
    this.entryReservations.set(this.entryKey(seat), actorId);
    actor.mode = 'toEntry';
    actor.targetSeat = seatId;
    actor.pose = 'walk';
    actor.path = path;
    actor.pathIndex = 0;
    actor.walkTime = 0;
    actor.waited = 0;
    this._emit({ type: 'seatRequested', actorId, seatId, pathLen: path.length });
    return { ok: true, seatId, pathLen: path.length };
  }

  requestLeave(actorId) {
    const actor = this.actors[actorId];
    if (!actor) return { ok: false, reason: 'unknown_actor' };
    if (actor.mode !== 'seated') return { ok: false, reason: 'not_seated', mode: actor.mode };
    const sp = this.spawns.get(actorId) || { x: 1, y: 1 };
    const seat = this.getSeat(actor.seatId);
    const path = this.nav.findPath(seat ? seat.entry : { x: actor.x, y: actor.y }, sp);
    if (!path) return { ok: false, reason: 'no_path' };
    actor.mode = 'toSpawn';
    actor.pose = 'walk';
    actor.steppedOut = false;
    actor.path = path;
    actor.pathIndex = 0;
    actor.walkTime = 0;
    this._emit({ type: 'leaveRequested', actorId, seatId: actor.seatId, pathLen: path.length });
    return { ok: true };
  }

  /** 서 있던 자리에서 일어나 stops([{x,y,wait}])를 차례로 걷고, 잠시 머문 뒤
   *  제자리(seat.entry)로 돌아와 다시 앉는다. 좌석 예약은 도는 동안 그대로 유지된다.
   *  - mode: 'strolling' · phase: 'out'(다음 지점으로) | 'wait'(머무는 중) | 'back'(복귀)
   *  - 도중에는 actor.seatId 가 남아 있어 다른 배우가 이 좌석을 잡을 수 없다. */
  requestStroll(actorId, stops, opts = {}) {
    const actor = this.actors[actorId];
    if (!actor) return { ok: false, reason: 'unknown_actor' };
    if (actor.mode !== 'seated') return { ok: false, reason: 'not_seated', mode: actor.mode };
    const seat = this.getSeat(actor.seatId);
    if (!seat) return { ok: false, reason: 'no_seat' };
    const list = (Array.isArray(stops) ? stops : [])
      .filter((p) => p && Number.isFinite(p.x) && Number.isFinite(p.y))
      .map((p) => ({ x: p.x, y: p.y, wait: Math.max(0, Number(p.wait || p.waitSec || 0) || 0) }));
    if (!list.length) return { ok: false, reason: 'no_stops' };
    const p0 = this.nav.findPath(seat.entry, list[0]);
    if (!p0) return { ok: false, reason: 'no_path' };
    actor.mode = 'strolling';
    actor.pose = 'walk';
    actor.steppedOut = false;
    actor.stroll = { stops: list, next: 0, phase: 'out', waitLeft: 0, startedAt: Date.now() };
    actor.path = p0;
    actor.pathIndex = 0;
    actor.walkTime = 0;
    actor.walkDist = 0;
    this._emit({ type: 'strollStarted', actorId, seatId: actor.seatId, pathLen: p0.length, stops: list.length });
    return { ok: true, seatId: actor.seatId, stops: list.length, pathLen: p0.length };
  }

  /** 산책 중인 배우를 곧바로 제자리로 돌려보낸다(회의 시작·업무 배정·수동 조작 때). */
  cancelStroll(actorId) {
    const actor = this.actors[actorId];
    if (!actor || actor.mode !== 'strolling' || !actor.stroll) return { ok: false, reason: 'not_strolling' };
    const seat = this.getSeat(actor.seatId);
    const st = actor.stroll;
    st.next = st.stops.length;
    if (!seat) {
      // 좌석이 사라졌으면 그 자리에서 서기 상태로 정리한다
      actor.stroll = null; actor.mode = 'idle'; actor.pose = 'idle'; actor.path = []; actor.pathIndex = 0;
      if (actor.seatId && this.reservations.get(actor.seatId) === actor.id) this.reservations.delete(actor.seatId);
      actor.seatId = null;
      return { ok: true, seatId: null };
    }
    const back = this.nav.findPath({ x: actor.x, y: actor.y }, seat.entry);
    actor.path = back || [];
    actor.pathIndex = 0;
    actor.pose = 'walk';
    actor.steppedOut = true;
    st.phase = 'back';
    this._emit({ type: 'strollCancelled', actorId, seatId: actor.seatId, pathLen: actor.path.length });
    return { ok: true, seatId: actor.seatId, pathLen: actor.path.length };
  }

  /** 산책 중 다음 지점으로 이어 걷거나, 마지막 지점이면 좌석 entry 로 복귀한다. */
  _strollAdvance(actor, seat) {
    const st = actor.stroll;
    st.next += 1;
    if (st.next < st.stops.length) {
      const to = st.stops[st.next];
      const p = this.nav.findPath({ x: actor.x, y: actor.y }, to);
      if (p) {
        actor.path = p; actor.pathIndex = 0; actor.pose = 'walk'; st.phase = 'out'; actor.steppedOut = true;
        return;
      }
      st.next = st.stops.length;   // 경로가 없는 지점은 건너뛴다
    }
    const back = this.nav.findPath({ x: actor.x, y: actor.y }, seat.entry);
    if (back) {
      actor.path = back; actor.pathIndex = 0; actor.pose = 'walk'; st.phase = 'back'; actor.steppedOut = true;
    } else {
      // 돌아갈 길이 없으면 그 자리에서 앉은 자세로 정리한다
      actor.settleFrom = { x: actor.x, y: actor.y };
      actor.settleT = 0; actor.targetSeat = actor.seatId; actor.mode = 'settling';
    }
  }

  /** step from the chair back onto the entry tile before following the path */
  _stepOut(actor, dt) {
    const seat = this.getSeat(actor.seatId);
    if (!seat) return true;
    const dx = seat.entry.x - actor.x, dy = seat.entry.y - actor.y;
    const dist = Math.hypot(dx, dy);
    const step = this.speed * 0.65 * dt;
    if (dist <= Math.max(step, 1e-4)) {
      actor.x = seat.entry.x; actor.y = seat.entry.y;
      return true;
    }
    actor.x += dx / dist * step;
    actor.y += dy / dist * step;
    actor.facing = facingOf(dx, dy);
    return false;
  }

  _follow(actor, dt) {
    if (actor.pathIndex >= actor.path.length) return true;
    const target = actor.path[actor.pathIndex];
    const dx = target.x - actor.x, dy = target.y - actor.y;
    const dist = Math.hypot(dx, dy);
    const step = this.speed * dt;
    if (dist <= Math.max(step, 1e-4)) {
      actor.x = target.x; actor.y = target.y;
      actor.pathIndex++;
      return actor.pathIndex >= actor.path.length;
    }
    actor.x += dx / dist * step;
    actor.y += dy / dist * step;
    actor.walkDist += step;
    actor.facing = facingOf(dx, dy);
    return false;
  }

  update(dt) {
    const out = [];
    for (const actor of Object.values(this.actors)) {
      if (actor.mode === 'toEntry') {
        const seat = this.getSeat(actor.targetSeat);
        if (!seat) { actor.mode = 'idle'; actor.pose = 'idle'; actor.path = []; continue; }
        actor.walkTime += dt;
        if (this._follow(actor, dt)) {
          // short settle from the entry tile onto the chair (no visible pop)
          actor.settleFrom = { x: actor.x, y: actor.y };
          actor.settleT = 0;
          actor.mode = 'settling';
        }
      } else if (actor.mode === 'settling') {
        const seat = this.getSeat(actor.targetSeat);
        actor.settleT = (actor.settleT || 0) + dt;
        const k = Math.min(1, actor.settleT / 0.18);
        const e = k * k * (3 - 2 * k);
        actor.x = actor.settleFrom.x + (seat.ground.x - actor.settleFrom.x) * e;
        actor.y = actor.settleFrom.y + (seat.ground.y - actor.settleFrom.y) * e;
        actor.facing = 'SW';
        if (k >= 1) {
          actor.x = seat.ground.x;
          actor.y = seat.ground.y;
          actor.seatId = seat.id;
          actor.mode = 'seated';
          actor.pose = 'sit';
          actor.path = [];
          actor.walkDist = 0;
          out.push(this._emit({ type: 'seatChanged', actorId: actor.id, seatId: seat.id, seated: true }));
        }
      } else if (actor.mode === 'strolling') {
        const st = actor.stroll;
        const seat = this.getSeat(actor.seatId);
        if (!st || !seat) {
          actor.stroll = null; actor.mode = 'idle'; actor.pose = 'idle'; actor.path = []; actor.pathIndex = 0;
          this._release(actor);
          continue;
        }
        if (st.phase === 'wait') {
          actor.pose = 'idle';
          st.waitLeft -= dt;
          if (st.waitLeft <= 0) this._strollAdvance(actor, seat);
        } else {
          actor.walkTime += dt;
          if (!actor.steppedOut) {
            if (this._stepOut(actor, dt)) actor.steppedOut = true;
          } else if (this._follow(actor, dt)) {
            if (st.phase === 'out') {
              const stop = st.stops[st.next];
              if (stop && stop.wait > 0) { st.phase = 'wait'; st.waitLeft = stop.wait; actor.pose = 'idle'; }
              else this._strollAdvance(actor, seat);
            } else {
              // 복귀 완료 — 좌석 entry 위에서 기존 착석 정착(settling)으로 넘어간다
              actor.settleFrom = { x: actor.x, y: actor.y };
              actor.settleT = 0;
              actor.targetSeat = actor.seatId;
              actor.mode = 'settling';
              actor.stroll = null;
            }
          }
        }
      } else if (actor.mode === 'seated') {
        actor.pose = 'sit';
      } else if (actor.mode === 'toSpawn') {
        actor.walkTime += dt;
        if (!actor.steppedOut) {
          // leave the chair onto the entry tile exactly once, then walk the path
          if (this._stepOut(actor, dt)) actor.steppedOut = true;
        } else {
          if (this._follow(actor, dt)) {
            const seatId = actor.seatId;
            this._release(actor);
            actor.mode = 'idle';
            actor.pose = 'idle';
            actor.walkDist = 0;
            actor.path = [];
            out.push(this._emit({ type: 'seatChanged', actorId: actor.id, seatId, seated: false }));
          }
        }
      } else {
        actor.pose = 'idle';
      }
    }
    return out;
  }
}

function facingOf(dx, dy) {
  // +x = SE, -x = NW, +y = SW, -y = NE (reconstruction-plan §3.1)
  if (Math.abs(dx) >= Math.abs(dy)) return dx >= 0 ? 'SE' : 'NW';
  return dy >= 0 ? 'SW' : 'NE';
}

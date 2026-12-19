// MY AI OFFICE v9.0 — navigation.js
// Grid occupancy + A* over the locked 20x20 map, with clearance from the
// furniture colliders and seat/entry reservations.
//
// Rules (reconstruction-plan §2.6):
//   - search on a 0.5-tile lattice (40x40), 4 directions, no corner cutting
//   - colliders are expanded by the actor radius; the walkable polygon clips
//   - path is string-pulled (line of sight) so the actor does not zig-zag
//   - a* runs only when a destination/reservation changes, never per frame
//   - seat interior (entry -> seat) is NOT grid path: it is a reserved
//     transition handled by the seat controller.

const CELL = 0.5;

export class NavigationGrid {
  constructor(map, catalog, opts = {}) {
    this.map = map;
    this.catalog = catalog;
    this.proj = map.projection;
    this.cols = Math.round(this.proj.cols / CELL);
    this.rows = Math.round(this.proj.rows / CELL);
    this.radius = opts.radius ?? 0.30;      // actor clearance (tiles)
    this.extra = opts.extra ?? 0.15;        // padding so bodies do not clip
    this.blocked = new Uint8Array(this.cols * this.rows);
    this.occupancySource = [];
    this._build();
  }

  idx(cx, cy) { return cy * this.cols + cx; }
  cellCenter(cx, cy) { return { x: (cx + 0.5) * CELL, y: (cy + 0.5) * CELL }; }
  toCell(x, y) {
    return {
      cx: Math.max(0, Math.min(this.cols - 1, Math.floor(x / CELL))),
      cy: Math.max(0, Math.min(this.rows - 1, Math.floor(y / CELL))),
    };
  }

  /** world AABB colliders of every furniture instance (footprint + declared colliders) */
  colliders() {
    const out = [];
    for (const inst of this.map.furniture || []) {
      const def = this.catalog.defs.find(d => d.id === inst.defId);
      const v = def?.variants?.[inst.facing];
      if (!v) continue;
      if (v.noCollider) continue;   // 벽 가림부·문 파츠처럼 길을 막지 않는 장식 파츠
      const list = (v.colliders && v.colliders.length)
        ? v.colliders
        : [{ x: 0, y: 0, w: v.footprint.w, d: v.footprint.d }];
      for (const c of list) {
        out.push({ x0: inst.x + c.x, y0: inst.y + c.y, x1: inst.x + c.x + c.w, y1: inst.y + c.y + c.d });
      }
    }
    return out;
  }

  _build() {
    const radius = this.radius + this.extra;
    const cols = this.colliders();
    this.occupancySource = cols;
    // walkable: 단일 polygon(구 스키마) 또는 polygons(다구역: 배열 또는 {이름: 폴리곤})
    const w = this.map.walkable || {};
    let polys = [];
    if (Array.isArray(w.polygons)) polys = w.polygons;
    else if (w.polygons && typeof w.polygons === 'object') polys = Object.values(w.polygons);
    if (!polys.length && w.polygon) polys = [w.polygon];
    this.walkPolys = polys;
    for (let cy = 0; cy < this.rows; cy++) {
      for (let cx = 0; cx < this.cols; cx++) {
        const c = this.cellCenter(cx, cy);
        let blocked = false;
        if (c.x < 0 || c.y < 0 || c.x > this.proj.cols || c.y > this.proj.rows) blocked = true;
        if (!blocked && polys.length) {
          let inside = false;
          for (const poly of polys) { if (pointInPoly(c, poly)) { inside = true; break; } }
          if (!inside) blocked = true;
        }
        if (!blocked) {
          for (const b of cols) {
            if (c.x > b.x0 - radius && c.x < b.x1 + radius &&
                c.y > b.y0 - radius && c.y < b.y1 + radius) { blocked = true; break; }
          }
        }
        if (blocked) this.blocked[this.idx(cx, cy)] = 1;
      }
    }
  }

  isFree(x, y) {
    const { cx, cy } = this.toCell(x, y);
    return !this.blocked[this.idx(cx, cy)];
  }

  /** true when the straight segment a->b stays outside every expanded collider
   *  (and inside the walkable polygons, when declared) */
  lineFree(a, b, skip = null) {
    const radius = this.radius + this.extra;
    const dist = Math.hypot(b.x - a.x, b.y - a.y);
    const steps = Math.max(2, Math.ceil(dist / 0.12));
    const polys = this.walkPolys || [];
    for (let i = 0; i <= steps; i++) {
      const t = i / steps;
      const x = a.x + (b.x - a.x) * t;
      const y = a.y + (b.y - a.y) * t;
      if (x < 0 || y < 0 || x > this.proj.cols || y > this.proj.rows) return false;
      if (polys.length) {
        let inside = false;
        for (const poly of polys) { if (pointInPoly({ x, y }, poly)) { inside = true; break; } }
        if (!inside) return false;
      }
      for (const c of this.occupancySource) {
        if (skip && skip === c) continue;
        if (x > c.x0 - radius && x < c.x1 + radius && y > c.y0 - radius && y < c.y1 + radius) return false;
      }
    }
    return true;
  }

  /** nearest free cell to a world point (spiral search) */
  nearestFree(x, y, maxRing = 8) {
    const { cx, cy } = this.toCell(x, y);
    if (!this.blocked[this.idx(cx, cy)]) return this.cellCenter(cx, cy);
    for (let ring = 1; ring <= maxRing; ring++) {
      for (let dy = -ring; dy <= ring; dy++) {
        for (let dx = -ring; dx <= ring; dx++) {
          if (Math.max(Math.abs(dx), Math.abs(dy)) !== ring) continue;
          const nx = cx + dx, ny = cy + dy;
          if (nx < 0 || ny < 0 || nx >= this.cols || ny >= this.rows) continue;
          if (!this.blocked[this.idx(nx, ny)]) return this.cellCenter(nx, ny);
        }
      }
    }
    return null;
  }

  /** A* (4-dir, Manhattan heuristic, binary-heap open set) -> world waypoints or null */
  findPath(from, to) {
    const start = this.nearestFree(from.x, from.y);
    const goal = this.nearestFree(to.x, to.y);
    if (!start || !goal) return null;
    const s = this.toCell(start.x, start.y);
    const g = this.toCell(goal.x, goal.y);
    const n = this.cols * this.rows;
    const gScore = new Float32Array(n).fill(Infinity);
    const came = new Int32Array(n).fill(-1);
    const closed = new Uint8Array(n);
    const open = new MinHeap();
    const si = this.idx(s.cx, s.cy);
    const gi = this.idx(g.cx, g.cy);
    gScore[si] = 0;
    open.push(si, Math.abs(g.cx - s.cx) + Math.abs(g.cy - s.cy));
    const dirs = [[1, 0], [-1, 0], [0, 1], [0, -1]];
    let found = false;
    while (open.size) {
      const cur = open.pop();
      if (cur === gi) { found = true; break; }
      if (closed[cur]) continue;
      closed[cur] = 1;
      const cx = cur % this.cols, cy = (cur - cx) / this.cols;
      for (const [dx, dy] of dirs) {
        const nx = cx + dx, ny = cy + dy;
        if (nx < 0 || ny < 0 || nx >= this.cols || ny >= this.rows) continue;
        const ni = this.idx(nx, ny);
        if (this.blocked[ni] || closed[ni]) continue;
        // no corner cutting: both orthogonal neighbours must be free
        if (dx !== 0 && (this.blocked[this.idx(cx, ny)] && this.blocked[this.idx(nx, cy)])) continue;
        const t = gScore[cur] + 1;
        if (t < gScore[ni]) {
          gScore[ni] = t;
          came[ni] = cur;
          open.push(ni, t + Math.abs(g.cx - nx) + Math.abs(g.cy - ny));
        }
      }
    }
    if (!found) return null;
    const cells = [];
    let cur = gi;
    while (cur !== -1) {
      const cx = cur % this.cols, cy = (cur - cx) / this.cols;
      cells.push(this.cellCenter(cx, cy));
      cur = came[cur];
    }
    cells.reverse();
    cells[cells.length - 1] = to; // exact destination (entry/spawn point)
    // string pulling
    const out = [cells[0]];
    let i = 0;
    while (i < cells.length - 1) {
      let j = cells.length - 1;
      for (; j > i + 1; j--) {
        if (this.lineFree(cells[i], cells[j])) break;
      }
      out.push(cells[j]);
      i = j;
    }
    out.shift(); // first point is where we already are
    return out;
  }
}

function pointInPoly(p, poly) {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const xi = poly[i][0], yi = poly[i][1], xj = poly[j][0], yj = poly[j][1];
    const hit = ((yi > p.y) !== (yj > p.y)) && (p.x < (xj - xi) * (p.y - yi) / (yj - yi) + xi);
    if (hit) inside = !inside;
  }
  return inside;
}

class MinHeap {
  constructor() { this.k = []; this.p = []; }
  get size() { return this.k.length; }
  push(key, prio) {
    this.k.push(key); this.p.push(prio);
    let i = this.k.length - 1;
    while (i > 0) {
      const par = (i - 1) >> 1;
      if (this.p[par] <= this.p[i]) break;
      this._swap(i, par); i = par;
    }
  }
  pop() {
    const top = this.k[0];
    const lk = this.k.pop(), lp = this.p.pop();
    if (this.k.length) {
      this.k[0] = lk; this.p[0] = lp;
      let i = 0;
      for (;;) {
        const l = i * 2 + 1, r = l + 1;
        let m = i;
        if (l < this.k.length && this.p[l] < this.p[m]) m = l;
        if (r < this.k.length && this.p[r] < this.p[m]) m = r;
        if (m === i) break;
        this._swap(i, m); i = m;
      }
    }
    return top;
  }
  _swap(a, b) {
    const k = this.k[a]; this.k[a] = this.k[b]; this.k[b] = k;
    const p = this.p[a]; this.p[a] = this.p[b]; this.p[b] = p;
  }
}

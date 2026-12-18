// MY AI OFFICE v9.0 — depth-dag.js
// Deterministic depth ordering (DAG + topological sort with stable priority).
// Rules (reconstruction-plan §2.4):
//   1. Explicit seat-group order edges (strong constraint)   chair -> actor -> desk-top -> monitor
//   2. World AABB separation for screen-overlapping pairs     (+x / +y are screen-forward)
//   3. Stable priority tie-break: groundScreenY, localOrder, id
// A cycle is a validation failure: reported (never silently hidden) and a
// debug ordering is returned for preview only.

const EPS = 1e-6;

export function overlapScreen(a, b) {
  return !(a.screen.x + a.screen.w <= b.screen.x + EPS ||
           b.screen.x + b.screen.w <= a.screen.x + EPS ||
           a.screen.y + a.screen.h <= b.screen.y + EPS ||
           b.screen.y + b.screen.h <= a.screen.y + EPS);
}

/** true when world AABB of a is strictly behind b along an axis (a drawn first) */
function aBehind(a, b) {
  return (a.bounds.maxX <= b.bounds.minX + EPS) ||
         (a.bounds.maxY <= b.bounds.minY + EPS);
}

function stableKey(u) {
  return [u.groundScreenY, u.localOrder ?? 0, u.id];
}

function cmpKey(a, b) {
  for (let i = 0; i < 3; i++) {
    if (a[i] < b[i] - EPS) return -1;
    if (a[i] > b[i] + EPS) return 1;
  }
  return 0;
}

/**
 * @param units  [{ id, bounds{minX,maxX,minY,maxY,minZ,maxZ}, screen{x,y,w,h},
 *                  groundScreenY, localOrder, groupId }]
 * @param opts   { seatGroups: [{ id, order: [unitId...] }] }
 * @returns { order: [id...], cycles: [id...], ambiguous: [pair...], edges: number, groupsApplied: number }
 */
export function orderRenderUnits(units, opts = {}) {
  const byId = new Map(units.map(u => [u.id, u]));
  const edges = new Map(units.map(u => [u.id, new Set()]));
  const indeg = new Map(units.map(u => [u.id, 0]));
  const addEdge = (from, to) => {
    if (from === to || !byId.has(from) || !byId.has(to)) return;
    const set = edges.get(from);
    if (set.has(to)) return;
    set.add(to);
    indeg.set(to, indeg.get(to) + 1);
  };

  // ---- 1. explicit seat-group edges ----
  const groupPred = new Map(units.map(u => [u.id, []]));
  let groupsApplied = 0;
  for (const grp of (opts.seatGroups || [])) {
    const present = grp.order.filter(id => byId.has(id));
    for (let i = 0; i < present.length - 1; i++) {
      addEdge(present[i], present[i + 1]);
      groupPred.get(present[i + 1]).push(present[i]);
    }
    if (present.length > 1) groupsApplied++;
  }

  // ---- 2. world AABB separation for screen-overlapping pairs ----
  const ambiguous = [];
  for (let i = 0; i < units.length; i++) {
    for (let j = i + 1; j < units.length; j++) {
      const a = units[i], b = units[j];
      if (a.groupId && a.groupId === b.groupId) continue; // internal order is group-defined
      if (!overlapScreen(a, b)) continue;
      const ab = aBehind(a, b);
      const ba = aBehind(b, a);
      if (ab && !ba) addEdge(a.id, b.id);
      else if (ba && !ab) addEdge(b.id, a.id);
      else ambiguous.push([a.id, b.id, ab ? 'both' : 'none']);
    }
  }

  // ---- 3. Kahn topological sort with stable priority ----
  const prio = new Map(units.map(u => [u.id, stableKey(u)]));
  const ready = units.filter(u => indeg.get(u.id) === 0).map(u => u.id);
  const order = [];
  const sortedKeys = u => prio.get(u);
  while (ready.length) {
    // pick smallest stable key
    let bi = 0;
    for (let i = 1; i < ready.length; i++) {
      if (cmpKey(sortedKeys(ready[i]), sortedKeys(ready[bi])) < 0) bi = i;
    }
    const id = ready.splice(bi, 1)[0];
    order.push(id);
    for (const to of edges.get(id)) {
      const d = indeg.get(to) - 1;
      indeg.set(to, d);
      if (d === 0) ready.push(to);
    }
  }

  const cycles = [];
  if (order.length !== units.length) {
    // 순환이 생긴 노드는 간선을 무시하고 채우되, 같은 station(그룹) 안의
    // 앞 부품이 이미 놓인 것을 먼저 고른다 — 의자/사람/상판 순서가 뒤집히지 않게
    const done = new Set(order);
    const rest = units.filter(u => !done.has(u.id));
    while (rest.length) {
      rest.sort((a, b) => cmpKey(stableKey(a), stableKey(b)));
      const pick = rest.find(u => groupPred.get(u.id).every(p => done.has(p))) || rest[0];
      rest.splice(rest.indexOf(pick), 1);
      done.add(pick.id);
      order.push(pick.id);
      cycles.push(pick.id);
    }
  }

  let edgeCount = 0;
  for (const set of edges.values()) edgeCount += set.size;
  return { order, cycles, ambiguous, edges: edgeCount, groupsApplied };
}

export function edgeList(units, opts = {}) {
  // helper for debug panel: recompute edge pairs (same rules) without sorting
  const byId = new Map(units.map(u => [u.id, u]));
  const out = [];
  for (const grp of (opts.seatGroups || [])) {
    const present = grp.order.filter(id => byId.has(id));
    for (let i = 0; i < present.length - 1; i++) out.push([present[i], present[i + 1], 'group:' + grp.id]);
  }
  for (let i = 0; i < units.length; i++) for (let j = i + 1; j < units.length; j++) {
    const a = units[i], b = units[j];
    if (a.groupId && a.groupId === b.groupId) continue;
    if (!overlapScreen(a, b)) continue;
    const ab = aBehind(a, b), ba = aBehind(b, a);
    if (ab && !ba) out.push([a.id, b.id, 'aabb']);
    else if (ba && !ab) out.push([b.id, a.id, 'aabb']);
  }
  return out;
}

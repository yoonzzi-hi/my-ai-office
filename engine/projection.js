// MY AI OFFICE v9.0 — projection.js
// Locked 2:1 dimetric projection (elevation 30°, azimuth 45°, orthographic).
//   screenX = originX + (x - y) * tileW / 2
//   screenY = originY + (x + y) * tileH / 2 - z * heightPxPerUnit
// Pure coordinate math. No drawing, no state, no network.

export const DEFAULT_PROJECTION = Object.freeze({
  tileW: 64, tileH: 32, originX: 600, originY: 174,
  cols: 20, rows: 20, heightPxPerUnit: 96,
});

/** world {x, y, z?} -> logical screen {x, y} */
export function toScreen(p, g = DEFAULT_PROJECTION) {
  const z = p.z || 0;
  return {
    x: g.originX + (p.x - p.y) * g.tileW / 2,
    y: g.originY + (p.x + p.y) * g.tileH / 2 - z * g.heightPxPerUnit,
  };
}

/** ground screen point {x, y} (z=0) -> world grid {x, y} */
export function toGrid(s, g = DEFAULT_PROJECTION) {
  const u = (s.x - g.originX) / (g.tileW / 2);
  const v = (s.y - g.originY) / (g.tileH / 2);
  return { x: (v + u) / 2, y: (v - u) / 2 };
}

/** screen point at a known height z -> world ground x,y */
export function toGridAtHeight(s, z, g = DEFAULT_PROJECTION) {
  return toGrid({ x: s.x, y: s.y + z * g.heightPxPerUnit }, g);
}

export function edgeMetric(a, b) {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  return {
    dx, dy,
    slope: dx === 0 ? Infinity : dy / dx,
    angleDeg: Math.atan2(Math.abs(dy), Math.abs(dx)) * 180 / Math.PI,
    length: Math.hypot(dx, dy),
  };
}

/** logical canvas px from a pointer/mouse/touch event (inverse of CSS scaling) */
export function pointerToLogical(ev, canvas) {
  const r = canvas.getBoundingClientRect();
  const cx = ev.clientX ?? (ev.touches && ev.touches[0] && ev.touches[0].clientX);
  const cy = ev.clientY ?? (ev.touches && ev.touches[0] && ev.touches[0].clientY);
  return {
    x: (cx - r.left) * (canvas.width / r.width),
    y: (cy - r.top) * (canvas.height / r.height),
  };
}

/** cols*rows cell round trip check (20x20 = 400) -> {pass, total, maxErrorPx} */
export function checkRoundTrip(g = DEFAULT_PROJECTION) {
  let maxErr = 0;
  let total = 0;
  for (let c = 0; c < g.cols; c++) {
    for (let r = 0; r < g.rows; r++) {
      const s = toScreen({ x: c + 0.5, y: r + 0.5 }, g);
      const w = toGrid(s, g);
      const err = Math.hypot(w.x - (c + 0.5), w.y - (r + 0.5));
      maxErr = Math.max(maxErr, err);
      total++;
    }
  }
  return { pass: maxErr < 1e-6, total, maxErrorPx: maxErr };
}

/** grid corner screen coordinates for a (cols x rows) floor */
export function floorCorners(g = DEFAULT_PROJECTION) {
  return {
    top: toScreen({ x: 0, y: 0 }, g),
    right: toScreen({ x: g.cols, y: 0 }, g),
    bottom: toScreen({ x: g.cols, y: g.rows }, g),
    left: toScreen({ x: 0, y: g.rows }, g),
  };
}

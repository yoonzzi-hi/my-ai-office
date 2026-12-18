#!/usr/bin/env python3
"""probe: does any A* path (after string pulling) cross a blocked grid cell?

Claude's review (A7) said lineFree only looks at furniture colliders, so a
pull-shortened segment could cut across the walkable-polygon boundary. This
counts, for every start->seat entry and seat entry->spawn, how many sampled
points fall on a blocked cell, and how far from the segment end they are.

Output: qa/evidence/path-probe.json
"""
import json
import os
import socket
import subprocess
import sys
import time

os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/.chromium-libs/usr/lib/x86_64-linux-gnu")
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8174
URL = f"http://127.0.0.1:{PORT}/index.html"

JS = r"""
() => {
  const v = window.__V9__.view, nav = v.nav, map = v.world.map;
  const starts = (map.spawns || []).map(s => ({ label: s.actorId, x: s.x, y: s.y }));
  const seats = [...v.seatCtl.seats.values()];
  const out = { segments: 0, violations: 0, nearEnd: 0, samples: 0, minClearance: 1e9, perSegment: [] };
  const cols = nav.occupancySource;
  const R = nav.radius;
  // true clearance to the nearest furniture collider (negative = inside it)
  const clearance = (x, y) => {
    let best = 1e9;
    for (const c of cols) {
      const dx = Math.max(c.x0 - x, 0, x - c.x1);
      const dy = Math.max(c.y0 - y, 0, y - c.y1);
      const d = (dx === 0 && dy === 0) ? 0 : Math.hypot(dx, dy);
      if (d < best) best = d;
    }
    return best;
  };
  const check = (a, b, tag) => {
    out.segments++;
    const dist = Math.hypot(b.x - a.x, b.y - a.y);
    const steps = Math.max(2, Math.ceil(dist / 0.05));
    let bad = 0, firstAt = null, lastBadFromEnd = null, worst = 1e9, worstAt = null;
    for (let i = 0; i <= steps; i++) {
      const t = i / steps;
      const x = a.x + (b.x - a.x) * t, y = a.y + (b.y - a.y) * t;
      out.samples++;
      const d = clearance(x, y);
      if (d < worst) { worst = d; worstAt = t; }
      if (d < R) {
        bad++;
        if (firstAt === null) firstAt = t;
        lastBadFromEnd = (1 - t) * dist;
      }
    }
    out.minClearance = Math.min(out.minClearance, +worst.toFixed(3));
    out.violations += bad;
    if (bad && lastBadFromEnd !== null && lastBadFromEnd < 1.0) out.nearEnd++;
    if (bad) out.perSegment.push({ tag, bad, firstAt: +firstAt.toFixed(3),
      lastBadFromEnd: +lastBadFromEnd.toFixed(2), len: +dist.toFixed(2),
      worstClearance: +worst.toFixed(3), worstAt: +worstAt.toFixed(3) });
  };
  for (const st of starts) {
    for (const seat of seats) {
      const path = nav.findPath({ x: st.x, y: st.y }, seat.entry);
      if (!path) continue;
      let prev = { x: st.x, y: st.y };
      for (const wp of path) { check(prev, wp, st.label + '->' + seat.id); prev = wp; }
    }
    for (const seat of seats) {
      const path = nav.findPath(seat.entry, { x: st.x, y: st.y });
      if (!path) continue;
      let prev = { x: seat.entry.x, y: seat.entry.y };
      for (const wp of path) { check(prev, wp, seat.id + '->' + st.label); prev = wp; }
    }
  }
  // walkable polygon extents for context
  const poly = (map.walkable && map.walkable.polygon) || [];
  return { ...out, perSegment: out.perSegment.slice(0, 40), poly: poly.length,
           blockedCells: Array.from(nav.blocked).reduce((s, x) => s + x, 0), cells: nav.blocked.length };
}
"""


def main():
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", PORT))
    except OSError:
        print("port busy")
        return 1
    finally:
        s.close()
    server = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT)], cwd=ROOT,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.2)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(args=["--no-sandbox"])
            pg = b.new_page()
            pg.goto(URL, wait_until="load")
            pg.wait_for_function("window.__V9__ && window.__V9__.ready === true", timeout=30000)
            pg.wait_for_timeout(3500)
            res = pg.evaluate(JS)
            b.close()
    finally:
        server.terminate()
    os.makedirs(os.path.join(ROOT, "qa/evidence"), exist_ok=True)
    with open(os.path.join(ROOT, "qa/evidence/path-probe.json"), "w") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print(json.dumps({k: res[k] for k in ["segments", "samples", "violations", "nearEnd", "blockedCells", "cells"]}, ensure_ascii=False))
    print(json.dumps(res["perSegment"][:10], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

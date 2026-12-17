#!/usr/bin/env python3
"""Prepare assets/v9/room-base.png from the ChatGPT-generated empty room.

Path used (transparent reporting):
  1) ChatGPT (signed-in browser session) generated the 3:2 empty room diorama
     from the locked 2:1 grid guide -> downloads/...png (1536x1024).
  2) The four straight floor boundary lines of the generated image are fitted,
     their intersections give the 4 floor corners, and a homography maps those
     corners exactly onto the locked guide corners:
         L(0,18)=(24,442)  T(0,0)=(600,154)  R(18,0)=(1176,442)  B(18,18)=(600,730)
     -> assets/v9/room-base.png (1200x800)
  3) docs/room-geometry.json records slopes and residuals (target <= 3 px).
"""
import json
import os
import sys
import numpy as np
import cv2
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = "/workspace/downloads/파스텔 아치 창문이 있는 아늑한 방 디오라마.png"
OUT = os.path.join(ROOT, "assets/v9/room-base.png")
GEO = os.path.join(ROOT, "docs/room-geometry.json")

W, H = 1200, 800

# guide floor boundary lines (n1*X + n2*Y + k = 0)
GUIDE_LINES_RAW = {
    "bottom_left":  (np.array([-0.5, 1.0]), -430.0),    # L(24,442) -> B(600,730)
    "bottom_right": (np.array([ 0.5, 1.0]), -1030.0),   # B(600,730) -> R(1176,442)
    "top_left":     (np.array([ 0.5, 1.0]), -454.0),    # L(24,442) -> T(600,154)
    "top_right":    (np.array([-0.5, 1.0]), 146.0),     # T(600,154) -> R(1176,442)
}
GUIDE_LINES = {name: (n / np.linalg.norm(n), k / np.linalg.norm(n)) for name, (n, k) in GUIDE_LINES_RAW.items()}
GUIDE_CORNERS = {"L": [24.0, 442.0], "T": [600.0, 154.0], "R": [1176.0, 442.0], "B": [600.0, 730.0]}


def floor_mask(a):
    R, G, B = a[..., 0].astype(int), a[..., 1].astype(int), a[..., 2].astype(int)
    m = (R - B > 60) & (R > 175) & (G > 130) & (G < R) & (R - G < 90) & (G - B > 25)
    m[: int(a.shape[0] * 0.18)] = False
    mk = m.astype(np.uint8) * 255
    mk = cv2.morphologyEx(mk, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(mk, 8)
    i = 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])
    return (lab == i).astype(np.uint8)


def sample_boundary_points(mask):
    ys, xs = np.where(mask > 0)
    xmin, xmax = xs.min(), xs.max()
    cols = np.arange(xmin + 20, xmax - 20)
    bot = np.array([np.where(mask[:, x] > 0)[0].max() for x in cols], float)
    top = np.array([np.where(mask[:, x] > 0)[0].min() for x in cols], float)
    cx = (xmin + xmax) / 2.0
    Lm = cols < cx - 250
    Rm = cols > cx + 250
    out = {}
    for name, sel, arr in [("bottom_left", Lm, bot), ("bottom_right", Rm, bot),
                           ("top_left", Lm, top), ("top_right", Rm, top)]:
        x, y = cols[sel].astype(float), arr[sel].astype(float)
        A = np.vstack([x, np.ones_like(x)]).T
        m, b = np.linalg.lstsq(A, y, rcond=None)[0]
        xs_s = np.linspace(cols[sel][0], cols[sel][-1], 60)
        out[name] = np.vstack([xs_s, m * xs_s + b]).T
    return out


def fit_line(p_):
    x, y = p_[:, 0], p_[:, 1]
    A = np.vstack([x, np.ones_like(x)]).T
    return np.linalg.lstsq(A, y, rcond=None)[0]


def inter(l1, l2):
    m1, b1 = l1
    m2, b2 = l2
    x = (b2 - b1) / (m1 - m2)
    return [float(x), float(m1 * x + b1)]


def measure(img_rgb):
    """Return dict of measured lines / corners / residuals in 1200x800 space."""
    mask = floor_mask(img_rgb)
    pts = sample_boundary_points(mask)
    lines = {n: fit_line(pts[n]) for n in ("bottom_left", "bottom_right", "top_left", "top_right")}
    corners = {
        "L": inter(lines["bottom_left"], lines["top_left"]),
        "T": inter(lines["top_left"], lines["top_right"]),
        "R": inter(lines["top_right"], lines["bottom_right"]),
        "B": inter(lines["bottom_right"], lines["bottom_left"]),
    }
    out = {"lines": {}, "corners": {}, "maxErrorPx": 0.0}
    mx = 0.0
    for name, lp in pts.items():
        n, k = GUIDE_LINES[name]
        res = np.abs(n[0] * lp[:, 0] + n[1] * lp[:, 1] + k)
        out["lines"][name] = {"slope": round(float(lines[name][0]), 4),
                              "maxResidualPx": round(float(res.max()), 2),
                              "meanResidualPx": round(float(res.mean()), 2)}
        mx = max(mx, float(res.max()))
    for key, p in corners.items():
        e = float(np.linalg.norm(np.array(p) - np.array(GUIDE_CORNERS[key])))
        out["corners"][key] = {"measured": [round(p[0], 2), round(p[1], 2)],
                               "guide": GUIDE_CORNERS[key], "errorPx": round(e, 2)}
        mx = max(mx, e)
    out["maxErrorPx"] = round(mx, 2)
    out["pass"] = bool(mx <= 3.0)
    out["tolerancePx"] = 3.0
    return out, pts, corners


def main():
    if not os.path.exists(SRC):
        print("missing ChatGPT source image:", SRC, file=sys.stderr)
        sys.exit(1)
    im = Image.open(SRC).convert("RGB")
    a = np.array(im)

    pre, pts, src_corners = measure(a)
    src_quad = np.array([src_corners[k] for k in ("L", "T", "R", "B")], dtype=np.float32)
    dst_quad = np.array([GUIDE_CORNERS[k] for k in ("L", "T", "R", "B")], dtype=np.float32)
    Hm = cv2.getPerspectiveTransform(src_quad, dst_quad)

    bg = tuple(int(v) for v in np.median(np.vstack([
        a[:20, :20].reshape(-1, 3), a[:20, -20:].reshape(-1, 3),
        a[-20:, :20].reshape(-1, 3), a[-20:, -20:].reshape(-1, 3)]), axis=0))
    warped = cv2.warpPerspective(a, Hm, (W, H), flags=cv2.INTER_LANCZOS4,
                                 borderMode=cv2.BORDER_CONSTANT, borderValue=bg)

    post, _, _ = measure(warped)
    report = {
        "source": os.path.basename(SRC),
        "sourceSize": list(Image.open(SRC).size),
        "method": "homography (4 measured floor corners -> locked guide corners)",
        "homography": Hm.tolist(),
        "sourceCorners": {k: [round(v, 2) for v in src_corners[k]] for k in "LTRB"},
        "sourceMeasurement": {"lines": pre["lines"], "maxErrorPx": pre["maxErrorPx"]},
        "output": "assets/v9/room-base.png",
        "outputSize": [W, H],
        "lines": post["lines"],
        "corners": post["corners"],
        "maxErrorPx": post["maxErrorPx"],
        "pass": post["pass"],
        "tolerancePx": 3.0,
    }
    Image.fromarray(warped).save(OUT, optimize=True)
    with open(GEO, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print("wrote", OUT, Image.open(OUT).size, os.path.getsize(OUT), "bytes")
    print(json.dumps({k: report[k] for k in ("lines", "corners", "maxErrorPx", "pass")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

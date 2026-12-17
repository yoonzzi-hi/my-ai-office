#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — Phase 2-B P2: window glass mask (P2-3 창살 깊이 · P2-4 밤 창밖 틴트).

The room base is a hand-painted 1200x800 plate: the window glass is not a clean
polygon (the old `weatherAreas[0].polygon` only covered a diagonal band of it),
so particles leaked over the mullions and the night tint left a diagonal dark
rectangle. This tool derives the *actual* glass area from the plate itself:

  1. colour test for "outside scenery" inside the window crop
     - sky/cloud/glass: b > r  (the cream frame is r > g > b)
     - foliage:         g > b by a wide margin
  2. keep the six pane components (3 columns x 2 rows) — the cream mullions and
     frame are never part of them, so the mask keeps the mullion strips clear
  3. close small gaps + fill holes that are fully enclosed (soft clouds), then
     dilate 1px so the pane edge has no anti-aliasing seam
  4. write a cropped RGBA mask: white RGB, alpha = glass coverage

Output: assets/v9/window-glass-mask.png  (cropped, offset in data/v9/map.json)
        docs/window-mask-measurements.json
"""
import json
import os

import cv2
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOM = os.path.join(ROOT, "assets/v9/room-base.png")
OUT = os.path.join(ROOT, "assets/v9/window-glass-mask.png")

# window crop: covers every pane with a few px of frame all round
X0, Y0, X1, Y1 = 788, 112, 964, 278


def scenery_mask(rgb):
    r = rgb[..., 0].astype(np.int16)
    g = rgb[..., 1].astype(np.int16)
    b = rgb[..., 2].astype(np.int16)
    sky = (b - r) >= 6                       # sky, cloud and tinted glass: blue > red
    foliage = (g >= r - 6) & ((g - b) >= 40)  # bushes: green far above blue
    return (sky | foliage).astype(np.uint8)


def fill_enclosed_holes(m):
    """fill components of the background that do not touch the crop border"""
    inv = (1 - m).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(inv, 8)
    h, w = m.shape
    out = m.copy()
    for i in range(1, n):
        x, y, ww, hh = stats[i, cv2.CC_STAT_LEFT], stats[i, cv2.CC_STAT_TOP], stats[i, cv2.CC_STAT_WIDTH], stats[i, cv2.CC_STAT_HEIGHT]
        touches = x == 0 or y == 0 or x + ww >= w or y + hh >= h
        if touches:
            continue
        area = stats[i, cv2.CC_STAT_AREA]
        if area <= 2600:  # soft cloud blobs inside a pane (a whole pane is > 3k)
            out[lab == i] = 1
    return out


def main():
    rgb = np.array(Image.open(ROOM).convert("RGB"))
    crop = rgb[Y0:Y1, X0:X1]
    m = scenery_mask(crop)

    # keep only the pane-sized components (the green wainscot below the sill is
    # also green, but it touches the crop border and is far larger / wider)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m, 8)
    panes = np.zeros_like(m)
    kept = []
    for i in range(1, n):
        x, y, ww, hh, area = (stats[i, cv2.CC_STAT_LEFT], stats[i, cv2.CC_STAT_TOP],
                              stats[i, cv2.CC_STAT_WIDTH], stats[i, cv2.CC_STAT_HEIGHT], stats[i, cv2.CC_STAT_AREA])
        if area < 700:
            continue
        if x <= 0 or y <= 0 or x + ww >= m.shape[1] - 1 or y + hh >= m.shape[0] - 1:
            continue  # touches the crop edge -> background / wainscot
        if not (20 <= ww <= 70 and 30 <= hh <= 75):
            continue  # panes are ~40-56 x 45-60 px
        panes[lab == i] = 1
        kept.append({"x": int(x + X0), "y": int(y + Y0), "w": int(ww), "h": int(hh), "area": int(area)})

    panes = cv2.morphologyEx(panes, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    panes = fill_enclosed_holes(panes)
    panes = cv2.morphologyEx(panes, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    # 1px growth so the tint / particles reach the frame edge without a light seam
    panes = cv2.dilate(panes, np.ones((3, 3), np.uint8), iterations=1)

    # soft 1px edge: a hard mask edge leaves a visible seam against the frame
    alpha_f = cv2.GaussianBlur((panes * 255).astype(np.float32), (0, 0), 1.0)
    alpha: np.ndarray = np.clip(alpha_f, 0, 255).astype(np.uint8)
    rgba = np.dstack([np.full_like(alpha, 255), np.full_like(alpha, 255), np.full_like(alpha, 255), alpha])
    Image.fromarray(rgba, "RGBA").save(OUT, optimize=True)

    # ── checks ────────────────────────────────────────────────────────────
    inside = panes > 0
    mullion = None
    # mullion pixels = cream frame pixels inside the pane bbox that stayed clear
    bbox_inside = np.zeros_like(panes)
    ys, xs = np.where(inside)
    bx0, bx1, by0, by1 = xs.min(), xs.max(), ys.min(), ys.max()
    bbox_inside[by0:by1 + 1, bx0:bx1 + 1] = 1
    mullion = (bbox_inside == 1) & (~inside)
    cream = (crop[..., 0] > 235) & (crop[..., 2] < crop[..., 0] - 12)
    mullion_px = int(((bbox_inside == 1) & (~inside) & cream).sum())

    # the old polygon, for the report
    old_poly = [[806, 132], [934, 196], [934, 258], [806, 194]]
    poly_mask = np.zeros_like(panes)
    cv2.fillPoly(poly_mask, [np.array([[x - X0, y - Y0] for x, y in old_poly], np.int32)], 1)
    old_cover = int(((poly_mask == 1) & inside).sum())
    old_leak = int(((poly_mask == 1) & (~inside)).sum())

    stats_out = {
        "generatedFrom": "tools/make_window_mask_v9.py",
        "source": "assets/v9/room-base.png",
        "mask": {
            "path": "assets/v9/window-glass-mask.png",
            "x": X0, "y": Y0, "w": X1 - X0, "h": Y1 - Y0,
            "size": [X1 - X0, Y1 - Y0],
        },
        "panes": kept,
        "paneCount": len(kept),
        "glassPixels": int(inside.sum()),
        "glassBbox": [int(bx0 + X0), int(by0 + Y0), int(bx1 + X0), int(by1 + Y0)],
        "mullionPixelsInsideBbox": mullion_px,
        "mullionClean": bool(mullion_px > 200),
        "oldPolygon": {"polygon": old_poly, "coveredGlassPx": old_cover,
                       "glassInsideOldPolygonRatio": round(old_cover / max(1, int(inside.sum())), 4),
                       "nonGlassInsideOldPolygonPx": old_leak},
    }
    os.makedirs(os.path.join(ROOT, "docs"), exist_ok=True)
    with open(os.path.join(ROOT, "docs/window-mask-measurements.json"), "w", encoding="utf-8") as f:
        json.dump(stats_out, f, ensure_ascii=False, indent=2)
    print(json.dumps(stats_out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

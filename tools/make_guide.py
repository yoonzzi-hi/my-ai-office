#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — 2:1 dimetric grid guide generator (D3).

Locked projection (from work/v90/claude-design.md + projection-measurement.md):
  tileW=64, tileH=32, originX=600, originY=154, cols=18, rows=18,
  heightPxPerUnit=96.
  screenX = ox + (x - y) * tileW/2
  screenY = oy + (x + y) * tileH/2 - z * heightPxPerUnit

Outputs:
  assets/v9/guide/2to1-grid-guide.png  1200x800 guide image
  docs/projection-lock.json            locked numbers + key world points
"""
import json
import math
import os
from PIL import Image, ImageDraw, ImageFont

W, H = 1200, 800
TW, TH = 64, 32
OX, OY = 600, 154
COLS, ROWS = 18, 18
HPX = 96.0  # screen px per 1 world height unit (tile unit)

# station geometry (kept in sync with data/v9/furniture-catalog.json + map.json)
DESK = {"x": 7, "y": 8, "w": 2, "d": 1}          # desk-a footprint
SEAT_GROUND = {"x": 8.3, "y": 7.5}               # seat_1 ground point
SEAT_HEIGHT_TILES = 0.30                          # 28.8 px
ENTRY_GROUND = {"x": 8.3, "y": 6.5}
SPAWN_GROUND = {"x": 8.3, "y": 5.5}
CORRIDOR_Y = (10, 12)
DESK_TOP_Z = 0.50

S = 2  # supersample factor
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def P(gx, gy, z=0.0):
    """world (grid + height in tiles) -> logical screen px (float)."""
    return (OX + (gx - gy) * TW / 2.0,
            OY + (gx + gy) * TH / 2.0 - z * HPX)


def font(size, bold=False, kr=False):
    paths = []
    if kr:
        paths += ["/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf"]
    if bold:
        paths += ["/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
                  "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf"]
    paths += ["/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
              "/usr/share/fonts/truetype/freefont/FreeSans.ttf"]
    for p in paths:
        if os.path.exists(p):
            return ImageFont.truetype(p, size * S)
    return ImageFont.load_default()


def arrow(d, p0, p1, color, width=3, head=10, k=S):
    x0, y0 = p0[0] * k, p0[1] * k
    x1, y1 = p1[0] * k, p1[1] * k
    ang = math.atan2(y1 - y0, x1 - x0)
    hx, hy = x1 - math.cos(ang) * head * k, y1 - math.sin(ang) * head * k
    d.line([(x0, y0), (hx, hy)], fill=color, width=width * k)
    for sgn in (-1, 1):
        a = ang + math.pi + sgn * 0.42
        d.line([(x1, y1), (x1 + math.cos(a) * head * k, y1 + math.sin(a) * head * k)],
               fill=color, width=width * k)


def dashed(d, pts, color, width=2, dash=8, gap=6, k=S):
    for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
        x0, y0, x1, y1 = x0 * k, y0 * k, x1 * k, y1 * k
        L = math.hypot(x1 - x0, y1 - y0)
        if L == 0:
            continue
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        t = 0.0
        while t < L:
            te = min(t + dash * k, L)
            d.line([(x0 + ux * t, y0 + uy * t), (x0 + ux * te, y0 + uy * te)],
                   fill=color, width=width * k)
            t = te + gap * k


def cross(d, p, color, r=7, width=2, k=S):
    x, y = p[0] * k, p[1] * k
    r *= k
    d.line([(x - r, y), (x + r, y)], fill=color, width=width * k)
    d.line([(x, y - r), (x, y + r)], fill=color, width=width * k)
    rr = r * 0.36
    d.ellipse([x - rr, y - rr, x + rr, y + rr], outline=color, width=width * k)


def label(d, xy, text, fnt, color, bg=(255, 255, 255, 225), pad=4, anchor="lt", k=S):
    x, y = xy[0] * k, xy[1] * k
    bb = d.textbbox((0, 0), text, font=fnt)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    if anchor == "lt":
        bx0, by0 = x, y
    elif anchor == "lm":
        bx0, by0 = x, y - th / 2
    elif anchor == "rb":
        bx0, by0 = x - tw, y - th
    else:
        bx0, by0 = x, y
    if bg is not None:
        d.rounded_rectangle([bx0 - pad * k, by0 - pad * k, bx0 + tw + pad * k, by0 + th + pad * 1.6 * k],
                            radius=3 * k, fill=bg)
    d.text((bx0, by0 - bb[1] * 0.4), text, font=fnt, fill=color)


def main():
    img = Image.new("RGBA", (W * S, H * S), (247, 243, 235, 255))
    d = ImageDraw.Draw(img, "RGBA")

    # --- paper / title block ---
    f_title = font(15, bold=True)
    f_sub = font(11)
    f_lab = font(11, bold=True)
    f_sm = font(10)
    f_tiny = font(9)

    d.text((16 * S, 12 * S), "MY AI OFFICE v9.0  ·  2:1 DIMETRIC GRID GUIDE  (LOCKED)", font=f_title, fill=(52, 44, 34, 255))
    d.text((16 * S, 33 * S),
           "tile 64x32  ·  grid 18x18  ·  origin (600,154)  ·  canvas 1200x800  ·  slope target ±0.500 (26.565°)  ·  heightPxPerUnit 96",
           font=f_sub, fill=(96, 84, 66, 255))

    # --- floor tiles (checker tint) ---
    for i in range(COLS):
        for j in range(ROWS):
            pts = [P(i, j), P(i + 1, j), P(i + 1, j + 1), P(i, j + 1)]
            pts_s = [(x * S, y * S) for x, y in pts]
            shade = (252, 248, 240, 255) if (i + j) % 2 == 0 else (245, 239, 226, 255)
            d.polygon(pts_s, fill=shade)

    # --- corridor band (2 tiles wide) ---
    cy0, cy1 = CORRIDOR_Y
    corr = [P(2, cy0), P(16, cy0), P(16, cy1), P(2, cy1)]
    d.polygon([(x * S, y * S) for x, y in corr], fill=(140, 176, 140, 46))
    dashed(d, corr + [corr[0]], (96, 132, 96, 200), width=2, dash=7, gap=5)
    label(d, P(9, cy0 + 1.0), "2-tile corridor  (y 10-12)  ·  width 128 px screen", f_tiny, (64, 96, 64, 255))

    # --- desk footprint slot (2x1) ---
    dx0, dy0 = DESK["x"], DESK["y"]
    dx1, dy1 = dx0 + DESK["w"], dy0 + DESK["d"]
    deskp = [P(dx0, dy0), P(dx1, dy0), P(dx1, dy1), P(dx0, dy1)]
    d.polygon([(x * S, y * S) for x, y in deskp], fill=(240, 150, 70, 58))
    d.line([(x * S, y * S) for x, y in deskp + [deskp[0]]], fill=(196, 92, 30, 255), width=3 * S)
    label(d, (P(dx0, dy0)[0] - 14, P(dx0, dy0)[1] - 6), "desk-a footprint 2x1  (x 7-9, y 8-9)  top z=0.50 (48px)", f_sm, (160, 72, 20, 255), anchor="rb")

    # --- walk path: spawn -> entry -> seat ---
    sp, en, st = SPAWN_GROUND, ENTRY_GROUND, SEAT_GROUND
    p_sp, p_en, p_st = P(sp["x"], sp["y"]), P(en["x"], en["y"]), P(st["x"], st["y"])
    dashed(d, [p_sp, p_en, p_st], (86, 126, 196, 230), width=2, dash=6, gap=4)
    arrow(d, p_sp, p_en, (86, 126, 196, 235), width=2, head=7)
    d.ellipse([(p_sp[0] - 6) * S, (p_sp[1] - 6) * S, (p_sp[0] + 6) * S, (p_sp[1] + 6) * S], fill=(86, 126, 196, 255))
    label(d, (p_sp[0] - 12, p_sp[1] - 6), "spawn (8.3, 5.5)", f_tiny, (52, 86, 150, 255), anchor="rb")
    d.ellipse([(p_en[0] - 6) * S, (p_en[1] - 6) * S, (p_en[0] + 6) * S, (p_en[1] + 6) * S], fill=(62, 150, 96, 255))
    label(d, (p_en[0] + 12, p_en[1] - 4), "entry (8.3, 6.5)", f_tiny, (40, 110, 70, 255))
    # seat point + seat contact (height)
    cross(d, p_st, (205, 50, 50, 255), r=9, width=2)
    d.ellipse([(p_st[0] - 3) * S, (p_st[1] - 3) * S, (p_st[0] + 3) * S, (p_st[1] + 3) * S], fill=(205, 50, 50, 255))
    label(d, (p_st[0] + 14, p_st[1] + 2), "seat_1 ground (8.3, 7.5)", f_tiny, (170, 36, 36, 255))
    contact = (p_st[0], p_st[1] - SEAT_HEIGHT_TILES * HPX)
    d.line([(p_st[0] * S, p_st[1] * S), (contact[0] * S, contact[1] * S)], fill=(205, 50, 50, 255), width=2 * S)
    d.line([(contact[0] - 16) * S, contact[1] * S, (contact[0] + 16) * S, contact[1] * S], fill=(205, 50, 50, 255), width=2 * S)
    label(d, (contact[0] + 20, contact[1] - 16),
          "seat contact (625.6, 378.0)  = ground - 28.8px (z 0.30)", f_tiny, (170, 36, 36, 255))

    # --- tile grid lines ---
    grid_col = (146, 126, 96, 120)
    for i in range(COLS + 1):
        d.line([P(i, 0)[0] * S, P(i, 0)[1] * S, P(i, ROWS)[0] * S, P(i, ROWS)[1] * S], fill=grid_col, width=1 * S)
        d.line([P(0, i)[0] * S, P(0, i)[1] * S, P(COLS, i)[0] * S, P(COLS, i)[1] * S], fill=grid_col, width=1 * S)
    # every 3rd line stronger
    for i in range(0, COLS + 1, 3):
        d.line([P(i, 0)[0] * S, P(i, 0)[1] * S, P(i, ROWS)[0] * S, P(i, ROWS)[1] * S], fill=(120, 100, 70, 150), width=1 * S)
        d.line([P(0, i)[0] * S, P(0, i)[1] * S, P(COLS, i)[0] * S, P(COLS, i)[1] * S], fill=(120, 100, 70, 150), width=1 * S)

    # --- floor border ---
    border = [P(0, 0), P(COLS, 0), P(COLS, ROWS), P(0, ROWS)]
    d.line([(x * S, y * S) for x, y in border + [border[0]]], fill=(74, 62, 46, 255), width=3 * S)

    # --- axes arrows at origin ---
    o = P(0, 0)
    arrow(d, o, P(4, 0), (214, 92, 40, 255), width=4, head=12)
    arrow(d, o, P(0, 4), (44, 104, 190, 255), width=4, head=12)
    label(d, P(4.1, 0), "+x  slope +0.500  (SE)", f_lab, (180, 72, 24, 255))
    label(d, P(0, 4.15), "+y  slope -0.500  (SW)", f_lab, (30, 84, 164, 255))
    cross(d, o, (40, 34, 26, 255), r=8, width=2)
    d.ellipse([(o[0] - 4) * S, (o[1] - 4) * S, (o[0] + 4) * S, (o[1] + 4) * S], fill=(40, 34, 26, 255))
    label(d, (o[0] + 12, o[1] - 26), "ORIGIN (0,0) = screen (600,154)", f_lab, (40, 34, 26, 255))

    # corner labels
    for (gx, gy), txt in [((0, 0), "(0,0)"), ((COLS, 0), "(18,0)"), ((COLS, ROWS), "(18,18)"), ((0, ROWS), "(0,18)")]:
        p = P(gx, gy)
        d.ellipse([(p[0] - 4) * S, (p[1] - 4) * S, (p[0] + 4) * S, (p[1] + 4) * S], fill=(74, 62, 46, 255))
        off = {"(0,0)": (10, 6), "(18,0)": (-10, 6), "(18,18)": (-10, -22), "(0,18)": (10, -22)}[txt]
        label(d, (p[0] + off[0], p[1] + off[1]), f"{txt} = ({p[0]:.0f},{p[1]:.0f})", f_sm, (74, 62, 46, 255), anchor="lt" if off[0] > 0 else "rb")

    # --- character cell guide at seat (1 tile footprint + height bar) ---
    c = SEAT_GROUND
    cellpts = [P(c["x"] - 0.5, c["y"] - 0.5), P(c["x"] + 0.5, c["y"] - 0.5), P(c["x"] + 0.5, c["y"] + 0.5), P(c["x"] - 0.5, c["y"] + 0.5)]
    dashed(d, cellpts + [cellpts[0]], (205, 50, 50, 200), width=1, dash=5, gap=4)
    # body height guide: 204 src px * 0.55 = 112.2 logical px above foot ground (idle)
    fb = P(c["x"], c["y"] + 0.15)  # draw beside the seat so it doesn't cover seat point
    top = (fb[0], fb[1] - 204 * 0.55)
    d.line([fb[0] * S, fb[1] * S, top[0] * S, top[1] * S], fill=(120, 60, 160, 220), width=2 * S)
    d.line([(fb[0] - 18) * S, fb[1] * S, (fb[0] + 18) * S, fb[1] * S], fill=(120, 60, 160, 255), width=2 * S)
    d.line([(top[0] - 18) * S, top[1] * S, (top[0] + 18) * S, top[1] * S], fill=(120, 60, 160, 255), width=2 * S)
    label(d, (fb[0] + 22, top[1] + 30), "character body 204 src px x 0.55 = 112.2 logical px", f_tiny, (96, 48, 132, 255))
    label(d, (fb[0] + 22, top[1] + 44), "foot anchor (128,243) / cell 256x256 / scale 0.55", f_tiny, (96, 48, 132, 255))

    # --- legend panel ---
    lx, ly = 14, 690
    d.rounded_rectangle([lx * S, ly * S, (lx + 430) * S, (ly + 98) * S], radius=8 * S, fill=(255, 253, 248, 235), outline=(160, 144, 120, 255), width=1 * S)
    legend = [
        ((214, 92, 40), "floor axis +x  (slope +0.500)"),
        ((44, 104, 190), "floor axis +y  (slope -0.500)"),
        ((240, 150, 70), "desk-a 2x1 slot  (world x7-9, y8-9)"),
        ((140, 176, 140), "2-tile corridor band (y10-12)"),
        ((205, 50, 50), "seat point / contact / character cell"),
    ]
    for i, (col, txt) in enumerate(legend):
        yy = ly + 10 + i * 17
        d.rectangle([(lx + 10) * S, yy * S, (lx + 24) * S, (yy + 10) * S], fill=col + (255,))
        d.text(((lx + 32) * S, (yy - 2) * S), txt, font=f_sm, fill=(58, 48, 36, 255))
    d.text(((lx + 250) * S, (ly + 10) * S), "project(x,y,z):", font=f_tiny, fill=(96, 84, 66, 255))
    d.text(((lx + 250) * S, (ly + 24) * S), "x = 600 + (x-y)*32", font=f_tiny, fill=(96, 84, 66, 255))
    d.text(((lx + 250) * S, (ly + 38) * S), "y = 154 + (x+y)*16 - z*96", font=f_tiny, fill=(96, 84, 66, 255))
    d.text(((lx + 250) * S, (ly + 58) * S), "geometry tol: <= 3 logical px", font=f_tiny, fill=(150, 60, 30, 255))
    d.text(((lx + 250) * S, (ly + 72) * S), "slope tol: 0.500 ± 0.03", font=f_tiny, fill=(150, 60, 30, 255))

    # canvas frame
    d.rectangle([0, 0, W * S - 1, H * S - 1], outline=(74, 62, 46, 200), width=2 * S)

    out = img.resize((W, H), Image.LANCZOS).convert("RGB")
    out_path = os.path.join(ROOT, "assets/v9/guide/2to1-grid-guide.png")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    out.save(out_path, optimize=True)

    # --- projection lock json ---
    seat_screen = P(SEAT_GROUND["x"], SEAT_GROUND["y"], 0)
    seat_contact = (seat_screen[0], seat_screen[1] - SEAT_HEIGHT_TILES * HPX)
    lock = {
        "schemaVersion": 1,
        "mapVersion": "v9-lab-001",
        "guideImage": "assets/v9/guide/2to1-grid-guide.png",
        "canvas": {"w": W, "h": H},
        "projection": {"tileW": TW, "tileH": TH, "originX": OX, "originY": OY,
                       "cols": COLS, "rows": ROWS, "heightPxPerUnit": HPX,
                       "camera": {"elevationDeg": 30, "azimuthDeg": 45, "type": "orthographic 2:1 dimetric"},
                       "slopeTarget": 0.5, "slopeTol": 0.03, "pixelTol": 3},
        "keyPoints": {
            "origin": list(P(0, 0)),
            "corner_18_0": list(P(COLS, 0)),
            "corner_18_18": list(P(COLS, ROWS)),
            "corner_0_18": list(P(0, ROWS)),
            "deskFootprintCenter": list(P(8, 8.5)),
            "seat_1_ground": [round(v, 3) for v in seat_screen],
            "seat_1_contact": [round(v, 3) for v in seat_contact],
            "seat_1_entry": [round(v, 3) for v in P(ENTRY_GROUND["x"], ENTRY_GROUND["y"])],
            "spawn": [round(v, 3) for v in P(SPAWN_GROUND["x"], SPAWN_GROUND["y"])],
        },
        "station": {"desk": DESK, "seatGround": SEAT_GROUND, "seatHeightTiles": SEAT_HEIGHT_TILES,
                    "entry": ENTRY_GROUND, "spawn": SPAWN_GROUND, "corridorY": list(CORRIDOR_Y)},
    }
    lock_path = os.path.join(ROOT, "docs/projection-lock.json")
    with open(lock_path, "w", encoding="utf-8") as f:
        json.dump(lock, f, ensure_ascii=False, indent=2)
    print("wrote", out_path, out.size, os.path.getsize(out_path), "bytes")
    print("wrote", lock_path)
    for k, v in lock["keyPoints"].items():
        print("  ", k, v)


if __name__ == "__main__":
    main()

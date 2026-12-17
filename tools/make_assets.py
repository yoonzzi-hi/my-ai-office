#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — D3 procedural asset synthesis on the locked 2:1 guide.

Used path (transparent reporting):
  - room-base.png : prepared from the ChatGPT-generated image (see prepare_room.py)
  - furniture parts & GPT actor sprites : precise synthesis on the locked
    projection (no AI image can guarantee part alignment / alpha / anchors).

Outputs:
  assets/v9/furniture/desk-a/chair-back.png   320x256 RGBA
  assets/v9/furniture/desk-a/desk-top.png     320x256 RGBA
  assets/v9/furniture/desk-a/monitor.png      320x256 RGBA
  assets/v9/actors/gpt/idle.png               256x256 RGBA (foot anchor 128,243)
  assets/v9/actors/gpt/walk.png               1024x256 RGBA (4 frames)
  assets/v9/actors/gpt/sit.png                256x256 RGBA (measured hip anchor)
  docs/asset-measurements.json
"""
import hashlib
import json
import math
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

W, H = 1200, 800
TW, TH, OX, OY = 64, 32, 600, 154
HPX = 96.0

# station lock (must match tools/make_guide.py / data/v9/map.json)
DESK = {"x": 7, "y": 8, "w": 2, "d": 1}
SEAT = {"x": 7.8, "y": 7.5}
ENTRY = {"x": 7.8, "y": 6.5}
SPAWN = {"x": 7.8, "y": 5.5}
SEAT_H = 0.30          # tiles -> 28.8 px
DESK_TOP_Z = 0.50      # tiles -> 48 px
MONITOR_POS = {"x": 7.3, "y": 8.7}   # on desk top (z=0.5)
SCALE = 0.55


def P(gx, gy, z=0.0):
    return (OX + (gx - gy) * TW / 2.0, OY + (gx + gy) * TH / 2.0 - z * HPX)


# ----------------------------------------------------------------------------
# small 2D canvas with phong-shaded ellipsoid blobs ("clay" shading)
# ----------------------------------------------------------------------------
class Clay:
    def __init__(self, w, h, ss=4):
        self.w, self.h, self.ss = w, h, ss
        self.W, self.H = w * ss, h * ss
        self.rgb = np.zeros((self.H, self.W, 3), np.float32)
        self.a = np.zeros((self.H, self.W), np.float32)
        yy, xx = np.mgrid[0:self.H, 0:self.W]
        self.xx = (xx + 0.5) / ss
        self.yy = (yy + 0.5) / ss

    def _comp(self, x0, x1, y0, y1, cov, col):
        if x1 <= x0 or y1 <= y0:
            return
        sa = cov[..., None]
        da = self.a[y0:y1, x0:x1, None]
        outa = sa + da * (1 - sa)
        srgb = col
        outrgb = (srgb * sa + self.rgb[y0:y1, x0:x1] * da * (1 - sa)) / np.maximum(outa, 1e-6)
        self.a[y0:y1, x0:x1] = outa[..., 0]
        self.rgb[y0:y1, x0:x1] = outrgb

    def blob(self, cx, cy, rx, ry, base, hi=None, alpha=1.0, rot=0.0,
             light=(-0.42, -0.58, 0.70), ambient=0.62, diffuse=0.46, spec=0.30, shin=14.0,
             edge=0.10):
        """Ellipsoid blob rendered with a Lambert + specular clay shading."""
        base = np.array(base, np.float32)
        hi = np.array(hi if hi is not None else np.minimum(base * 1.35 + 0.08, 1.0), np.float32)
        L = np.array(light, np.float32)
        L = L / np.linalg.norm(L)
        R = max(rx, ry) + 2.0
        x0 = max(0, int((cx - R) * self.ss)); x1 = min(self.W, int((cx + R) * self.ss) + 1)
        y0 = max(0, int((cy - R) * self.ss)); y1 = min(self.H, int((cy + R) * self.ss) + 1)
        if x1 <= x0 or y1 <= y0:
            return
        X = self.xx[y0:y1, x0:x1] - cx
        Y = self.yy[y0:y1, x0:x1] - cy
        if rot:
            cr, sr = math.cos(rot), math.sin(rot)
            Xr = X * cr + Y * sr
            Yr = -X * sr + Y * cr
        else:
            Xr, Yr = X, Y
        dx = Xr / rx
        dy = Yr / ry
        d = np.sqrt(dx * dx + dy * dy)
        aa = 1.3 / max(min(rx, ry) * self.ss / 2.0, 0.8)
        # coverage: soft anti-aliased edge at d=1
        cov = np.clip((1.0 - d) / max(aa, 0.004) + 0.5, 0.0, 1.0)
        nz = np.sqrt(np.clip(1.0 - d * d, 0.0, 1.0))
        nd = np.clip(dx * L[0] + dy * L[1] + nz * L[2], 0.0, 1.0)
        shade = ambient + diffuse * nd
        # darken the silhouette rim slightly for clay softness
        rim = 0.86 + 0.14 * nz
        col = base[None, None, :] * (shade * rim)[..., None]
        # specular
        sp = (np.clip(nd, 0, 1) ** shin) * spec
        col = col * (1 - sp[..., None]) + hi[None, None, :] * sp[..., None]
        col = np.clip(col, 0, 1).astype(np.float32)
        self._comp(x0, x1, y0, y1, cov * alpha, col)

    def finish(self):
        """downsample (premultiplied) to logical size -> PIL RGBA"""
        a = self.a[..., None]
        prem = np.concatenate([self.rgb * a, a], axis=2)
        im = Image.fromarray((np.clip(prem, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA")
        im = im.resize((self.w, self.h), Image.LANCZOS)
        arr = np.array(im).astype(np.float32) / 255.0
        al = arr[..., 3:4]
        rgb = np.where(al > 1e-4, arr[..., :3] / np.maximum(al, 1e-4), 0.0)
        out = np.concatenate([np.clip(rgb, 0, 1), al], axis=2)
        return Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA")


# ----------------------------------------------------------------------------
# furniture parts (PIL polygon art at 3x supersample)
# ----------------------------------------------------------------------------
def art_mapper(anchor_world_screen, anchor_px=(160, 214)):
    ax, ay = anchor_world_screen
    px, py = anchor_px
    def m(sx, sy):
        return (px + sx - ax, py + sy - ay)
    return m


def shade_hex(hexcol, f):
    r, g, b = int(hexcol[1:3], 16), int(hexcol[3:5], 16), int(hexcol[5:7], 16)
    return (max(0, min(255, int(r * f))), max(0, min(255, int(g * f))), max(0, min(255, int(b * f))))


def draw_round_rect_grad(d, box, radius, c_top, c_bot, outline=None, width=1):
    x0, y0, x1, y1 = [int(round(v)) for v in box]
    d.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=c_top, outline=outline, width=width)
    if c_top != c_bot:
        # cheap vertical gradient overlay inside rounded rect
        mask = Image.new("L", (x1 - x0 + 1, y1 - y0 + 1), 0)
        md = ImageDraw.Draw(mask)
        md.rounded_rectangle([0, 0, x1 - x0, y1 - y0], radius=radius, fill=255)
        grad = Image.new("RGB", (x1 - x0 + 1, y1 - y0 + 1), c_top)
        gd = ImageDraw.Draw(grad)
        hh = max(1, y1 - y0)
        for i in range(hh + 1):
            t = i / hh
            col = tuple(int(c_top[k] * (1 - t) + c_bot[k] * t) for k in range(3))
            gd.line([(0, i), (x1 - x0, i)], fill=col)
        d._image.paste(grad, (x0, y0), mask)


def make_desk_top():
    Wp, Hp, S = 320, 256, 3
    img = Image.new("RGBA", (Wp * S, Hp * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    A = P(8.0, 8.5)
    m = art_mapper(A, (160, 214))
    def sp(x, y, z=0.0):
        sx, sy = P(x, y, z)
        return m(sx, sy)
    def poly(pts, fill, outline=None, width=1):
        pp = [(x * S, y * S) for x, y in pts]
        d.polygon(pp, fill=fill)
        if outline:
            d.line(pp + [pp[0]], fill=outline, width=width * S)

    # --- legs (4 corners, back to front) ---
    legs = [(7.18, 8.18), (8.82, 8.18), (7.18, 8.82), (8.82, 8.82)]
    legs_sorted = sorted(legs, key=lambda p: p[0] + p[1])
    for i, (lx, ly) in enumerate(legs_sorted):
        top = sp(lx, ly, 0.46)
        bot = sp(lx, ly, 0.0)
        wpx = 4.2
        x0, x1 = (top[0] - wpx) * S, (top[0] + wpx) * S
        y0, y1 = top[1] * S, bot[1] * S
        col = (176, 122, 62) if i < 2 else (196, 140, 78)
        d.rounded_rectangle([x0, y0, x1, y1], radius=2.2 * S, fill=col, outline=(140, 96, 46), width=1 * S)
        hi_x = x0 + 1.2 * S
        d.line([(hi_x, y0 + 2 * S), (hi_x, y1 - 3 * S)], fill=(226, 176, 112), width=1 * S)

    # --- desk top slab: side faces + top face ---
    T = sp(7, 8, DESK_TOP_Z); R = sp(9, 8, DESK_TOP_Z)
    B = sp(9, 9, DESK_TOP_Z); L = sp(7, 9, DESK_TOP_Z)
    th = 9.0  # slab thickness px
    # left-front face (L->B) and right-front face (B->R)
    poly([L, B, (B[0], B[1] + th), (L[0], L[1] + th)], (201, 141, 76), (150, 100, 50), 1)
    poly([B, R, (R[0], R[1] + th), (B[0], B[1] + th)], (219, 160, 92), (150, 100, 50), 1)
    # top face
    poly([T, R, B, L], (243, 203, 140), (176, 122, 62), 2)
    # inner highlight (inset diamond)
    cx, cy = (T[0] + B[0]) / 2, (T[1] + B[1]) / 2
    k = 0.88
    ins = [(cx + (p[0] - cx) * k, cy + (p[1] - cy) * k - 1.5) for p in (T, R, B, L)]
    poly(ins, (250, 217, 160))
    d.line([(p[0] * S, p[1] * S) for p in ins + [ins[0]]], fill=(255, 236, 196), width=1 * S)
    # wood grain lines along local x direction (slope +0.5)
    for i, (a0, b0) in enumerate([(0.25, 0.75), (0.5, 0.9), (0.7, 0.45)]):
        q0 = sp(7 + 0.15, 8 + a0, DESK_TOP_Z)
        q1 = sp(8.85, 8 + b0, DESK_TOP_Z)
        d.line([q0[0] * S, q0[1] * S, q1[0] * S, q1[1] * S], fill=(226, 180, 116, 130), width=1 * S)
    # front edge highlight on top face edges T->L and T->R
    d.line([(p[0] * S, p[1] * S) for p in (L, T, R)], fill=(255, 238, 200), width=2 * S)

    out = img.resize((Wp, Hp), Image.LANCZOS)
    return out


def make_chair_back():
    Wp, Hp, S = 320, 256, 3
    img = Image.new("RGBA", (Wp * S, Hp * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    A = P(SEAT["x"], SEAT["y"])  # chair ground anchor = seat ground point
    m = art_mapper(A, (160, 214))
    def sp(x, y, z=0.0):
        sx, sy = P(x, y, z)
        return m(sx, sy)
    def poly(pts, fill, outline=None, width=1):
        pp = [(x * S, y * S) for x, y in pts]
        d.polygon(pp, fill=fill)
        if outline:
            d.line(pp + [pp[0]], fill=outline, width=width * S)

    cx, cy = SEAT["x"], SEAT["y"]
    # legs: 4 legs at seat corners, from ground z=0 to seat z=SEAT_H
    leg_pos = [(cx - 0.24, cy - 0.22), (cx + 0.24, cy - 0.22), (cx - 0.24, cy + 0.24), (cx + 0.24, cy + 0.24)]
    for i, (lx, ly) in enumerate(sorted(leg_pos, key=lambda p: p[0] + p[1])):
        top = sp(lx, ly, SEAT_H - 0.02)
        bot = sp(lx, ly, 0.0)
        w = 3.6
        col = (132, 168, 142) if i < 2 else (150, 186, 158)
        d.rounded_rectangle([(top[0] - w) * S, top[1] * S, (top[0] + w) * S, bot[1] * S],
                            radius=2 * S, fill=col, outline=(104, 136, 112), width=1 * S)
        d.line([(top[0] - 1.2) * S, (top[1] + 2) * S, (top[0] - 1.2) * S, (bot[1] - 3) * S],
               fill=(196, 220, 198), width=1 * S)

    # seat cushion slab at z=SEAT_H
    sx0, sy0 = cx - 0.26, cy - 0.24
    sx1, sy1 = cx + 0.26, cy + 0.26
    sT = sp(sx0, sy0, SEAT_H); sR = sp(sx1, sy0, SEAT_H)
    sB = sp(sx1, sy1, SEAT_H); sL = sp(sx0, sy1, SEAT_H)
    th = 9.0
    poly([sL, sB, (sB[0], sB[1] + th), (sL[0], sL[1] + th)], (128, 164, 138), (96, 126, 104), 1)
    poly([sB, sR, (sR[0], sR[1] + th), (sB[0], sB[1] + th)], (146, 180, 152), (96, 126, 104), 1)
    poly([sT, sR, sB, sL], (176, 206, 182), (110, 140, 116), 2)
    # seat top highlight
    cxx, cyy = (sT[0] + sB[0]) / 2, (sT[1] + sB[1]) / 2
    ins = [(cxx + (p[0] - cxx) * 0.82, cyy + (p[1] - cyy) * 0.82 - 1.2) for p in (sT, sR, sB, sL)]
    poly(ins, (203, 226, 205))

    # backrest: rounded rect behind character, from seat back up to z~0.97
    back_bot = sp(cx, cy, SEAT_H)
    back_top = sp(cx, cy, 0.97)
    bx0, bx1 = back_bot[0] - 40, back_bot[0] + 40
    by0, by1 = back_top[1], back_bot[1] + 6
    # soft shadow side
    draw_round_rect_grad(d, ((bx0 + 3) * S, (by0 + 3) * S, (bx1 + 3) * S, (by1 + 4) * S), 16 * S,
                         (118, 152, 128), (104, 138, 114))
    draw_round_rect_grad(d, (bx0 * S, by0 * S, bx1 * S, by1 * S), 16 * S,
                         (206, 228, 208), (160, 194, 168), outline=(112, 144, 120), width=2 * S)
    # backrest inner cushion
    d.rounded_rectangle([(bx0 + 9) * S, (by0 + 9) * S, (bx1 - 9) * S, (by1 - 10) * S], radius=11 * S,
                        fill=(186, 214, 190), outline=(150, 184, 158), width=1 * S)
    d.rounded_rectangle([(bx0 + 14) * S, (by0 + 14) * S, (bx1 - 20) * S, (by0 + 30) * S], radius=8 * S,
                        fill=(214, 234, 216))

    return img.resize((Wp, Hp), Image.LANCZOS)


def make_monitor():
    Wp, Hp, S = 320, 256, 3
    img = Image.new("RGBA", (Wp * S, Hp * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    ax, ay = 160, 214  # anchor = stand base on desk top (art px)
    # stand base ellipse
    d.ellipse([(ax - 20) * S, (ay - 7) * S, (ax + 20) * S, (ay + 7) * S], fill=(52, 64, 84))
    d.ellipse([(ax - 16) * S, (ay - 5) * S, (ax + 16) * S, (ay + 5) * S], fill=(78, 92, 116))
    d.ellipse([(ax - 12) * S, (ay - 4) * S, (ax + 8) * S, (ay + 1) * S], fill=(102, 118, 144))
    # neck
    draw_round_rect_grad(d, ((ax - 5.5) * S, (ay - 26) * S, (ax + 5.5) * S, (ay - 2) * S), 4 * S,
                         (88, 102, 126), (56, 68, 88), outline=(40, 50, 66), width=1 * S)
    # monitor body (back of monitor facing viewer): 44 x 34 px
    bx0, bx1 = ax - 22, ax + 22
    by0, by1 = ay - 56, ay - 22
    draw_round_rect_grad(d, ((bx0 + 2) * S, (by0 + 3) * S, (bx1 + 2) * S, (by1 + 4) * S), 7 * S,
                         (36, 44, 58), (28, 36, 48))
    draw_round_rect_grad(d, (bx0 * S, by0 * S, bx1 * S, by1 * S), 7 * S,
                         (88, 103, 128), (54, 66, 86), outline=(40, 50, 66), width=2 * S)
    d.rounded_rectangle([(bx0 + 4) * S, (by0 + 4) * S, (bx1 - 4) * S, (by1 - 4) * S], radius=4 * S,
                        fill=(46, 57, 74), outline=(72, 86, 110), width=1 * S)
    d.ellipse([(ax - 4.5) * S, (by0 + 14) * S, (ax + 4.5) * S, (by0 + 23) * S], fill=(98, 114, 140))
    d.line([(bx0 + 8) * S, (by0 + 2) * S, (bx1 - 9) * S, (by0 + 2) * S], fill=(154, 172, 200), width=1 * S)
    return img.resize((Wp, Hp), Image.LANCZOS)


# ----------------------------------------------------------------------------
# GPT actor sprites (256 cell, clay blob style, blue cloud hair + blue tie)
# ----------------------------------------------------------------------------
CREAM = (0.965, 0.886, 0.800)
CREAM_HI = (1.0, 0.96, 0.90)
HAIR = (0.545, 0.700, 0.905)
HAIR_HI = (0.78, 0.87, 0.98)
HAIR_SHADE = (0.51, 0.66, 0.87)
TIE = (0.235, 0.430, 0.760)
TIE_HI = (0.52, 0.68, 0.94)
EYE = (0.16, 0.20, 0.31)
CHEEK = (0.96, 0.64, 0.62)
MOUTH = (0.50, 0.28, 0.26)
TONGUE = (0.93, 0.56, 0.53)


def draw_gpt_cell(kind="idle", frame=0, bob=0.0):
    """Draw one 256x256 GPT cell at 4x supersample. Returns PIL RGBA 256x256.

    kind: 'idle' | 'walk' | 'sit'
    """
    c = Clay(256, 256, ss=4)
    b = bob  # vertical body bob (px, down positive)

    if kind == "sit":
        # seated: torso + hips (their lowest edge defines the measured hip contact anchor); no legs below
        c.blob(128, 150 + b, 48, 34, CREAM, CREAM_HI)
        c.blob(128, 170 + b, 52, 20, CREAM, CREAM_HI, light=(-0.36, -0.5, 0.78))
        # arms resting forward
        c.blob(72, 152 + b, 14, 23, CREAM, CREAM_HI, rot=0.25)
        c.blob(184, 152 + b, 14, 23, CREAM, CREAM_HI, rot=-0.25)
        c.blob(64, 174 + b, 10, 10, CREAM, CREAM_HI)
        c.blob(192, 174 + b, 10, 10, CREAM, CREAM_HI)
        head_cy = 104 + b
        hair_cy = 76 + b
        hair_top_cy = 54 + b
    else:
        # standing: feet, body, arms
        feet = {
            0: [(94, 236.5, 1.0), (158, 237.0, 1.0)],      # left forward
            1: [(104, 237.0, 1.0), (152, 237.0, 1.0)],
            2: [(162, 236.5, 1.0), (98, 237.0, 1.0)],      # right forward
            3: [(105, 236.5, 1.0), (151, 236.5, 1.0)],
        }[frame % 4]
        for i, (fx, fy, sc) in enumerate(feet):
            c.blob(fx, fy + b, 19 * sc, 6.5, CREAM, CREAM_HI)
        # body blob
        c.blob(128, 184 + b, 54, 52, CREAM, CREAM_HI)
        # arms (swing a bit on walk)
        sw = {0: 4.0, 1: 0.0, 2: -4.0, 3: 0.0}[frame % 4] if kind == "walk" else 0.0
        c.blob(68, 186 + b - sw, 15, 26, CREAM, CREAM_HI, rot=0.22)
        c.blob(188, 186 + b + sw, 15, 26, CREAM, CREAM_HI, rot=-0.22)
        c.blob(62, 208 + b - sw, 11, 11, CREAM, CREAM_HI)
        c.blob(194, 208 + b + sw, 11, 11, CREAM, CREAM_HI)
        head_cy = 124 + b
        hair_cy = 90 + b
        hair_top_cy = 64 + b

    # head (cream)
    c.blob(128, head_cy, 64, 58, CREAM, CREAM_HI)
    # hair: blue cloud
    c.blob(80, hair_cy + 16, 27, 27, HAIR, HAIR_HI, light=(-0.4, -0.55, 0.73))
    c.blob(176, hair_cy + 16, 27, 27, HAIR, HAIR_HI, light=(-0.4, -0.55, 0.73))
    c.blob(128, hair_cy, 70, 44, HAIR, HAIR_HI)
    c.blob(128, hair_top_cy, 27, 21, HAIR, HAIR_HI, light=(-0.45, -0.6, 0.66))
    c.blob(128, hair_cy + 22, 30, 17, HAIR_SHADE, HAIR_HI)
    # face
    eye_y = head_cy + 18
    c.blob(104, eye_y, 9.0, 12.0, EYE, (0.55, 0.62, 0.78), ambient=0.9, diffuse=0.15, spec=0.05)
    c.blob(152, eye_y, 9.0, 12.0, EYE, (0.55, 0.62, 0.78), ambient=0.9, diffuse=0.15, spec=0.05)
    c.blob(100.5, eye_y - 5.5, 3.6, 3.6, (1, 1, 1), (1, 1, 1), ambient=1.0, diffuse=0.0, spec=0.0)
    c.blob(148.5, eye_y - 5.5, 3.6, 3.6, (1, 1, 1), (1, 1, 1), ambient=1.0, diffuse=0.0, spec=0.0)
    if kind == "sit":
        # calm closed smile for seated pose
        c.blob(128, eye_y + 24, 10.0, 4.2, MOUTH, MOUTH, ambient=0.9, diffuse=0.1, spec=0.02)
    else:
        # happy open mouth
        c.blob(128, eye_y + 23, 10.5, 7.5, MOUTH, MOUTH, ambient=0.9, diffuse=0.1, spec=0.02)
        c.blob(128, eye_y + 27, 6.0, 3.4, TONGUE, TONGUE, ambient=0.95, diffuse=0.08, spec=0.02)
    # cheeks
    c.blob(84, eye_y + 19, 12, 7, CHEEK, CHEEK, alpha=0.62, ambient=0.95, diffuse=0.05, spec=0.0)
    c.blob(172, eye_y + 19, 12, 7, CHEEK, CHEEK, alpha=0.62, ambient=0.95, diffuse=0.05, spec=0.0)
    # necktie (knot + blade)
    if kind == "sit":
        ty = 152 + b
        c.blob(128, ty + 2, 8.0, 6.5, TIE, TIE_HI, ambient=0.75, diffuse=0.4, spec=0.25)
        c.blob(128, ty + 18, 10.5, 14.0, TIE, TIE_HI, ambient=0.72, diffuse=0.4, spec=0.25)
        c.blob(128, ty + 31, 7.0, 5.0, TIE, TIE_HI, ambient=0.7, diffuse=0.4, spec=0.2)
    else:
        ty = 186 + b
        c.blob(128, ty + 2, 8.5, 7.0, TIE, TIE_HI, ambient=0.75, diffuse=0.4, spec=0.25)
        c.blob(128, ty + 24, 11.5, 18.0, TIE, TIE_HI, ambient=0.72, diffuse=0.4, spec=0.25)
        c.blob(128, ty + 40, 7.5, 6.0, TIE, TIE_HI, ambient=0.7, diffuse=0.4, spec=0.2)

    return c.finish()


def bbox_alpha(im, thr=16):
    a = np.array(im)[..., 3]
    ys, xs = np.where(a > thr)
    return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())


def autofit_cell(im, target_bottom=242, target_center=128.0, target_top=None):
    """Uniform scale + translate (RGBA) so the opaque bbox lands on the target rows/x centre.
    If target_top is given, uniform scale fits (target_top..target_bottom) exactly."""
    x0, y0, x1, y1 = bbox_alpha(im)
    h = (y1 - y0 + 1)
    s = 1.0
    if target_top is not None:
        s = float(target_bottom - target_top + 1) / float(h)
    w, hh = im.size
    cx = (x0 + x1 + 1) / 2.0
    # output = s*(input - pivot) + target  ->  input = (output - target)/s + pivot
    # anchor raw (cx, y0+0.4) to (target_center, target_top+0.4); resample
    ty_in = (y0 + 0.5)
    tx_in = cx
    ty_out = ((target_top if target_top is not None else (target_bottom - h + 1)) + 0.5)
    data = (1.0 / s, 0.0, tx_in - target_center / s,
            0.0, 1.0 / s, ty_in - ty_out / s)
    out = im.transform((w, hh), Image.AFFINE, data, resample=Image.BICUBIC)
    # integer fine-tune so measured rows hit the targets exactly
    for _ in range(3):
        m = measure_cell(out)
        want_top = target_top if target_top is not None else m["topRow"]
        dy_int = want_top - m["topRow"]
        dy_bot = target_bottom - m["lastOpaqueRow"]
        dy = dy_int if dy_int != 0 else dy_bot
        dx_int = int(round(target_center - m["centerX"]))
        if dy == 0 and dx_int == 0:
            break
        sh = Image.new("RGBA", out.size, (0, 0, 0, 0))
        sh.paste(out, (dx_int, dy))
        out = sh
    return out


def measure_cell(im):
    x0, y0, x1, y1 = bbox_alpha(im)
    a = np.array(im)[..., 3]
    # foot/hip contact: lowest opaque row and its x span
    rows = np.where((a > 16).any(axis=1))[0]
    last = int(rows.max())
    xs_last = np.where(a[last] > 16)[0]
    return {"bbox": [x0, y0, x1, y1], "topRow": y0, "lastOpaqueRow": last,
            "heightPx": last - y0 + 1, "centerX": round((x0 + x1) / 2.0, 1),
            "contactSpanX": [int(xs_last.min()), int(xs_last.max())],
            "contactAnchor": [128, last + 1]}


def make_actor():
    os.makedirs(os.path.join(ROOT, "assets/v9/actors/gpt"), exist_ok=True)
    meas = {}
    # idle
    idle = draw_gpt_cell("idle")
    idle = autofit_cell(idle, target_bottom=242, target_center=128.0, target_top=39)
    idle.save(os.path.join(ROOT, "assets/v9/actors/gpt/idle.png"), optimize=True)
    meas["idle"] = measure_cell(idle)
    meas["idle"]["frame"] = {"anchorPx": [128, 243], "scale": SCALE}

    # walk: 4 frames, top shake <= 2 px, bottom row 242 each
    sheet = Image.new("RGBA", (1024, 256), (0, 0, 0, 0))
    for i in range(4):
        bob = 0.0 if i in (0, 2) else 1.0
        want_top = 39 if i in (0, 2) else 40
        fr = draw_gpt_cell("walk", frame=i, bob=bob)
        fr = autofit_cell(fr, target_bottom=242, target_center=128.0, target_top=want_top)
        sheet.paste(fr, (i * 256, 0))
        m = measure_cell(fr)
        m["anchorPx"] = [128, 243]
        meas.setdefault("walkFrames", []).append(m)
    sheet.save(os.path.join(ROOT, "assets/v9/actors/gpt/walk.png"), optimize=True)
    tops = [f["topRow"] for f in meas["walkFrames"]]
    bottoms = [f["lastOpaqueRow"] for f in meas["walkFrames"]]
    meas["walk"] = {"frameCount": 4, "fps": 8, "cell": [256, 256], "anchorPx": [128, 243],
                    "scale": SCALE, "topRows": tops, "topShakePx": max(tops) - min(tops),
                    "bottomRows": bottoms}

    # sit: measured hip contact anchor (lowest opaque row + 1, same convention as foot 243)
    sit = draw_gpt_cell("sit")
    x0, y0, x1, y1 = bbox_alpha(sit)
    # center horizontally; measured hip bottom row lands on 189 -> anchor (128, 190)
    # (same convention as foot anchor 243 = last opaque row 242 + 1)
    s_shift = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    dx = int(round(128 - (x0 + x1 + 1) / 2.0))
    dy = 189 - y1
    s_shift.paste(sit, (dx, dy))
    sit = s_shift
    sit.save(os.path.join(ROOT, "assets/v9/actors/gpt/sit.png"), optimize=True)
    sm = measure_cell(sit)
    sm["anchorPx"] = [128, sm["lastOpaqueRow"] + 1]
    sm["measured"] = True
    sm["scale"] = SCALE
    meas["sit"] = sm

    # head anchors (top of opaque sprite, centre x)
    for k in ("idle", "sit"):
        pass
    meas["headAnchor"] = {"idle": [128, meas["idle"]["topRow"]], "sit": [128, meas["sit"]["topRow"]],
                          "walk": [128, min(tops)]}
    return meas


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    os.makedirs(os.path.join(ROOT, "assets/v9/furniture/desk-a"), exist_ok=True)
    os.makedirs(os.path.join(ROOT, "docs"), exist_ok=True)

    desk = make_desk_top(); desk.save(os.path.join(ROOT, "assets/v9/furniture/desk-a/desk-top.png"), optimize=True)
    chair = make_chair_back(); chair.save(os.path.join(ROOT, "assets/v9/furniture/desk-a/chair-back.png"), optimize=True)
    mon = make_monitor(); mon.save(os.path.join(ROOT, "assets/v9/furniture/desk-a/monitor.png"), optimize=True)
    actor_meas = make_actor()

    files = ["assets/v9/room-base.png",
             "assets/v9/furniture/desk-a/chair-back.png",
             "assets/v9/furniture/desk-a/desk-top.png",
             "assets/v9/furniture/desk-a/monitor.png",
             "assets/v9/actors/gpt/idle.png",
             "assets/v9/actors/gpt/walk.png",
             "assets/v9/actors/gpt/sit.png"]
    manifest = {}
    for rel in files:
        p = os.path.join(ROOT, rel)
        im = Image.open(p)
        arr = np.array(im.convert("RGBA"))
        manifest[rel] = {"width": im.size[0], "height": im.size[1], "mode": im.mode,
                         "bytes": os.path.getsize(p), "sha256": sha256(p),
                         "hasAlpha": bool(im.mode == "RGBA" and (arr[..., 3] < 255).any())}
    out = {"files": manifest, "actorMeasurements": actor_meas,
           "station": {"desk": DESK, "seat": SEAT, "entry": ENTRY, "spawn": SPAWN,
                       "seatHeightTiles": SEAT_H, "deskTopZ": DESK_TOP_Z,
                       "monitorPos": MONITOR_POS, "scale": SCALE}}
    with open(os.path.join(ROOT, "docs/asset-measurements.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

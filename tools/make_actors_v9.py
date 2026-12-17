#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — D4: 8 actor minimal sheets (idle 1 / walk 4 / sit 1).

Spec (reconstruction-plan §3.1-3.2, all measured after render):
  cell 256x256, transparent, no outline, no baked shadow
  idle / walk : foot anchor (128,243)   (last opaque row 242)
  sit         : hip contact anchor (128,190)  (last opaque row 189)
  same body geometry for all 8 so one seat contact works for everyone;
  hair / outfit / accessory differences keep each character recognisable
  from the legacy clay design (visual reference only — no legacy file is
  read or copied).

Outputs: assets/v9/actors/<id>/{idle,walk,sit}.png
         docs/actor-measurements.json
"""
import hashlib
import json
import math
import os
import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "v9", "actors")
SCALE = 0.55
CELL = 256


# ---------------------------------------------------------------------------
# clay blob canvas (same technique as D3 tools/make_assets.py)
# ---------------------------------------------------------------------------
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
             light=(-0.42, -0.58, 0.70), ambient=0.62, diffuse=0.46, spec=0.30, shin=14.0):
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
        cov = np.clip((1.0 - d) / max(aa, 0.004) + 0.5, 0.0, 1.0)
        nz = np.sqrt(np.clip(1.0 - d * d, 0.0, 1.0))
        nd = np.clip(dx * L[0] + dy * L[1] + nz * L[2], 0.0, 1.0)
        shade = ambient + diffuse * nd
        rim = 0.86 + 0.14 * nz
        col = base[None, None, :] * (shade * rim)[..., None]
        sp = (np.clip(nd, 0, 1) ** shin) * spec
        col = col * (1 - sp[..., None]) + hi[None, None, :] * sp[..., None]
        col = np.clip(col, 0, 1).astype(np.float32)
        self._comp(x0, x1, y0, y1, cov * alpha, col)

    def finish(self):
        a = self.a[..., None]
        prem = np.concatenate([self.rgb * a, a], axis=2)
        im = Image.fromarray((np.clip(prem, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA")
        im = im.resize((self.w, self.h), Image.LANCZOS)
        arr = np.array(im).astype(np.float32) / 255.0
        al = arr[..., 3:4]
        rgb = np.where(al > 1e-4, arr[..., :3] / np.maximum(al, 1e-4), 0.0)
        out = np.concatenate([np.clip(rgb, 0, 1), al], axis=2)
        return Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA")


def C(r, g, b):
    return (r / 255.0, g / 255.0, b / 255.0)


def hi_of(c, k=1.30, add=0.06):
    return tuple(min(1.0, v * k + add) for v in c)


CREAM = C(246, 226, 204)
CREAM_HI = C(255, 245, 232)
EYE = C(41, 51, 79)
CHEEK = C(245, 163, 158)
MOUTH = C(128, 71, 66)
TONGUE = C(237, 143, 135)

# ---------------------------------------------------------------------------
# character specs (design reference: legacy clay look, redrawn)
# ---------------------------------------------------------------------------
CHARACTERS = [
    dict(id="boss", name="윤찌",
         skin=CREAM, hair=C(92, 62, 44), hair_hi=C(140, 100, 74), style="swoosh",
         outfit=dict(kind="suit", color=C(45, 62, 96), hi=C(78, 100, 140), shirt=C(246, 246, 250), tie=C(52, 108, 190))),
    dict(id="wife", name="은진",
         skin=CREAM, hair=C(112, 74, 52), hair_hi=C(160, 114, 84), style="long",
         outfit=dict(kind="cardigan", color=C(238, 168, 178), hi=C(252, 202, 208), shirt=C(255, 248, 240)),
         extra="flower"),
    dict(id="pickle", name="피클",
         skin=CREAM, hair=C(146, 196, 120), hair_hi=C(182, 224, 158), style="sprout",
         outfit=dict(kind="plain", color=CREAM, hi=CREAM_HI),
         extra="tag"),
    dict(id="gpt", name="GPT",
         skin=CREAM, hair=C(139, 178, 231), hair_hi=C(199, 222, 250), style="cloud",
         outfit=dict(kind="tie", color=CREAM, hi=CREAM_HI, tie=C(60, 110, 194), tie_hi=C(133, 173, 240))),
    dict(id="gemini", name="제미나이",
         skin=CREAM, hair=C(166, 133, 214), hair_hi=C(208, 184, 244), style="hood",
         outfit=dict(kind="scarf", color=CREAM, hi=CREAM_HI, scarf=C(232, 196, 92)),
         extra="star"),
    dict(id="claude", name="클로드",
         skin=CREAM, hair=C(226, 152, 98), hair_hi=C(250, 190, 142), style="curly",
         outfit=dict(kind="shirt", color=C(248, 240, 230), hi=C(255, 252, 246), collar=C(214, 178, 148)),
         extra="glasses"),
    dict(id="grok", name="그록",
         skin=CREAM, hair=C(86, 66, 110), hair_hi=C(130, 106, 158), style="goggles",
         outfit=dict(kind="scarf", color=CREAM, hi=CREAM_HI, scarf=C(122, 92, 160)),
         extra="goggles"),
    dict(id="muse", name="뮤즈",
         skin=CREAM, hair=C(238, 224, 206), hair_hi=C(252, 244, 232), style="beret",
         outfit=dict(kind="plain", color=CREAM, hi=CREAM_HI),
         extra="phones"),
]


def draw_face(c, head_cy, eye_y, kind, spec):
    c.blob(104, eye_y, 9.0, 12.0, EYE, C(140, 158, 199), ambient=0.9, diffuse=0.15, spec=0.05)
    c.blob(152, eye_y, 9.0, 12.0, EYE, C(140, 158, 199), ambient=0.9, diffuse=0.15, spec=0.05)
    c.blob(100.5, eye_y - 5.5, 3.6, 3.6, C(255, 255, 255), C(255, 255, 255), ambient=1.0, diffuse=0.0, spec=0.0)
    c.blob(148.5, eye_y - 5.5, 3.6, 3.6, C(255, 255, 255), C(255, 255, 255), ambient=1.0, diffuse=0.0, spec=0.0)
    if kind == "sit":
        c.blob(128, eye_y + 24, 10.0, 4.2, MOUTH, MOUTH, ambient=0.9, diffuse=0.1, spec=0.02)
    else:
        c.blob(128, eye_y + 23, 10.5, 7.5, MOUTH, MOUTH, ambient=0.9, diffuse=0.1, spec=0.02)
        c.blob(128, eye_y + 27, 6.0, 3.4, TONGUE, TONGUE, ambient=0.95, diffuse=0.08, spec=0.02)
    c.blob(84, eye_y + 19, 12, 7, CHEEK, CHEEK, alpha=0.60, ambient=0.95, diffuse=0.05, spec=0.0)
    c.blob(172, eye_y + 19, 12, 7, CHEEK, CHEEK, alpha=0.60, ambient=0.95, diffuse=0.05, spec=0.0)
    ex = spec.get("extra")
    if ex == "glasses":
        # thin round frames: dense ring of small blobs + bridge
        for gx in (104, 152):
            for t in range(64):
                ang = t / 64 * 2 * math.pi
                c.blob(gx + math.cos(ang) * 19.5, eye_y + math.sin(ang) * 18.5, 2.1, 2.1,
                       C(96, 74, 54), C(130, 104, 78), ambient=0.85, diffuse=0.2, spec=0.05)
        c.blob(128, eye_y - 1, 9, 1.6, C(96, 74, 54), C(130, 104, 78), ambient=0.85, diffuse=0.2, spec=0.05)
        c.blob(84, eye_y, 2.0, 2.0, C(96, 74, 54), C(130, 104, 78))
        c.blob(172, eye_y, 2.0, 2.0, C(96, 74, 54), C(130, 104, 78))
    if ex == "star":
        star(c, 84, eye_y - 46, 12, C(248, 214, 96), C(255, 240, 176))
    if ex == "flower":
        flower(c, 78, eye_y - 46)
    if ex == "goggles":
        for gx in (100, 156):
            c.blob(gx, eye_y - 46, 19, 15, C(150, 148, 168), C(196, 194, 212), ambient=0.75, diffuse=0.3, spec=0.45)
            c.blob(gx, eye_y - 46, 12.5, 9.5, C(206, 226, 244), C(240, 248, 255), ambient=0.8, diffuse=0.2, spec=0.6)
        c.blob(128, eye_y - 46, 13, 4.0, C(160, 158, 178), C(206, 204, 220))


def star(c, cx, cy, r, col, hi):
    for k in range(5):
        ang = -math.pi / 2 + k * 2 * math.pi / 5
        c.blob(cx + math.cos(ang) * r * 0.5, cy + math.sin(ang) * r * 0.5, r * 0.45, r * 0.45, col, hi,
               ambient=0.85, diffuse=0.25, spec=0.2)


def flower(c, cx, cy):
    for k in range(5):
        ang = k * 2 * math.pi / 5
        c.blob(cx + math.cos(ang) * 6.5, cy + math.sin(ang) * 6.5, 5.2, 5.2,
               C(255, 252, 246), C(255, 255, 255), ambient=0.95, diffuse=0.08, spec=0.05)
    c.blob(cx, cy, 3.6, 3.6, C(246, 206, 108), C(255, 236, 168), ambient=0.95, diffuse=0.08, spec=0.05)


def draw_hair(c, spec, kind, head_cy, hair_cy, hair_top_cy):
    hb, hh = spec["hair"], spec["hair_hi"]
    style = spec["style"]
    if style == "cloud":
        c.blob(80, hair_cy + 16, 27, 27, hb, hh, light=(-0.4, -0.55, 0.73))
        c.blob(176, hair_cy + 16, 27, 27, hb, hh, light=(-0.4, -0.55, 0.73))
        c.blob(128, hair_cy, 70, 44, hb, hh)
        c.blob(128, hair_top_cy, 27, 21, hb, hh, light=(-0.45, -0.6, 0.66))
        c.blob(128, hair_cy + 22, 30, 17, hb, hh, ambient=0.72, diffuse=0.4)
    elif style == "swoosh":  # 대표: side-parted brown wave
        c.blob(128, hair_cy - 2, 68, 44, hb, hh)
        c.blob(92, hair_cy - 18, 40, 26, hb, hh, rot=-0.35)
        c.blob(158, hair_cy - 14, 34, 22, hb, hh, rot=0.30)
        c.blob(74, hair_cy + 12, 20, 20, hb, hh)
        c.blob(182, hair_cy + 14, 17, 17, hb, hh)
    elif style == "long":  # 은진: 긴 웨이브 + 앞머리
        c.blob(128, hair_cy - 2, 70, 46, hb, hh)
        c.blob(76, hair_cy + 40, 24, 52, hb, hh, rot=0.08)
        c.blob(180, hair_cy + 40, 24, 52, hb, hh, rot=-0.08)
        c.blob(70, hair_cy + 74, 20, 22, hb, hh)
        c.blob(186, hair_cy + 74, 20, 22, hb, hh)
        c.blob(96, hair_cy - 26, 32, 20, hb, hh, rot=-0.28)
        c.blob(160, hair_cy - 22, 30, 19, hb, hh, rot=0.26)
    elif style == "curly":  # 클로드: 주황 곱슬(과대하지 않게)
        c.blob(128, hair_cy - 2, 60, 38, hb, hh)
        for ang, r in ((-2.5, 24), (-1.9, 21), (-1.2, 22), (-0.6, 21), (0.1, 21), (0.8, 20), (1.5, 19)):
            c.blob(128 + math.cos(ang) * 52, hair_cy + math.sin(ang) * 28, r, r, hb, hh,
                   light=(-0.4, -0.55, 0.73))
    elif style == "hood":  # 제미나이: 보라 후드(얼굴은 그대로 보이게)
        c.blob(128, hair_cy - 20, 66, 40, hb, hh)
        c.blob(70, hair_cy + 18, 24, 40, hb, hh)
        c.blob(186, hair_cy + 18, 24, 40, hb, hh)
        c.blob(96, hair_cy - 34, 26, 18, hb, hh, rot=-0.3)
        c.blob(160, hair_cy - 32, 24, 17, hb, hh, rot=0.3)
    elif style == "goggles":  # 그록: 보라 짧은 머리 + 고글
        c.blob(128, hair_cy, 70, 46, hb, hh)
        c.blob(84, hair_cy + 14, 24, 22, hb, hh)
        c.blob(174, hair_cy + 14, 24, 22, hb, hh)
        c.blob(128, hair_cy - 26, 34, 22, hb, hh)
    elif style == "beret":  # 뮤즈: 크림 + 보라 베레모
        c.blob(128, hair_cy + 2, 66, 42, hb, hh)
        c.blob(126, hair_cy - 30, 62, 26, C(150, 118, 196), C(190, 164, 232), rot=-0.12)
        c.blob(150, hair_cy - 48, 12, 8, C(150, 118, 196), C(190, 164, 232), rot=-0.3)
    elif style == "sprout":  # 피클: 새싹
        c.blob(128, hair_cy + 4, 68, 44, hb, hh)
        c.blob(128, hair_cy - 40, 6, 26, C(120, 166, 96), C(160, 206, 132))
        c.blob(104, hair_cy - 52, 24, 13, hb, hh, rot=-0.42)
        c.blob(154, hair_cy - 54, 22, 12, hb, hh, rot=0.42)


def draw_outfit(c, spec, kind, head_cy, eye_y):
    o = spec["outfit"]
    k = o["kind"]
    if kind == "sit":
        ty = 152
    else:
        ty = 186
    # garment vertical budget: seated art must end at the hip contact row (190)
    ry_k = 0.86 if kind == "sit" else 1.0
    # seated garment must end on the hip contact row 190 -> last opaque 189
    gy, gry = (156.0, 33.0) if kind == "sit" else (200.0, 40.0)
    if k == "suit":
        # jacket: one torso panel + shoulders, white shirt wedge, tie
        c.blob(128, gy, 47, gry, o["color"], o["hi"])
        c.blob(100, ty + 1, 21, 15, o["color"], o["hi"], rot=0.12)
        c.blob(156, ty + 1, 21, 15, o["color"], o["hi"], rot=-0.12)
        c.blob(128, ty + 8, 14, 24 * ry_k, o["shirt"], C(255, 255, 255))
        tie(c, ty, o["tie"], o.get("tie_hi", hi_of(o["tie"])), ry_k)
    elif k == "tie":
        tie(c, ty, o["tie"], o.get("tie_hi", hi_of(o["tie"])), ry_k)
    elif k == "cardigan":
        c.blob(128, gy + 1, 46, gry - 2, o["color"], o["hi"])
        c.blob(98, ty + 1, 20, 14, o["color"], o["hi"], rot=0.12)
        c.blob(158, ty + 1, 20, 14, o["color"], o["hi"], rot=-0.12)
        c.blob(128, ty + 8, 12, 22 * ry_k, o["shirt"], C(255, 255, 255))
        for dy in (-6, 6, 18):
            c.blob(120, ty + dy * ry_k, 2.6, 2.6, C(206, 130, 142), C(240, 180, 190))
    elif k == "shirt":
        c.blob(128, ty + 12, 26, 22, o["color"], o["hi"])
        c.blob(112, ty - 2, 12, 8, o["collar"], hi_of(o["collar"]), rot=0.3)
        c.blob(144, ty - 2, 12, 8, o["collar"], hi_of(o["collar"]), rot=-0.3)
    elif k == "scarf":
        c.blob(128, ty - 6, 26, 12, o["scarf"], hi_of(o["scarf"]))
        c.blob(140, ty + 18 * ry_k, 9, 20 * ry_k, o["scarf"], hi_of(o["scarf"]), rot=-0.1)
    if spec.get("extra") == "tag":
        c.blob(170, ty + 8, 12, 8, C(255, 255, 255), C(255, 255, 255), ambient=0.95, diffuse=0.05)
        c.blob(170, ty + 8, 0.9, 5, C(120, 176, 116), C(150, 200, 140))
    if spec.get("extra") == "phones":
        c.blob(62, head_cy + 4, 12, 16, C(150, 118, 196), C(190, 164, 232))
        c.blob(194, head_cy + 4, 12, 16, C(150, 118, 196), C(190, 164, 232))
        star(c, 62, head_cy + 2, 7, C(248, 214, 96), C(255, 240, 176))
        star(c, 194, head_cy + 2, 7, C(248, 214, 96), C(255, 240, 176))
        for t in range(14):
            ang = math.pi + t / 13 * math.pi
            c.blob(128 + math.cos(ang) * 70, head_cy - 30 + math.sin(ang) * 24, 4.2, 4.2,
                   C(150, 118, 196), C(190, 164, 232))


def tie(c, ty, col, hi, ry_k=1.0):
    c.blob(128, ty + 2, 8.5, 7.0, col, hi, ambient=0.75, diffuse=0.4, spec=0.25)
    c.blob(128, ty + 2 + 22 * ry_k, 11.0, 17.0 * ry_k, col, hi, ambient=0.72, diffuse=0.4, spec=0.25)
    c.blob(128, ty + 2 + 36 * ry_k, 7.0, 5.4 * ry_k, col, hi, ambient=0.7, diffuse=0.4, spec=0.2)


def draw_cell(spec, kind="idle", frame=0, bob=0.0):
    c = Clay(CELL, CELL, ss=4)
    b = bob
    if kind == "sit":
        c.blob(128, 150 + b, 48, 34, spec["skin"], CREAM_HI)
        c.blob(128, 169.4 + b, 52, 19.6, spec["skin"], CREAM_HI, light=(-0.36, -0.5, 0.78))
        c.blob(72, 152 + b, 14, 23, spec["skin"], CREAM_HI, rot=0.25)
        c.blob(184, 152 + b, 14, 23, spec["skin"], CREAM_HI, rot=-0.25)
        c.blob(64, 174 + b, 10, 10, spec["skin"], CREAM_HI)
        c.blob(192, 174 + b, 10, 10, spec["skin"], CREAM_HI)
        head_cy, hair_cy, hair_top_cy = 104 + b, 76 + b, 54 + b
    else:
        feet = {
            0: [(94, 236.5), (158, 237.0)],
            1: [(104, 237.0), (152, 237.0)],
            2: [(162, 236.5), (98, 237.0)],
            3: [(105, 236.5), (151, 236.5)],
        }[frame % 4]
        for fx, fy in feet:
            c.blob(fx, fy + b, 19, 6.5, spec["skin"], CREAM_HI)
        c.blob(128, 184 + b, 54, 52, spec["skin"], CREAM_HI)
        sw = {0: 4.0, 1: 0.0, 2: -4.0, 3: 0.0}[frame % 4] if kind == "walk" else 0.0
        c.blob(68, 186 + b - sw, 15, 26, spec["skin"], CREAM_HI, rot=0.22)
        c.blob(188, 186 + b + sw, 15, 26, spec["skin"], CREAM_HI, rot=-0.22)
        c.blob(62, 208 + b - sw, 11, 11, spec["skin"], CREAM_HI)
        c.blob(194, 208 + b + sw, 11, 11, spec["skin"], CREAM_HI)
        head_cy, hair_cy, hair_top_cy = 124 + b, 90 + b, 64 + b

    # head, hair, face, outfit (hair before face; accessories after)
    c.blob(128, head_cy, 64, 58, spec["skin"], CREAM_HI)
    draw_hair(c, spec, kind, head_cy, hair_cy, hair_top_cy)
    draw_face(c, head_cy, head_cy + 18, kind, spec)
    draw_outfit(c, spec, kind, head_cy, head_cy + 18)
    return c.finish()


def measure(im):
    a = np.array(im)[..., 3]
    ys, xs = np.where(a > 16)
    return dict(minX=int(xs.min()), minY=int(ys.min()), maxX=int(xs.max()), maxY=int(ys.max()))


def main():
    os.makedirs(OUT, exist_ok=True)
    records = {}
    for spec in CHARACTERS:
        d = os.path.join(OUT, spec["id"])
        os.makedirs(d, exist_ok=True)
        entry = {"id": spec["id"], "displayName": spec["name"], "poses": {}}
        # idle
        idle = draw_cell(spec, "idle", 0)
        idle.save(os.path.join(d, "idle.png"))
        mi = measure(idle)
        entry["poses"]["idle"] = {"bbox": mi, "anchor": [128, 243], "headAnchor": [128, mi["minY"]]}
        # walk (4 frames, no bob -> foot row constant)
        sheet = Image.new("RGBA", (CELL * 4, CELL), (0, 0, 0, 0))
        frames_bbox = []
        for f in range(4):
            im = draw_cell(spec, "walk", f)
            sheet.alpha_composite(im, (f * CELL, 0))
            frames_bbox.append(measure(im))
        sheet.save(os.path.join(d, "walk.png"))
        entry["poses"]["walk"] = {
            "frames": 4, "fps": 8, "anchor": [128, 243], "headAnchor": [128, min(b["minY"] for b in frames_bbox)],
            "framesBbox": frames_bbox,
            "topShakePx": max(b["minY"] for b in frames_bbox) - min(b["minY"] for b in frames_bbox),
            "bottom": [b["maxY"] for b in frames_bbox],
        }
        # sit
        sit = draw_cell(spec, "sit", 0)
        sit.save(os.path.join(d, "sit.png"))
        ms = measure(sit)
        entry["poses"]["sit"] = {"bbox": ms, "anchor": [128, ms["maxY"] + 1], "headAnchor": [128, ms["minY"]]}
        entry["files"] = {
            "idle.png": hashlib.sha256(open(os.path.join(d, "idle.png"), "rb").read()).hexdigest(),
            "walk.png": hashlib.sha256(open(os.path.join(d, "walk.png"), "rb").read()).hexdigest(),
            "sit.png": hashlib.sha256(open(os.path.join(d, "sit.png"), "rb").read()).hexdigest(),
        }
        records[spec["id"]] = entry
        print(spec["id"], "idle", mi, "sit", ms, "walkTop", entry["poses"]["walk"]["headAnchor"],
              "shake", entry["poses"]["walk"]["topShakePx"], "bottom", entry["poses"]["walk"]["bottom"])

    out = {"schemaVersion": 1, "scale": SCALE, "cell": [CELL, CELL],
           "spec": {"footAnchor": [128, 243], "sitAnchor": [128, 190]}, "actors": records}
    with open(os.path.join(ROOT, "docs", "actor-measurements.json"), "w") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
    print("wrote docs/actor-measurements.json")


if __name__ == "__main__":
    main()

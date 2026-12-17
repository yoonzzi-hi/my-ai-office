#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — Phase 2-B P2-2: clean clay-wood desk tops (책상 상판 X자 제거).

The D5 cross-review found a thin X on every desk top. It is baked into the
asset: `tools/make_assets.py:make_desk_top()` draws an inset diamond outline and
three "wood grain" lines whose endpoints differ in y (0.25→0.75, 0.5→0.9,
0.7→0.45), so the strokes cross the top face and each other.

This tool repaints only the *top face* of `desk-{a,b}/desk-top.png`:

  * the alpha channel (silhouette, anchor, 320x256 canvas) is copied unchanged,
    so the locked projection, part anchors and the desk-top corner check
    (tools/verify_geometry.py: T(144,142) R(208,174) B(176,190) L(112,158))
    cannot move;
  * the top face is filled with a soft clay-wood gradient (no strokes), a
    low-frequency clay mottle, a gentle sheen and a rebuilt soft rim
    (light on the two upper edges, shade on the two lower edges);
  * the grain stays *parallel* to the local x axis at 4-6% alpha, never crossing.

Output: assets/v9/furniture/desk-{a,b}/desk-top.png (same size/mode/anchor)
        docs/desk-top-repaint.json
"""
import hashlib
import json
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

W, H = 1200, 800
TW, TH, OX, OY = 64, 32, 600, 154
HPX = 96.0
DESK_TOP_Z = 0.50
S = 4  # supersample

PALETTES = {
    "a": {
        "top": (243, 203, 140),
        "top_hi": (252, 224, 166),
        "top_sh": (224, 176, 108),
        "rim_light": (255, 240, 205),
        "rim_shade": (186, 128, 64),
        "grain_dark": (206, 158, 96),
        "grain_light": (255, 226, 170),
    },
    "b": {
        "top": (200, 152, 96),
        "top_hi": (210, 160, 103),
        "top_sh": (168, 118, 66),
        "rim_light": (226, 186, 130),
        "rim_shade": (128, 76, 30),
        "grain_dark": (170, 118, 64),
        "grain_light": (232, 194, 140),
    },
}


def P(gx, gy, z=0.0):
    return (OX + (gx - gy) * TW / 2.0, OY + (gx + gy) * TH / 2.0 - z * HPX)


def art_mapper(anchor_world_screen, anchor_px=(160, 214)):
    ax, ay = anchor_world_screen
    px, py = anchor_px

    def m(sx, sy):
        return (px + sx - ax, py + sy - ay)
    return m


def corners():
    A = P(8.0, 8.5)                     # desk-a art anchor (make_assets.make_desk_top)
    m = art_mapper(A, (160, 214))
    def sp(x, y, z=0.0):
        sx, sy = P(x, y, z)
        return m(sx, sy)
    return {"T": sp(7, 8, DESK_TOP_Z), "R": sp(9, 8, DESK_TOP_Z),
            "B": sp(9, 9, DESK_TOP_Z), "L": sp(7, 9, DESK_TOP_Z)}


def smooth_noise(shape, seed, sigma):
    rng = np.random.default_rng(seed)
    n = rng.normal(0, 1, shape).astype(np.float32)
    im = Image.fromarray(((n - n.min()) / (n.max() - n.min()) * 255).astype(np.uint8), "L")
    im = im.filter(ImageFilter.GaussianBlur(sigma))
    a = np.array(im).astype(np.float32) / 255.0
    return (a - a.mean()) / max(a.std(), 1e-6)


def build_top_face(pal, size, c):
    """RGBA float array (H*S, W*S, 4) of the repainted top face, in 0..1."""
    w, h = size
    Wf, Hf = w * S, h * S
    # polygon at supersample
    pts = [(c[k][0] * S, c[k][1] * S) for k in ("T", "R", "B", "L")]

    mask_im = Image.new("L", (Wf, Hf), 0)
    ImageDraw.Draw(mask_im).polygon(pts, fill=255)
    mask = np.array(mask_im).astype(np.float32) / 255.0
    # 0.35px erosion so the original anti-aliased silhouette stays on top
    inner_im = Image.new("L", (Wf, Hf), 0)
    ImageDraw.Draw(inner_im).polygon(pts, fill=255)
    inner = np.array(inner_im.filter(ImageFilter.MinFilter(5))).astype(np.float32) / 255.0
    cov = np.clip(mask * 0.55 + inner * 0.45, 0, 1)

    yy, xx = np.mgrid[0:Hf, 0:Wf].astype(np.float32)
    # face-local coordinates: s along T->R, t along T->L
    T = np.array(pts[0]); R = np.array(pts[1]); B = np.array(pts[2]); L = np.array(pts[3])
    e1 = R - T          # local +x (screen down-right)
    e2 = L - T          # local +y?
    M = np.array([[e1[0], e2[0]], [e1[1], e2[1]]], np.float32)
    Minv = np.linalg.inv(M)
    dx = xx - T[0]; dy = yy - T[1]
    s = Minv[0, 0] * dx + Minv[0, 1] * dy
    t = Minv[1, 0] * dx + Minv[1, 1] * dy

    base = np.array(pal["top"], np.float32) / 255.0
    hi = np.array(pal["top_hi"], np.float32) / 255.0
    sh = np.array(pal["top_sh"], np.float32) / 255.0

    # 1) broad light: the plate is lit from the upper left, so the back-left
    #    half of the slab catches more light than the front lip
    f = 0.55 + 0.45 * np.clip(1.0 - (t * 0.75 + s * 0.25), 0, 1)   # 0..1 across the face
    col = sh[None, None, :] * (1 - f[..., None]) + hi[None, None, :] * f[..., None]

    # 2) clay mottle: two octaves of very low-frequency noise (±1.4%)
    n1 = smooth_noise((Hf, Wf), 11, 6 * S)
    n2 = smooth_noise((Hf, Wf), 29, 2.2 * S)
    mottle = (n1 * 0.8 + n2 * 0.2) * 0.014
    col = col * (1.0 + mottle[..., None])

    # 3) sheen: soft highlight band just inside the upper edges
    sheen = np.exp(-((t - 0.10) / 0.22) ** 2) * np.exp(-((s - 0.35) / 0.55) ** 2)
    col = col * (1 - 0.16 * sheen[..., None]) + np.array(pal["rim_light"], np.float32)[None, None, :] / 255.0 * (0.16 * sheen[..., None])

    # 4) grain: parallel strokes along the local x axis only (never crossing),
    #    at 4-6% so it reads as clay wood, not as a scratch
    grain = np.zeros((Hf, Wf), np.float32)
    for g_t, amp, sd in ((0.24, 0.055, 17), (0.46, 0.045, 23), (0.68, 0.05, 19), (0.86, 0.035, 13)):
        wob = smooth_noise((Hf, Wf), sd, 5 * S) * 0.012
        grain += amp * np.exp(-((t - (g_t + wob)) / 0.035) ** 2)
    grain = np.clip(grain, 0, 0.085)
    dark = np.array(pal["grain_dark"], np.float32) / 255.0
    col = col * (1 - grain[..., None]) + dark[None, None, :] * grain[..., None]

    # 5) rebuilt soft rim: light on the two upper edges (T-L, T-R), shade on the
    #    two lower edges (B-L, B-R). Distance to the polygon edge via the mask.
    edge_dist = np.array(Image.fromarray(((1 - inner) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.9 * S))).astype(np.float32) / 255.0
    upper = np.clip(1.0 - (t * 0.55 + s * 0.45) - 0.18, 0, 1) ** 0.7      # near the upper edges
    lower = np.clip((t * 0.55 + s * 0.45) - 0.78, 0, 1) ** 0.7            # near the front edges
    rim_l = (np.exp(-((edge_dist - 0.045) / 0.045) ** 2) * upper * 0.55)
    rim_s = (np.exp(-((edge_dist - 0.05) / 0.06) ** 2) * lower * 0.30)
    rl = np.array(pal["rim_light"], np.float32) / 255.0
    rs = np.array(pal["rim_shade"], np.float32) / 255.0
    col = col * (1 - rim_l[..., None]) + rl[None, None, :] * rim_l[..., None]
    col = col * (1 - rim_s[..., None]) + rs[None, None, :] * rim_s[..., None]

    out = np.zeros((Hf, Wf, 4), np.float32)
    out[..., :3] = np.clip(col, 0, 1)
    out[..., 3] = cov
    return out, cov


def composite(asset_rgba, face, cov):
    """face over the original asset, only where the face covers."""
    w, h = asset_rgba.shape[1], asset_rgba.shape[0]
    orig = asset_rgba.astype(np.float32) / 255.0
    face_im = Image.fromarray((np.clip(face[..., :3], 0, 1) * 255 + .5).astype(np.uint8))
    face_im = face_im.resize((w, h), Image.LANCZOS)
    cov_im = Image.fromarray((np.clip(cov, 0, 1) * 255 + .5).astype(np.uint8)).resize((w, h), Image.LANCZOS)
    cov1 = np.array(cov_im).astype(np.float32) / 255.0
    face1 = np.array(face_im).astype(np.float32) / 255.0
    a = cov1[..., None]
    rgb = orig[..., :3] * (1 - a) + face1 * a
    # the old grain strokes were drawn with an RGBA fill straight into the layer,
    # so they punched alpha holes (fill alpha 130) instead of tinting the wood —
    # that is what the "X" really was: semi-transparent scratches in the slab.
    # The repainted face is a solid slab, so it becomes fully opaque here.
    alpha = orig[..., 3] * (1 - cov1) + cov1
    return np.clip(np.dstack([rgb, alpha]) * 255 + .5, 0, 255).astype(np.uint8)


def scratch_metric(rgba, c):
    """high-frequency edge energy inside the top face (the X lines were the only
    thin high-contrast strokes there)"""
    a = rgba.astype(np.float32)
    mask = a[..., 3] > 200
    g = np.zeros(mask.shape, np.float32)
    g[1:-1, 1:-1] = np.abs(4 * a[1:-1, 1:-1, 1] - a[:-2, 1:-1, 1] - a[2:, 1:-1, 1]
                           - a[1:-1, :-2, 1] - a[1:-1, 2:, 1])
    # restrict to the inner top face (2.5px inside the diamond)
    m = Image.new("L", (rgba.shape[1], rgba.shape[0]), 0)
    pts = [(c[k][0], c[k][1]) for k in ("T", "R", "B", "L")]
    ImageDraw.Draw(m).polygon(pts, fill=255)
    inner = np.array(m.filter(ImageFilter.MinFilter(7))).astype(np.float32) / 255.0
    sel = (inner > 0.5) & mask
    strong = int(((g > 26) & sel).sum())
    return {"strongEdgePx": strong, "meanEdge": round(float(g[sel].mean()), 2) if sel.any() else None,
            "pixels": int(sel.sum())}


def main():
    c = corners()
    report = {"generatedFrom": "tools/make_desk_tops_v2.py", "topFaceCornersPx": {k: [round(v[0], 2), round(v[1], 2)] for k, v in c.items()},
              "desks": {}}
    for key in ("a", "b"):
        path = os.path.join(ROOT, f"assets/v9/furniture/desk-{key}/desk-top.png")
        img = Image.open(path).convert("RGBA")
        before = np.array(img)
        pal = PALETTES[key]
        face, cov = build_top_face(pal, img.size, c)
        after = composite(before, face, cov)
        out = Image.fromarray(after, "RGBA")
        out.save(path, optimize=True)
        rec = {
            "path": f"assets/v9/furniture/desk-{key}/desk-top.png",
            "size": list(img.size),
            "alphaBboxBefore": alpha_bbox(before),
            "alphaBboxAfter": alpha_bbox(np.array(out)),
            "silhouetteChanges": int(((before[..., 3] > 128) != (np.array(out)[..., 3] > 128)).sum()),
            "alphaHolesBefore": int(((before[..., 3] > 0) & (before[..., 3] < 250)).sum()),
            "alphaHolesAfter": int(((np.array(out)[..., 3] > 0) & (np.array(out)[..., 3] < 250)).sum()),
            "scrollBefore": scratch_metric(before, c),
            "scrollAfter": scratch_metric(np.array(out), c),
            "sha256": hashlib.sha256(open(path, "rb").read()).hexdigest(),
        }
        report["desks"][key] = rec
        print(f"desk-{key}: silhouette Δpx={rec['silhouetteChanges']} · strongEdge {rec['scrollBefore']['strongEdgePx']} → {rec['scrollAfter']['strongEdgePx']}")
    os.makedirs(os.path.join(ROOT, "docs"), exist_ok=True)
    with open(os.path.join(ROOT, "docs/desk-top-repaint.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)


def alpha_bbox(arr):
    a = arr[..., 3]
    ys, xs = np.where(a > 16)
    if len(xs) == 0:
        return None
    return [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — Phase 2-C: 확정 4구역 배경(햇살이 비추는 아치형 창의 AI 사무실.png)
2:1 정합 · 창유리 마스크(아치 창 3개) · 가구 파츠 분리 · 4구역 맵 데이터 생성.

v1 = 확정 원본(1536x1024)에 H_opt(실측 바닥/벽 축 → 2:1 격자)을 적용한 1200x800 중간 좌표계.
final = v1 을 캔버스 중앙(600,400) 기준 1/K 로 축소한 1200x800 (모든 구역·정원이 18x18 격자 안에 들어오게).
모든 실측 박스는 v1 px 로 적고, 스크립트가 final px / 타일 좌표로 변환한다.
"""
import json
import math
import os
import cv2
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = "/workspace/downloads/햇살이 비추는 아치형 창의 AI 사무실.png"
OUT = os.path.join(ROOT, "assets/v9")
FURN = os.path.join(OUT, "furniture")
V91 = os.path.join(ROOT, "data/v9")

W, H = 1200, 800
K = 1.06                      # zoom-out about (600,400)
CXY = (600.0, 400.0)

H_OPT = np.array([
    [0.7582606833267257, -0.14941152485945614, 84.70497971964667],
    [0.027825024212546984, 0.5847121414851809, 48.58096804645206],
    [4.6889891104848864e-05, -0.0001893506957100249, 1.0],
], dtype=float)

A_SCALE3 = np.array([
    [1.0 / K, 0, CXY[0] - CXY[0] / K],
    [0, 1.0 / K, CXY[1] - CXY[1] / K],
    [0, 0, 1],
], dtype=float)
A_SCALE = A_SCALE3[:2]

TILE_W, TILE_H = 64, 32
ORIGIN_X, ORIGIN_Y = 600, 154
HEIGHT_PX = 96.0


def v1_to_final_xy(x, y):
    return ((x - CXY[0]) / K + CXY[0], (y - CXY[1]) / K + CXY[1])


def v1_tile(x, y):
    u = ((x - ORIGIN_X) / (TILE_W / 2.0) + (y - ORIGIN_Y) / (TILE_H / 2.0)) / 2.0
    v = ((y - ORIGIN_Y) / (TILE_H / 2.0) - (x - ORIGIN_X) / (TILE_W / 2.0)) / 2.0
    return u, v


def tile_from_v1(x, y):
    u1, v1 = v1_tile(x, y)
    c = (CXY[1] - ORIGIN_Y) / 32.0   # 7.6875
    return (u1 - c) / K + c, (v1 - c) / K + c


def to_screen(u, v):
    return ORIGIN_X + (u - v) * TILE_W / 2.0, ORIGIN_Y + (u + v) * TILE_H / 2.0


def r2(t):
    return (round(float(t[0]), 2), round(float(t[1]), 2))


# ---------------------------------------------------------------- windows
WINDOWS = {
    "ceo": [(375, 198), (402, 178), (432, 166), (462, 158), (466, 210), (430, 226), (388, 240), (374, 236)],
    "ai1": [(848, 236), (872, 230), (900, 238), (928, 252), (930, 304), (888, 298), (850, 288)],
    "ai2": [(1002, 312), (1024, 304), (1052, 318), (1090, 334), (1092, 384), (1045, 374), (1004, 360)],
}


def build_window_mask(v1_rgb):
    im = v1_rgb.astype(int)
    R, G, B = im[..., 0], im[..., 1], im[..., 2]
    fol = ((B < 78) & (G > 105) & (G > B + 50) & (R < 246) & (G > R - 45)).astype(np.uint8) * 255
    out = np.zeros((H, W), np.uint8)
    for name, poly in WINDOWS.items():
        pm = np.zeros((H, W), np.uint8)
        cv2.fillPoly(pm, [np.array(poly, np.int32)], 255)
        m = cv2.bitwise_and(fol, pm)
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        # 유리판 위쪽의 밝은(반사) 부분까지 채운다: 세로 닫기 → 열림 폴리곤 안으로 제한
        cl = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (9, 45)))
        er = cv2.erode(pm, np.ones((5, 5), np.uint8))
        m2 = cv2.bitwise_and(cl, er)
        out = np.maximum(out, m2)
    return cv2.GaussianBlur(out, (3, 3), 0.6)


# ---------------------------------------------------------------- mask helpers
def poly_mask(poly):
    m = np.zeros((H, W), np.uint8)
    cv2.fillPoly(m, [np.array(poly, np.int32)], 255)
    return m


def polys_mask(polys):
    m = np.zeros((H, W), np.uint8)
    for p in polys:
        cv2.fillPoly(m, [np.array(p, np.int32)], 255)
    return m


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


class PartBuilder:
    def __init__(self, final_rgb):
        self.final = final_rgb
        self.parts = {}

    def add(self, def_id, part_id, crop_v1, mask_v1, anchor_v1, inst_xy, role=None, localOrder=30, bounds=None,
            emissive=None, note=None):
        x0, y0, x1, y1 = crop_v1
        fx0, fy0 = v1_to_final_xy(x0, y0)
        fx1, fy1 = v1_to_final_xy(x1, y1)
        fx0, fy0, fx1, fy1 = int(math.floor(fx0)), int(math.floor(fy0)), int(math.ceil(fx1)), int(math.ceil(fy1))
        fx0, fy0 = max(0, fx0), max(0, fy0)
        fx1, fy1 = min(W, fx1), min(H, fy1)
        w, h = fx1 - fx0, fy1 - fy0
        # 그림은 final 좌표에서 그대로 잘라 낸다
        crop = np.ascontiguousarray(self.final[fy0:fy1, fx0:fx1])
        # 마스크는 v1 좌표 → final crop 좌표로 리사이즈 워프
        sx = (fx1 - fx0) / float(x1 - x0)
        sy = (fy1 - fy0) / float(y1 - y0)
        M = np.array([[sx, 0, -x0 * sx], [0, sy, -y0 * sy]], dtype=float)
        mask = cv2.warpAffine(mask_v1, M, (w, h), flags=cv2.INTER_LINEAR)
        rgba = cv2.cvtColor(crop, cv2.COLOR_RGB2RGBA)
        rgba[..., 3] = mask
        d = os.path.join(FURN, def_id)
        os.makedirs(d, exist_ok=True)
        Image.fromarray(rgba).save(os.path.join(d, part_id + ".png"), optimize=True)
        ax, ay = v1_to_final_xy(*anchor_v1)
        axp, ayp = ax - fx0, ay - fy0
        # anchorPx 는 그림 안에 있어야 한다(로더 검증). 밖이면 crop 하단 중앙을 기준으로 local 을 다시 계산
        if not (0 <= axp <= w and 0 <= ayp <= h):
            axp, ayp = w / 2.0, h - 1.0
        axs, ays = fx0 + axp, fy0 + ayp
        lu = ((axs - ORIGIN_X) / (TILE_W / 2.0) + (ays - ORIGIN_Y) / (TILE_H / 2.0)) / 2.0
        lv = ((ays - ORIGIN_Y) / (TILE_H / 2.0) - (axs - ORIGIN_X) / (TILE_W / 2.0)) / 2.0
        local = {"x": round(lu - inst_xy[0], 4), "y": round(lv - inst_xy[1], 4), "z": 0}
        info = {
            "id": part_id,
            "src": f"assets/v9/furniture/{def_id}/{part_id}.png",
            "size": {"w": w, "h": h},
            "anchorPx": {"x": round(axp, 2), "y": round(ayp, 2)},
            "local": local,
        }
        if role:
            info["role"] = role
        info["localOrder"] = localOrder
        if bounds:
            info["bounds"] = bounds
        if emissive:
            info["emissive"] = emissive
        if note:
            info["note"] = note
        self.parts.setdefault(def_id, {})[part_id] = info
        return info


def bbox_of_mask(mask, pad=2):
    ys, xs = np.where(mask > 16)
    return (max(0, int(xs.min()) - pad), max(0, int(ys.min()) - pad),
            min(W, int(xs.max()) + pad + 1), min(H, int(ys.max()) + pad + 1))


def color_masks(v1):
    im = v1.astype(int)
    R, G, B = im[..., 0], im[..., 1], im[..., 2]
    green = ((G >= R - 25) & (G > B + 40) & (G > 100) & (B < 115)).astype(np.uint8) * 255
    return im, R, G, B, green


# ======================================================================
#  LAYOUT  (all distances in v1 px unless noted)
# ======================================================================

# --- AI 책상 6세트: (defId, crop bbox, (cx,cy) 좌석 바닥 기준 px)
AI_DESKS = [
    ("desk-ai-1", (724, 268, 821, 365), (796, 319)),
    ("desk-ai-2", (826, 304, 923, 398), (898, 355)),
    ("desk-ai-3", (919, 349, 1016, 444), (991, 400)),
    ("desk-ai-4", (745, 352, 843, 458), (818, 403)),
    ("desk-ai-5", (843, 390, 944, 500), (918, 441)),
    ("desk-ai-6", (1002, 394, 1103, 503), (1077, 445)),
]
# chair poly relative to bbox (w,h): (rx0,ry0,rx1,ry1) in fraction of w for x, px for y
CHAIR_REL = {"fx0": 0.55, "fx1": 0.93, "y1": 58, "seatLine": 38}

# --- 대표실 책상 2세트
CEO_DESKS = [
    ("desk-ceo-1", (480, 185, 612, 282), (580, 239),
     [(72, 0), (128, 0), (131, 34), (127, 58), (104, 58), (94, 42), (72, 28)], 36),
    ("desk-ceo-2", (355, 235, 502, 350), (456, 293),
     [(73, 2), (130, 2), (132, 34), (128, 60), (102, 60), (92, 44), (73, 30)], 40),
]

# --- 6인 타원형 단체 테이블
COLLAB_ANCHOR = (628, 448)          # 테이블 바닥 중심(px)
COLLAB_TABLE_POLY = [(556, 392), (585, 362), (625, 350), (672, 356), (702, 382), (704, 420),
                     (672, 446), (628, 455), (585, 440), (560, 418)]
COLLAB_CHAIRS_FAR = {
    "seat_tl": ((538, 326, 606, 394), [(538, 332), (600, 328), (604, 384), (574, 392), (540, 378)], (570, 384)),
    "seat_tr": ((620, 334, 696, 400), [(622, 336), (692, 338), (692, 390), (656, 398), (622, 384)], (658, 392)),
    "seat_l": ((524, 368, 594, 434), [(526, 370), (590, 372), (592, 424), (560, 432), (526, 418)], (553, 428)),
}
COLLAB_CHAIRS_NEAR = {
    "seat_r": ((676, 384, 742, 452), [(678, 386), (736, 390), (742, 440), (710, 448), (682, 434)], (708, 448)),
    "seat_bl": ((570, 404, 640, 472), [(572, 406), (634, 408), (636, 462), (604, 470), (572, 456)], (607, 460)),
    "seat_br": ((636, 414, 712, 482), [(638, 416), (706, 418), (708, 472), (676, 480), (638, 466)], (671, 469)),
}

# --- 탕비실 바테이블 · 스툴 2개
BAR_ANCHOR = (235, 525)
BAR_POLY = [(150, 470), (160, 458), (215, 438), (290, 440), (312, 466), (322, 495), (322, 536), (150, 536)]
STOOLS = [
    ("pantry-stool-1", (216, 494, 281, 542), (248, 530)),
    ("pantry-stool-2", (270, 492, 330, 542), (300, 530)),
]

# --- 정원 벤치 2개
BENCHES = [
    ("garden-bench-1", (348, 604, 536, 670), (445, 660)),
    ("garden-bench-2", (693, 602, 806, 672), (750, 660)),
]

# v1 px 직선/영역: 앞벽 밴드(y 534..590) 와 내부 벽(대각선)
FRONT_WALL_BAND = rect(280, 534, 1088, 592)
INNER_WALL_BAND = [(282, 330), (470, 300), (585, 425), (585, 560), (440, 560), (440, 500), (282, 500)]


def main():
    os.makedirs(FURN, exist_ok=True)
    os.makedirs(V91, exist_ok=True)
    src = cv2.cvtColor(cv2.imread(SRC), cv2.COLOR_BGR2RGB)
    v1 = cv2.warpPerspective(src, H_OPT, (W, H), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE)
    bg = np.median(np.vstack([v1[:8, :8].reshape(-1, 3), v1[:8, -8:].reshape(-1, 3),
                              v1[-8:, :8].reshape(-1, 3), v1[-8:, -8:].reshape(-1, 3)]), axis=0).astype(int)
    final = cv2.warpAffine(v1, A_SCALE, (W, H), flags=cv2.INTER_LANCZOS4,
                           borderMode=cv2.BORDER_CONSTANT, borderValue=tuple(int(v) for v in bg))
    Image.fromarray(final).save(os.path.join(OUT, "room-base.png"), optimize=True)

    # ---- window mask
    wm_v1 = build_window_mask(v1)
    wm = cv2.warpAffine(wm_v1, A_SCALE, (W, H), flags=cv2.INTER_LINEAR, borderValue=0)
    wm = cv2.GaussianBlur(wm, (3, 3), 0.5)
    wm_rgba = np.zeros((H, W, 4), np.uint8)
    wm_rgba[..., :3] = 255
    wm_rgba[..., 3] = wm
    Image.fromarray(wm_rgba, "RGBA").save(os.path.join(OUT, "window-glass-mask.png"), optimize=True)
    # 창별 유리 bbox (최종 캔버스 px) — 비/눈 파티클 분포용
    win_boxes = []
    for name, poly in WINDOWS.items():
        m1 = cv2.bitwise_and(wm_v1, poly_mask(poly))
        mf = cv2.warpAffine(m1, A_SCALE, (W, H), flags=cv2.INTER_NEAREST, borderValue=0)
        yy2, xx2 = np.where(mf > 16)
        if len(xx2):
            win_boxes.append({"id": name, "bbox": [int(xx2.min()), int(yy2.min()),
                                                   int(xx2.max() - xx2.min() + 1), int(yy2.max() - yy2.min() + 1)]})
    per = {}
    for wb in win_boxes:
        bx, by, bw, bh = wb["bbox"]
        per[wb["id"]] = int((wm[by:by + bh, bx:bx + bw] > 16).sum())
    ys, xs = np.where(wm > 16)
    with open(os.path.join(ROOT, "docs/window-mask-measurements.json"), "w", encoding="utf-8") as f:
        json.dump({
            "generatedFrom": "tools/make_room_v91.py",
            "source": "assets/v9/room-base.png",
            "mask": {"path": "assets/v9/window-glass-mask.png", "x": 0, "y": 0, "w": W, "h": H, "size": [W, H]},
            "windows": list(WINDOWS.keys()),
            "perWindowPx": per,
            "glassPixels": int(sum(per.values())),
            "bbox": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())],
            "note": "아치 창 3개(대표실 1 + AI 사무실 위-오른쪽 2)의 유리판만 알파 255. 창살·창틀·벽은 0.",
        }, f, ensure_ascii=False, indent=2)

    im, R, G, B, green = color_masks(v1)
    PB = PartBuilder(final)

    # ================================================================ defs
    defs = []          # furniture-catalog defs
    instances = []     # map.furniture
    spawns = []
    assignments = {}
    seats_meta = []    # for docs

    def tile_of(px):
        return r2(tile_from_v1(*px))

    def bounds_from_crop(crop_v1, inst_xy, pad=0.0):
        x0, y0, x1, y1 = crop_v1
        cs = [tile_from_v1(x0, y0), tile_from_v1(x1, y0), tile_from_v1(x1, y1), tile_from_v1(x0, y1)]
        us = [c[0] for c in cs]
        vs = [c[1] for c in cs]
        return {
            "minX": round(min(us) - inst_xy[0] - pad, 2), "maxX": round(max(us) - inst_xy[0] + pad, 2),
            "minY": round(min(vs) - inst_xy[1] - pad, 2), "maxY": round(max(vs) - inst_xy[1] + pad, 2),
            "minZ": 0.0, "maxZ": 1.35,
        }

    # ---------------- AI desks
    for def_id, crop, seat_px in AI_DESKS:
        x0, y0, x1, y1 = crop
        w = x1 - x0
        cx0 = int(round(x0 + CHAIR_REL["fx0"] * w))
        cx1 = int(round(x0 + CHAIR_REL["fx1"] * w))
        cy0, cy1 = y0, y0 + CHAIR_REL["y1"]
        seat_line = y0 + CHAIR_REL["seatLine"]
        chair_poly = [(cx0, cy0), (cx1, cy0), (cx1, cy0 + 30), (cx1 - 3, cy1),
                      (cx0 + 20, cy1), (cx0 + 12, cy0 + 38), (cx0, cy0 + 30)]
        ib = np.zeros((H, W), np.uint8)
        ib[y0:y1, x0:x1] = 255
        wallcreams = (((R > 238) & (G > 180) & (G < 232) & (B > 70) & (B < 152) & (G > B + 40))).astype(np.uint8) * 255
        fg = cv2.bitwise_and(cv2.bitwise_not(cv2.bitwise_or(green, wallcreams)), ib)
        fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        cm = poly_mask(chair_poly)
        chair = cv2.bitwise_and(fg, cm)
        ygrid = np.arange(H)[:, None]
        back = np.where(ygrid < seat_line, chair, 0).astype(np.uint8)
        seatp = np.where(ygrid >= seat_line, chair, 0).astype(np.uint8)
        desk = cv2.bitwise_and(fg, cv2.bitwise_not(cm))
        inst = tile_of(seat_px)
        anchor = seat_px
        b_crop = bounds_from_crop(crop, inst)
        # 콜라이더: 책상 상판(화면 타일) + 높이 보정(28px) — A1 기준 상대 오프셋을 각 bbox 폭에 맞춰 스케일
        desk_h_px = 28.0
        corners = [tile_from_v1(x0 + dx * w / 97.0, y0 + dy + desk_h_px) for dx, dy in
                   [(0, 29), (28, 16), (82, 43), (53, 55)]]
        dus = [c[0] for c in corners]
        dvs = [c[1] for c in corners]
        col = {
            "x": round(min(dus) - inst[0], 2), "y": round(min(dvs) - inst[1], 2),
            "w": round(max(dus) - min(dus), 2), "d": round(max(dvs) - min(dvs), 2),
        }
        chair_col = {"x": round(-0.32, 2), "y": round(-0.32, 2), "w": 0.64, "d": 0.64}
        mon_px = (x0 + 30, y0 + 26)   # emissive centre (monitor) approx
        mon_f = v1_to_final_xy(*mon_px)
        fx0, fy0 = v1_to_final_xy(x0, y0)
        emis = {"cx": round(mon_f[0] - fx0, 1), "cy": round(mon_f[1] - fy0 + 8, 1), "radiusPx": 34}
        parts = [
            PB.add(def_id, "chair-back", crop, back, anchor, inst, role="chair", localOrder=10, bounds=b_crop),
            PB.add(def_id, "chair-seat", crop, seatp, anchor, inst, role="chair", localOrder=22, bounds=b_crop),
            PB.add(def_id, "desk", crop, desk, anchor, inst, role="desk", localOrder=30, bounds=b_crop, emissive=emis,
                   note="책상 상판+모니터(합성)."),
        ]
        slots = [{
            "id": "seat_1", "groundLocal": {"x": 0, "y": 0}, "seatHeightPx": 27.5 / K,
            "pxOffset": {"x": 0, "y": 0}, "entryLocal": {"x": 0, "y": -1.4}, "facing": "SW", "capacity": 1,
        }]
        defs.append({
            "id": def_id, "name": f"AI 업무 데스크 {def_id[-1]}",
            "variants": {"SW": {
                "footprint": {"w": 1.9, "d": 1.0},
                "colliders": [col, chair_col],
                "noShadow": True,
                "parts": parts,
                "slots": slots,
                "order": ["chair-back", "actor:seat_1", "chair-seat", "desk"],
                "ao": {"note": "접지 그림자는 배경 그림에 포함(noShadow).", "legs": [], "bodyPool": False},
            }},
        })
        instances.append({"id": f"ai_desk_{def_id[-1]}", "defId": def_id, "x": inst[0], "y": inst[1],
                          "facing": "SW", "rotation": 0, "zone": "ai"})
        seats_meta.append({"seat": f"ai_desk_{def_id[-1]}:seat_1", "defId": def_id, "x": inst[0], "y": inst[1],
                           "anchorPx": list(anchor)})

    # ---------------- CEO desks
    for def_id, crop, seat_px, chair_rel, seat_line_off in CEO_DESKS:
        x0, y0, x1, y1 = crop
        ib = np.zeros((H, W), np.uint8)
        ib[y0:y1, x0:x1] = 255
        # fg: 어두운 나무(책상·모니터·다리) + 밝은 쿠션(의자)
        fg = (((G < 132) & (B < 75)) | ((B > 140) & (R > 240) & (G > 205))).astype(np.uint8) * 255
        fg = cv2.bitwise_and(fg, ib)
        fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        cpoly = [(x0 + px, y0 + py) for px, py in chair_rel]
        cm = poly_mask(cpoly)
        chair = cv2.bitwise_and(fg, cm)
        ygrid = np.arange(H)[:, None]
        sl = y0 + seat_line_off
        back = np.where(ygrid < sl, chair, 0).astype(np.uint8)
        seatp = np.where(ygrid >= sl, chair, 0).astype(np.uint8)
        desk = cv2.bitwise_and(fg, cv2.bitwise_not(cm))
        inst = tile_of(seat_px)
        b_crop = bounds_from_crop(crop, inst)
        # footprint from top-face px corners + height correction
        if def_id == "desk-ceo-1":
            top_pts = [(487, 213), (530, 197), (595, 222), (555, 240)]
            dh = 33.0
        else:
            top_pts = [(365, 283), (420, 258), (497, 295), (440, 313)]
            dh = 33.0
        corners = [tile_from_v1(px, py + dh) for px, py in top_pts]
        dus = [c[0] for c in corners]
        dvs = [c[1] for c in corners]
        col = {"x": round(min(dus) - inst[0], 2), "y": round(min(dvs) - inst[1], 2),
               "w": round(max(dus) - min(dus), 2), "d": round(max(dvs) - min(dvs), 2)}
        chair_col = {"x": -0.34, "y": -0.34, "w": 0.68, "d": 0.68}
        parts = [
            PB.add(def_id, "chair-back", crop, back, seat_px, inst, role="chair", localOrder=10, bounds=b_crop),
            PB.add(def_id, "chair-seat", crop, seatp, seat_px, inst, role="chair", localOrder=22, bounds=b_crop),
            PB.add(def_id, "desk", crop, desk, seat_px, inst, role="desk", localOrder=30, bounds=b_crop,
                   note="대표실 책상 상판+모니터."),
        ]
        slots = [{
            "id": "seat_1", "groundLocal": {"x": 0, "y": 0}, "seatHeightPx": 28.0 / K,
            "pxOffset": {"x": 0, "y": 0}, "entryLocal": {"x": 0, "y": -1.4}, "facing": "SW", "capacity": 1,
        }]
        defs.append({
            "id": def_id, "name": f"대표실 데스크 {def_id[-1]}",
            "variants": {"SW": {
                "footprint": {"w": 2.1, "d": 1.4},
                "colliders": [col, chair_col],
                "noShadow": True,
                "parts": parts,
                "slots": slots,
                "order": ["chair-back", "actor:seat_1", "chair-seat", "desk"],
                "ao": {"legs": [], "bodyPool": False},
            }},
        })
        instances.append({"id": f"ceo_desk_{def_id[-1]}", "defId": def_id, "x": inst[0], "y": inst[1],
                          "facing": "SW", "rotation": 0, "zone": "boss"})
        seats_meta.append({"seat": f"ceo_desk_{def_id[-1]}:seat_1", "defId": def_id, "x": inst[0], "y": inst[1]})

    # ---------------- collab table (6 seats)
    inst_t = tile_of(COLLAB_ANCHOR)
    far_polys = [v[1] for v in COLLAB_CHAIRS_FAR.values()]
    near_polys = [v[1] for v in COLLAB_CHAIRS_NEAR.values()]
    far_mask = polys_mask(far_polys)
    near_mask = polys_mask(near_polys)
    table_mask = poly_mask(COLLAB_TABLE_POLY)
    all_bbox = bbox_of_mask(far_mask | near_mask | table_mask, 2)
    # 자르기: 파츠별 crop = 자기 마스크 bbox
    cf = bbox_of_mask(far_mask, 2)
    cn = bbox_of_mask(near_mask, 2)
    ct = bbox_of_mask(table_mask, 2)
    t_inst = inst_t
    parts_t = [
        PB.add("collab-table", "chairs-far", cf, _cropmask(far_mask, cf),
               COLLAB_ANCHOR, t_inst, role="chair", localOrder=8, bounds=bounds_from_crop(cf, t_inst),
               note="원거리 의자 3개(테이블 뒤)."),
        PB.add("collab-table", "table", ct, _cropmask(table_mask, ct), COLLAB_ANCHOR, t_inst, role="desk", localOrder=30,
               bounds=bounds_from_crop(ct, t_inst), note="6인 타원형 단체 테이블."),
        PB.add("collab-table", "chairs-near", cn, _cropmask(near_mask, cn), COLLAB_ANCHOR, t_inst, role="chair",
               localOrder=50, bounds=bounds_from_crop(cn, t_inst), note="근거리 의자 3개(테이블 앞)."),
    ]
    slots_t = []
    order_t = ["chairs-far"]
    for sid, (crop, poly, spx) in COLLAB_CHAIRS_FAR.items():
        loc = r2((tile_from_v1(*spx)[0] - t_inst[0], tile_from_v1(*spx)[1] - t_inst[1]))
        slots_t.append({"id": sid, "groundLocal": {"x": loc[0], "y": loc[1]}, "seatHeightPx": 27.5 / K,
                        "pxOffset": {"x": 0, "y": 0}, "entryLocal": {"x": loc[0], "y": loc[1] - 1.3},
                        "facing": "SW", "capacity": 1})
        order_t.append("actor:" + sid)
        seats_meta.append({"seat": "collab_table:" + sid, "defId": "collab-table",
                           "x": tile_from_v1(*spx)[0], "y": tile_from_v1(*spx)[1]})
    order_t.append("table")
    for sid, (crop, poly, spx) in COLLAB_CHAIRS_NEAR.items():
        loc = r2((tile_from_v1(*spx)[0] - t_inst[0], tile_from_v1(*spx)[1] - t_inst[1]))
        slots_t.append({"id": sid, "groundLocal": {"x": loc[0], "y": loc[1]}, "seatHeightPx": 27.5 / K,
                        "pxOffset": {"x": 0, "y": 0}, "entryLocal": {"x": loc[0] + 0.2, "y": loc[1] + 1.3},
                        "facing": "SW", "capacity": 1})
        order_t.append("actor:" + sid)
        seats_meta.append({"seat": "collab_table:" + sid, "defId": "collab-table",
                           "x": tile_from_v1(*spx)[0], "y": tile_from_v1(*spx)[1]})
    order_t.append("chairs-near")
    # table collider (ground footprint) : 테이블 상판 화면 타일 + 높이 보정(50px)
    tt = [(556, 392), (625, 350), (704, 400), (630, 452)]
    tc = [tile_from_v1(px, py + 48) for px, py in tt]
    tus = [c[0] for c in tc]
    tvs = [c[1] for c in tc]
    tcol = {"x": round(min(tus) - t_inst[0], 2), "y": round(min(tvs) - t_inst[1], 2),
            "w": round(max(tus) - min(tus), 2), "d": round(max(tvs) - min(tvs), 2)}
    defs.append({
        "id": "collab-table", "name": "6인 타원형 단체 테이블",
        "variants": {"SW": {
            "footprint": {"w": 3.4, "d": 2.2},
            "colliders": [tcol],
            "noShadow": True,
            "parts": parts_t,
            "slots": slots_t,
            "order": order_t,
            "ao": {"legs": [], "bodyPool": False},
        }},
    })
    instances.append({"id": "collab_table", "defId": "collab-table", "x": t_inst[0], "y": t_inst[1],
                      "facing": "SW", "rotation": 0, "zone": "ai"})

    # ---------------- pantry bar + stools
    bar_mask = poly_mask(BAR_POLY)
    bb = bbox_of_mask(bar_mask, 2)
    PB.add("pantry-bar", "bar", bb, _cropmask(bar_mask, bb), BAR_ANCHOR, tile_of(BAR_ANCHOR), role="desk", localOrder=24,
           bounds=bounds_from_crop(bb, tile_of(BAR_ANCHOR)), note="탕비실 바테이블(꽃병 포함).")
    # 바테이블 접지 footprint: 상판 네 모서리(px) + 높이 45px
    bcorn = [tile_from_v1(px, py + 45) for px, py in [(160, 480), (230, 462), (310, 480), (240, 498)]]
    bus = [c[0] for c in bcorn]; bvs = [c[1] for c in bcorn]
    bar_inst = tile_of(BAR_ANCHOR)
    bcol = {"x": round(min(bus) - bar_inst[0], 2), "y": round(min(bvs) - bar_inst[1], 2),
            "w": round(max(bus) - min(bus), 2), "d": round(max(bvs) - min(bvs), 2)}
    defs.append({
        "id": "pantry-bar", "name": "탕비실 바테이블",
        "variants": {"SW": {
            "footprint": {"w": 2.4, "d": 0.9}, "colliders": [bcol], "noShadow": True,
            "parts": [PB.parts["pantry-bar"]["bar"]], "slots": [], "order": ["bar"],
            "ao": {"legs": [], "bodyPool": False},
        }},
    })
    instances.append({"id": "pantry_bar", "defId": "pantry-bar", "x": bar_inst[0], "y": bar_inst[1],
                      "facing": "SW", "rotation": 0, "zone": "pantry"})

    for def_id, crop, spx in STOOLS:
        x0, y0, x1, y1 = crop
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        m = np.zeros((H, W), np.uint8)
        cv2.ellipse(m, (int(cx), int(y0 + 18)), (int((x1 - x0) / 2), 14), 0, 0, 360, 255, -1)
        m2 = np.zeros((H, W), np.uint8)
        cv2.rectangle(m2, (int(cx - (x1 - x0) * 0.22), int(y0 + 16)), (int(cx + (x1 - x0) * 0.22), y1 - 2), 255, -1)
        sm = np.maximum(m, m2)
        inst = tile_of(spx)
        PB.add(def_id, "stool", bbox_of_mask(sm, 2), _cropmask(sm, bbox_of_mask(sm, 2)), spx, inst, role="chair", localOrder=12,
               bounds=bounds_from_crop(crop, inst), note="탕비실 스툴.")
        defs.append({
            "id": def_id, "name": "탕비실 스툴",
            "variants": {"SW": {
                "footprint": {"w": 0.8, "d": 0.8},
                "colliders": [{"x": -0.3, "y": -0.3, "w": 0.6, "d": 0.6}], "noShadow": True,
                "parts": [PB.parts[def_id]["stool"]],
                "slots": [{"id": "seat_1", "groundLocal": {"x": 0, "y": 0}, "seatHeightPx": 20.0 / K,
                           "pxOffset": {"x": 0, "y": 0}, "entryLocal": {"x": 0, "y": 1.3},
                           "facing": "SW", "capacity": 1}],
                "order": ["stool", "actor:seat_1"],
                "ao": {"legs": [], "bodyPool": False},
            }},
        })
        iid = def_id.replace("pantry-stool-", "pantry_stool_")
        instances.append({"id": iid, "defId": def_id, "x": inst[0], "y": inst[1],
                          "facing": "SW", "rotation": 0, "zone": "pantry"})
        seats_meta.append({"seat": iid + ":seat_1", "defId": def_id, "x": inst[0], "y": inst[1]})

    # ---------------- garden benches
    for def_id, crop, spx in BENCHES:
        x0, y0, x1, y1 = crop
        ib = np.zeros((H, W), np.uint8)
        ib[y0:y1, x0:x1] = 255
        wood = ((R > 185) & (G > 85) & (G < 205) & (B < 120) & (R - G > 35)).astype(np.uint8) * 255
        bm = cv2.bitwise_and(wood, ib)
        bm = cv2.morphologyEx(bm, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
        bm = cv2.morphologyEx(bm, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        inst = tile_of(spx)
        PB.add(def_id, "bench", bbox_of_mask(bm, 2), _cropmask(bm, bbox_of_mask(bm, 2)), spx, inst, role="chair", localOrder=14,
               bounds=bounds_from_crop(crop, inst), note="정원 벤치.")
        defs.append({
            "id": def_id, "name": "정원 벤치",
            "variants": {"SW": {
                "footprint": {"w": 1.7, "d": 0.8},
                "colliders": [{"x": -0.95, "y": -0.35, "w": 1.9, "d": 0.7}], "noShadow": True,
                "parts": [PB.parts[def_id]["bench"]],
                "slots": [{"id": "seat_1", "groundLocal": {"x": 0, "y": 0}, "seatHeightPx": 22.0 / K,
                           "pxOffset": {"x": 0, "y": 0}, "entryLocal": {"x": 0, "y": 1.3},
                           "facing": "SW", "capacity": 1}],
                "order": ["bench", "actor:seat_1"],
                "ao": {"legs": [], "bodyPool": False},
            }},
        })
        iid = def_id.replace("garden-bench-", "garden_bench_")
        instances.append({"id": iid, "defId": def_id, "x": inst[0], "y": inst[1],
                          "facing": "SW", "rotation": 0, "zone": "garden"})
        seats_meta.append({"seat": iid + ":seat_1", "defId": def_id, "x": inst[0], "y": inst[1]})

    # ---------------- wall occluder strips (벽 상단 가림부) + doors
    wallish = ((R > 232) & (G > 165) & (B > 55) & (B < 175) & (G > B + 38)).astype(np.uint8) * 255
    wallish = cv2.morphologyEx(wallish, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    # 앞벽 밴드: 가로 조각으로 분할
    fw = cv2.bitwise_and(wallish, poly_mask(FRONT_WALL_BAND))
    # 문 영역(입구 아치·AI문)은 별도 파츠로
    entrance_poly = [(442, 596), (440, 540), (452, 512), (470, 494), (505, 486), (540, 494), (558, 512),
                     (568, 540), (568, 600), (442, 600)]
    entrance_mask = poly_mask(entrance_poly)
    door_ai_poly = [(472, 520), (476, 468), (486, 442), (501, 428), (518, 432), (530, 450), (534, 474),
                    (536, 520)]
    door_ai_mask = poly_mask(door_ai_poly)
    fw = cv2.bitwise_and(fw, cv2.bitwise_not(entrance_mask))

    def add_strip_def(def_id, name, mask, x_segments, y_band=None, order_local=60):
        """가로 x 구간으로 벽 마스크를 잘라 조각 def 여러 개를 만든다."""
        out = []
        for i, (xa, xb) in enumerate(x_segments):
            sub = np.zeros((H, W), np.uint8)
            sub[:, xa:xb] = mask[:, xa:xb]
            ys, xs = np.where(sub > 16)
            if len(xs) < 120:
                continue
            crop = (max(0, int(xs.min()) - 1), max(0, int(ys.min()) - 1),
                    min(W, int(xs.max()) + 2), min(H, int(ys.max()) + 2))
            ax = float(xs.mean()); ay = float(ys.max())
            did = f"{def_id}-{i + 1}"
            inst = r2(tile_from_v1(ax, ay))
            PB.add(did, "wall", crop, _cropmask(sub, crop), (ax, ay), inst, role="wall", localOrder=order_local,
                   bounds=bounds_from_crop(crop, inst), note=name)
            defs.append({
                "id": did, "name": f"{name} {i + 1}",
                "variants": {"SW": {
                    "footprint": {"w": 1.0, "d": 0.4}, "colliders": [], "noShadow": True,
                    "wallOccluder": True, "noCollider": True,
                    "parts": [PB.parts[did]["wall"]],
                    "slots": [], "order": ["wall"],
                    "ao": {"legs": [], "bodyPool": False},
                }},
            })
            instances.append({"id": did.replace("-", "_"), "defId": did, "x": inst[0], "y": inst[1],
                              "facing": "SW", "rotation": 0, "zone": "wall"})
            out.append(did)
        return out

    # 벽 bounds: 전역(월드 0..18)으로 두면 AABB 규칙에서 모호(ambiguous)가 되어
    # groundScreenY(벽 바닥선) 순으로 정렬된다 — 벽 뒤 캐릭터는 벽에 가려지고 앞 캐릭터는 앞에 그려진다.
    def widen_bounds(def_id):
        inst = next(i for i in instances if i["defId"] == def_id)
        ix, iy = inst["x"], inst["y"]
        for d in defs:
            if d["id"] == def_id:
                for p in d["variants"]["SW"]["parts"]:
                    p["bounds"] = {"minX": round(-ix, 2), "maxX": round(18 - ix, 2),
                                   "minY": round(-iy, 2), "maxY": round(18 - iy, 2),
                                   "minZ": 0, "maxZ": 2}

    # 폭 60px 안팎 조각
    fw_segs = [(x, min(1088, x + 64)) for x in range(280, 1088, 64)]
    fw_ids = add_strip_def("wall-front", "앞벽 가림부", fw, fw_segs)
    iw = cv2.bitwise_and(wallish, poly_mask(INNER_WALL_BAND))
    iw = cv2.bitwise_and(iw, cv2.bitwise_not(entrance_mask))
    iw = cv2.bitwise_and(iw, cv2.bitwise_not(door_ai_mask))
    iw_segs = [(x, min(585, x + 56)) for x in range(282, 585, 56)]
    iw_ids = add_strip_def("wall-inner", "내부 벽 가림부", iw, iw_segs)
    for wid in fw_ids + iw_ids:
        widen_bounds(wid)

    # 문 파츠
    for did, name, poly, m, inst_px, order_local in [
        ("door-entrance", "현관 아치문", entrance_poly, entrance_mask, (505, 545), 66),
        ("door-ai", "복도·AI 아치문", door_ai_poly, door_ai_mask, (503, 476), 66),
    ]:
        crop = bbox_of_mask(m, 2)
        inst = r2(tile_from_v1(*inst_px))
        PB.add(did, "door", crop, _cropmask(m, crop), inst_px, inst, role="door", localOrder=order_local,
               bounds=bounds_from_crop(crop, inst), note=name)
        defs.append({
            "id": did, "name": name,
            "variants": {"SW": {
                "footprint": {"w": 1.0, "d": 0.5}, "colliders": [], "noShadow": True, "wallOccluder": True,
                "noCollider": True,
                "parts": [PB.parts[did]["door"]], "slots": [], "order": ["door"],
                "ao": {"legs": [], "bodyPool": False},
            }},
        })
        instances.append({"id": did.replace("-", "_"), "defId": did, "x": inst[0], "y": inst[1],
                          "facing": "SW", "rotation": 0, "zone": "door"})
        widen_bounds(did)

    # ================================================================ walkable polygons (final tile coords)
    def fp(p):  # v1 px polygon → final tile polygon
        return [list(r2(tile_from_v1(x, y))) for x, y in p]

    def ft(p):  # already tile polygon (final tile coords)
        return [[round(float(u), 2), round(float(v), 2)] for u, v in p]

    walk_polys = {
        "boss": ft([(0.95, 1.35), (3.5, 1.35), (3.5, 8.5), (5.5, 8.5), (5.5, 10.95), (0.95, 11.1)]),
        "arch_boss": ft([(4.8, 10.8), (5.9, 10.8), (5.9, 12.0), (4.8, 12.0)]),
        "pantry": ft([(1.15, 12.45), (5.2, 12.45), (5.2, 17.35), (1.15, 17.35)]),
        "corridor": ft([(4.95, 11.7), (8.85, 11.7), (8.85, 13.25), (10.2, 13.25), (10.2, 14.25),
                        (7.45, 15.15), (4.95, 15.15)]),
        "ai": ft([(5.85, 0.95), (17.25, 0.95), (17.25, 4.6), (17.95, 5.1), (17.95, 5.25), (10.64, 12.56),
                  (10.5, 12.42), (9.0, 10.92), (5.85, 7.77)]),
        "garden": ft([(10.6, 15.7), (17.7, 8.55), (17.75, 16.6), (16.6, 17.75), (11.3, 17.75), (10.35, 16.3)]),
        # 문 통과 띠
        "door_ai": ft([(7.45, 10.8), (9.4, 10.8), (9.4, 11.55), (8.9, 11.9), (7.45, 11.9)]),
        "door_entrance": ft([(10.0, 13.3), (10.85, 13.3), (10.85, 16.4), (10.0, 16.4)]),
    }

    # ================================================================ zones, seats, spawns
    zones = [
        {"id": "boss", "label": "대표실", "color": "#B98A4E", "labelAt": {"x": 2.0, "y": 5.3}},
        {"id": "pantry", "label": "탕비실", "color": "#7AA05B", "labelAt": {"x": 3.0, "y": 16.0}},
        {"id": "corridor", "label": "중앙 복도", "color": "#C9A25E", "labelAt": {"x": 7.4, "y": 13.2}},
        {"id": "ai", "label": "AI 사무실", "color": "#5B8AA6", "labelAt": {"x": 12.2, "y": 7.2}},
        {"id": "garden", "label": "정원", "color": "#6FAF5F", "labelAt": {"x": 13.5, "y": 16.3}},
    ]

    assignments = {
        "boss": "ceo_desk_1:seat_1",
        "wife": "ceo_desk_2:seat_1",
        "pickle": "ai_desk_1:seat_1",
        "gpt": "ai_desk_2:seat_1",
        "gemini": "ai_desk_3:seat_1",
        "claude": "ai_desk_4:seat_1",
        "grok": "ai_desk_5:seat_1",
        "muse": "ai_desk_6:seat_1",
    }
    # 회의/협업(6인 단체 테이블) 좌석 연결
    meeting = {
        "table": "collab_table",
        "seats": ["collab_table:seat_tl", "collab_table:seat_tr", "collab_table:seat_l",
                  "collab_table:seat_r", "collab_table:seat_bl", "collab_table:seat_br"],
        "assignments": {
            "pickle": "collab_table:seat_tl", "gpt": "collab_table:seat_tr", "gemini": "collab_table:seat_l",
            "claude": "collab_table:seat_r", "grok": "collab_table:seat_bl", "muse": "collab_table:seat_br",
        },
    }

    # spawns (actorId -> 자유 타일)
    spawns = [
        {"actorId": "boss", "x": 1.3, "y": 5.6},
        {"actorId": "wife", "x": 1.3, "y": 8.7},
        {"actorId": "pickle", "x": 9.6, "y": 2.9},
        {"actorId": "gpt", "x": 12.2, "y": 3.0},
        {"actorId": "gemini", "x": 14.9, "y": 2.9},
        {"actorId": "claude", "x": 12.5, "y": 5.6},
        {"actorId": "grok", "x": 15.2, "y": 5.3},
        {"actorId": "muse", "x": 17.0, "y": 3.4},
    ]

    # ---------------------------------------------------------------- auto entry / spawn snapping
    def _pip(p, poly):
        inside = False
        n = len(poly)
        j = n - 1
        for i in range(n):
            xi, yi = poly[i]; xj, yj = poly[j]
            if ((yi > p[1]) != (yj > p[1])) and (p[0] < (xj - xi) * (p[1] - yi) / (yj - yi) + xi):
                inside = not inside
            j = i
        return inside

    RAD = 0.30 + 0.14
    all_cols = []
    for inst in instances:
        de = next(d for d in defs if d["id"] == inst["defId"])
        ve = de["variants"]["SW"]
        if ve.get("noCollider"):
            continue
        cl = ve.get("colliders") or [{"x": 0, "y": 0, "w": ve["footprint"]["w"], "d": ve["footprint"]["d"]}]
        for c in cl:
            all_cols.append((inst["x"] + c["x"], inst["y"] + c["y"], inst["x"] + c["x"] + c["w"], inst["y"] + c["y"] + c["d"]))
    poly_list = list(walk_polys.values())

    def cell_free(cx, cy):
        u = (cx + 0.5) * 0.5; vv = (cy + 0.5) * 0.5
        if not (0 <= u <= 18 and 0 <= vv <= 18):
            return False
        if not any(_pip((u, vv), p) for p in poly_list):
            return False
        for (x0, y0, x1, y1) in all_cols:
            if x0 - RAD < u < x1 + RAD and y0 - RAD < vv < y1 + RAD:
                return False
        return True

    def nearest_free(u, vv, max_ring=14):
        cx = int(min(35, max(0, math.floor(u / 0.5)))); cy = int(min(35, max(0, math.floor(vv / 0.5))))
        best = None
        for ring in range(0, max_ring + 1):
            for dy in range(-ring, ring + 1):
                for dx in range(-ring, ring + 1):
                    if max(abs(dx), abs(dy)) != ring:
                        continue
                    nx, ny = cx + dx, cy + dy
                    if 0 <= nx < 36 and 0 <= ny < 36 and cell_free(nx, ny):
                        cu, cv = (nx + 0.5) * 0.5, (ny + 0.5) * 0.5
                        d = math.hypot(cu - u, cv - vv)
                        if best is None or d < best[0]:
                            best = (d, cu, cv)
            if best is not None and ring >= 1:
                break
        return None if best is None else (best[1], best[2])

    # 4-이웃 연결 요소 중 가장 큰 요소(모든 구역이 이어진 본체) 안에서만 진입점을 고른다
    from collections import deque
    free_cells = [[cell_free(cx, cy) for cx in range(36)] for cy in range(36)]
    comp_id = [[-1] * 36 for _ in range(36)]
    best_comp = []
    cid = 0
    for cy0 in range(36):
        for cx0 in range(36):
            if not free_cells[cy0][cx0] or comp_id[cy0][cx0] >= 0:
                continue
            q = deque([(cx0, cy0)]); comp_id[cy0][cx0] = cid; cells = []
            while q:
                cx, cy = q.popleft(); cells.append((cx, cy))
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = cx + dx, cy + dy
                    if 0 <= nx < 36 and 0 <= ny < 36 and free_cells[ny][nx] and comp_id[ny][nx] < 0:
                        comp_id[ny][nx] = cid; q.append((nx, ny))
            if len(cells) > len(best_comp):
                best_comp = cells
            cid += 1
    hub_id = comp_id[best_comp[0][1]][best_comp[0][0]] if best_comp else -1
    hub_cells = best_comp
    print("free cells", sum(sum(1 for x in row if x) for row in free_cells), "largest component", len(hub_cells), "components", cid)

    entry_report = []
    used_entries = set()
    for de in defs:
        ve = de["variants"]["SW"]
        if not ve.get("slots"):
            continue
        inst = next(i for i in instances if i["defId"] == de["id"])
        for slot in ve["slots"]:
            su = inst["x"] + slot["groundLocal"]["x"]; sv = inst["y"] + slot["groundLocal"]["y"]
            cand = sorted(hub_cells, key=lambda c: math.hypot((c[0] + 0.5) * 0.5 - su, (c[1] + 0.5) * 0.5 - sv))
            if not cand:
                entry_report.append((de["id"], slot["id"], None)); continue
            c0 = next((c for c in cand if c not in used_entries), cand[0])
            used_entries.add(c0)
            chosen = ((c0[0] + 0.5) * 0.5, (c0[1] + 0.5) * 0.5)
            slot["entryLocal"] = {"x": round(chosen[0] - inst["x"], 2), "y": round(chosen[1] - inst["y"], 2)}
            entry_report.append((de["id"], slot["id"], [chosen[0], chosen[1]]))

    # spawn snap: 스폰도 자유 셀 중심으로
    new_spawns = []
    for sp in spawns:
        c0 = sorted(hub_cells, key=lambda c: math.hypot((c[0] + 0.5) * 0.5 - sp["x"], (c[1] + 0.5) * 0.5 - sp["y"]))[0]
        new_spawns.append({"actorId": sp["actorId"], "x": (c0[0] + 0.5) * 0.5, "y": (c0[1] + 0.5) * 0.5})
    spawns = new_spawns

    map_doc = {
        "schemaVersion": 1,
        "mapVersion": "v9-p2c-001",
        "projection": {"tileW": 64, "tileH": 32, "originX": 600, "originY": 154,
                       "heightPxPerUnit": 96, "cols": 18, "rows": 18, "measured": True},
        "room": {"src": "assets/v9/room-base.png", "width": 1200, "height": 800,
                 "floorCorners": [[24, 442], [600, 154], [1176, 442], [600, 730]]},
        "zones": zones,
        "fixedStructures": [],
        "walkable": {
            "polygon": walk_polys["ai"],     # 하위호환(기존 단일 polygon 키)
            "polygons": walk_polys,
        },
        "furniture": instances,
        "assignments": assignments,
        "meeting": meeting,
        "spawns": spawns,
        "weatherAreas": [{
            "id": "windows3",
            "note": "아치 창 3개(대표실 1 + AI 사무실 위-오른쪽 2). 마스크는 1200x800 전면 캔버스.",
            "polygon": [[0, 0], [1200, 0], [1200, 800], [0, 800]],
            "mask": {"src": "assets/v9/window-glass-mask.png", "x": 0, "y": 0, "w": 1200, "h": 800},
            "windows": win_boxes,
            "glassPixels": int(sum(per.values())),
        }],
    }

    catalog = {"schemaVersion": 1, "catalogVersion": "v9-catalog-003", "defs": defs}
    with open(os.path.join(V91, "map.json"), "w", encoding="utf-8") as f:
        json.dump(map_doc, f, ensure_ascii=False, indent=1)
    with open(os.path.join(V91, "furniture-catalog.json"), "w", encoding="utf-8") as f:
        json.dump(catalog, f, ensure_ascii=False, indent=1)

    # actors.json: 스케일 조정(새 배경 가구 크기에 맞춤)
    ap = os.path.join(V91, "actors.json")
    actors = json.load(open(ap, encoding="utf-8"))
    for a in actors["actors"]:
        a["scale"] = 0.34
    actors["actorsVersion"] = "v9-actors-003"
    with open(ap, "w", encoding="utf-8") as f:
        json.dump(actors, f, ensure_ascii=False, indent=1)

    # geometry report
    with open(os.path.join(ROOT, "docs/room-geometry.json"), "w", encoding="utf-8") as f:
        json.dump({
            "generatedFrom": "tools/make_room_v91.py",
            "source": os.path.basename(SRC),
            "sourceSize": [1536, 1024],
            "method": "homography(실측 바닥·벽 축 → 2:1 격자) + 중앙 1/1.06 축소",
            "homographySourceToV1": H_OPT.tolist(),
            "scaleAbout600_400": 1.0 / K,
            "output": "assets/v9/room-base.png", "outputSize": [1200, 800],
            "axisSlopesV1": {"aiLeftBackWall": -0.507, "aiRightBackWall": 0.507, "ceoBackLeftWall": -0.449},
            "note": "v1 좌표에서 AI 사무실 좌·우 뒷벽 바닥선 기울기 ±0.50 확인. 최종 room-base.png 는 균일 축소라 기울기 유지.",
            "seats": seats_meta,
        }, f, ensure_ascii=False, indent=2)

    print("defs", len(defs), "instances", len(instances), "seats", len(seats_meta))
    print("window px", int(sum(per.values())), per)
    print("walk polys", list(walk_polys.keys()))


def _cropmask(mask, crop):
    x0, y0, x1, y1 = crop
    out = np.zeros_like(mask)
    out[y0:y1, x0:x1] = mask[y0:y1, x0:x1]
    return out


if __name__ == "__main__":
    main()

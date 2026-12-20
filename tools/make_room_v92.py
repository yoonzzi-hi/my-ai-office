#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — Phase 2-C(3): 1차 생성본(정밀한 디메트릭 오피스 정원 디오라마.png) 기반
2:1 정합 · 20x20 격자 확장 · 창유리 마스크(아치 창 3개) · 가구 파츠 분리 · 4구역 맵 데이터 생성 (v9.3 = v9-p2c-003).

원본의 등각 축 기울기(AI 사무실 좌·우 뒷벽 −0.5857 / +0.5830)를 2:1 목표 ±0.500 으로 맞추는
아핀 호모그래피 H_OPT 로 v1(1200x800)을 만들고, 중앙(600,400) 기준 S(=1.0833) 배율 + (TX,TY) 이동으로
final(1200x800)을 만든다. v9.2 의 1/1.06 축소(18x18) 대신 20x20 격자에 꽉 차게 키워
건물 실루엣 971x542(v1) → 1052x586(final), 캔버스 중앙 정렬. 원점은 (600,154) → (600,174).
모든 실측 박스는 v1 px 로 적고, 스크립트가 final px / 타일 좌표로 변환한다.
"""
import json
import math
import os
import cv2
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = "/workspace/downloads/정밀한 디메트릭 오피스 정원 디오라마.png"
OUT = os.path.join(ROOT, "assets/v9")
FURN = os.path.join(OUT, "furniture")
V91 = os.path.join(ROOT, "data/v9")

W, H = 1200, 800
S = 1.0832791151594015        # v1 → final 확대 배율(중앙 (600,400) 기준) — 20x20 격자 fit
TX, TY = 5.416395575796969, 39.53968770331812   # 실루엣을 캔버스 중앙에 앉히는 이동(px)
CXY = (600.0, 400.0)
K_OLD = 1.06                  # v9.2(18x18) 시절 축소율 — 기존 실측 폴리곤·스폰·라벨의 기준

H_OPT = np.array([
    [0.661490810, 0.0, 87.6145533],
    [0.000764107635, 0.566005656, 75.9673347],
    [0.0, 0.0, 1.0],
], dtype=float)

A_SCALE3 = np.array([
    [S, 0, CXY[0] - CXY[0] * S + TX],
    [0, S, CXY[1] - CXY[1] * S + TY],
    [0, 0, 1],
], dtype=float)
A_SCALE = A_SCALE3[:2]

TILE_W, TILE_H = 64, 32
GRID_COLS, GRID_ROWS = 20, 20
ORIGIN_X, ORIGIN_Y = 600, 174
HEIGHT_PX = 96.0
# v1 이 만들어진 격자(18x18 시절)의 원점 — v1 px ↔ 옛 타일 좌표 변환에만 쓴다
OLD_ORIGIN_X, OLD_ORIGIN_Y = 600, 154


def v1_to_final_xy(x, y):
    return (CXY[0] + (x - CXY[0]) * S + TX, CXY[1] + (y - CXY[1]) * S + TY)


def v1_tile(x, y):
    """v1 px → v1(18x18 시절) 타일 좌표 — 내부 벽 마스크 등 v9.2 실측 조건용."""
    u = ((x - OLD_ORIGIN_X) / (TILE_W / 2.0) + (y - OLD_ORIGIN_Y) / (TILE_H / 2.0)) / 2.0
    v = ((y - OLD_ORIGIN_Y) / (TILE_H / 2.0) - (x - OLD_ORIGIN_X) / (TILE_W / 2.0)) / 2.0
    return u, v


def tile_of_final_px(x, y):
    """final px → 새 20x20 타일 좌표(원점 ORIGIN_X, ORIGIN_Y)."""
    u = ((x - ORIGIN_X) / (TILE_W / 2.0) + (y - ORIGIN_Y) / (TILE_H / 2.0)) / 2.0
    v = ((y - ORIGIN_Y) / (TILE_H / 2.0) - (x - ORIGIN_X) / (TILE_W / 2.0)) / 2.0
    return u, v


def tile_from_v1(x, y):
    fx, fy = v1_to_final_xy(x, y)
    return tile_of_final_px(fx, fy)


def oldtile_to_v1(u, v):
    """v9.2(18x18) 최종 타일 좌표 → v1 px — 기존 실측 폴리곤·스폰·라벨을 새 격자로 옮길 때."""
    x = OLD_ORIGIN_X + (u - v) * TILE_W / 2.0
    y = OLD_ORIGIN_Y + (u + v) * TILE_H / 2.0
    return (CXY[0] + (x - CXY[0]) * K_OLD, CXY[1] + (y - CXY[1]) * K_OLD)


def oldtile_to_tile(u, v):
    return tile_from_v1(*oldtile_to_v1(u, v))


def to_screen(u, v):
    return ORIGIN_X + (u - v) * TILE_W / 2.0, ORIGIN_Y + (u + v) * TILE_H / 2.0


def r2(t):
    return (round(float(t[0]), 2), round(float(t[1]), 2))


# ---------------------------------------------------------------- windows
# (2026-12-20) 밤 창유리 마스크 재구축 — 색 임계값 대신 '유리판 기하'로 생성.
# 이전 build_window_mask() 는 잎·하늘 색 검출 + 세로 닫기(9x45) + 폴리곤 침식으로 마스크를
# 만들어, 아치 창틀 위 베이지 벽면과 창틀 안쪽까지 밤 틴트가 삐져나와 그래픽이 깨져 보였다.
# 이제 최종 캔버스(1200x800) px 실측값으로 유리판 4개(2열 x 2행)만 정확히 채운다.
#   v = y - s*x   벽면 가로줄 좌표 (s = 창이 놓인 벽의 기울기; 왼쪽 벽 -, 오른쪽 벽 +)
#   cols          좌·우 열의 x 범위 (가운데 세로 창살 기둥은 제외)
#   upper/lower   위칸·아래칸의 v 범위 (가운데 가로 창살 레일은 제외)
#   rx, rv        위칸 바깥 위 모서리의 아치 라운딩(타원 rx x rv)
# 알파는 픽셀당 4x4 슈퍼샘플링으로 1px 이하 소프트 페더 — 창틀·벽면 알파 0 보장.
WINDOW_PANES = [
    {"id": "ceo", "s": -0.465, "cols": [(352.0, 390.0), (396.3, 432.0)],
     "upper": (398.3, 415.9), "lower": (418.3, 435.8), "rx": 8.0, "rv": 9.0},
    {"id": "ai1", "s": 0.5, "cols": [(832.0, 864.0), (870.4, 902.0)],
     "upper": (-176.25, -160.25), "lower": (-154.25, -134.25), "rx": 9.0, "rv": 10.0},
    {"id": "ai2", "s": 0.5, "cols": [(981.0, 1015.2), (1022.2, 1056.3)],
     "upper": (-176.25, -160.25), "lower": (-154.25, -135.25), "rx": 9.0, "rv": 10.0},
]
WINDOW_SS = 4  # 슈퍼샘플링 배율(축당)


def _window_pane_alpha(win, x0, y0, x1, y1):
    """창 하나의 유리판 알파(0..1) — 정수 박스 [x0,x1)x[y0,y1) 안에서만 계산."""
    s = win["s"]
    offs = (np.arange(WINDOW_SS) + 0.5) / WINDOW_SS
    ys = np.arange(y0, y1)[:, None] + offs[None, :]
    xs = np.arange(x0, x1)[:, None] + offs[None, :]
    X = np.broadcast_to(xs[None, :, None, :], (len(ys), len(xs), WINDOW_SS, WINDOW_SS)).astype(np.float64)
    Y = np.broadcast_to(ys[:, None, :, None], (len(ys), len(xs), WINDOW_SS, WINDOW_SS)).astype(np.float64)
    V = Y - s * X
    m = np.zeros(X.shape, dtype=bool)
    rx, rv = win["rx"], win["rv"]
    for ci, (cx0, cx1) in enumerate(win["cols"]):
        inx = (X >= cx0) & (X <= cx1)
        v0, v1 = win["upper"]
        mu = inx & (V >= v0) & (V <= v1)
        if ci == 0:   # 왼쪽 위칸 → 바깥 위 모서리(위-왼쪽) 아치 라운딩
            cor = (X < cx0 + rx) & (V < v0 + rv)
            keep = (((X - (cx0 + rx)) / rx) ** 2 + ((V - (v0 + rv)) / rv) ** 2) <= 1.0
            mu = mu & (~cor | keep)
        else:         # 오른쪽 위칸 → 바깥 위 모서리(위-오른쪽) 아치 라운딩
            cor = (X > cx1 - rx) & (V < v0 + rv)
            keep = (((X - (cx1 - rx)) / rx) ** 2 + ((V - (v0 + rv)) / rv) ** 2) <= 1.0
            mu = mu & (~cor | keep)
        m |= mu
        v0, v1 = win["lower"]
        m |= inx & (V >= v0) & (V <= v1)
    return m.mean(axis=(2, 3)).astype(np.float32)


def build_window_mask():
    """최종 캔버스(1200x800) 유리판 마스크 알파(0..255, uint8)와 창별 박스/픽셀 수.

    반환: (wm_uint8, win_boxes, per) — 창별 bbox 는 비/눈 파티클 분포용.
    """
    acc = np.zeros((H, W), np.float32)
    for win in WINDOW_PANES:
        xs_all = [win["cols"][0][0], win["cols"][0][1], win["cols"][1][0], win["cols"][1][1]]
        bx0 = max(0, int(np.floor(min(xs_all))) - 2)
        bx1 = min(W, int(np.ceil(max(xs_all))) + 2)
        ys_all = []
        for vv in (win["upper"][0], win["lower"][1]):
            for xx in (bx0, bx1):
                ys_all.append(vv + win["s"] * xx)
        by0 = max(0, int(np.floor(min(ys_all))) - 2)
        by1 = min(H, int(np.ceil(max(ys_all))) + 2)
        a = _window_pane_alpha(win, bx0, by0, bx1, by1)
        acc[by0:by1, bx0:bx1] = np.maximum(acc[by0:by1, bx0:bx1], a)
    wm = np.clip(np.round(acc * 255.0), 0, 255).astype(np.uint8)
    win_boxes = []
    per = {}
    for win in WINDOW_PANES:
        xs_all = [win["cols"][0][0], win["cols"][0][1], win["cols"][1][0], win["cols"][1][1]]
        bx0 = max(0, int(np.floor(min(xs_all))) - 2)
        bx1 = min(W, int(np.ceil(max(xs_all))) + 2)
        ys_all = []
        for vv in (win["upper"][0], win["lower"][1]):
            for xx in (bx0, bx1):
                ys_all.append(vv + win["s"] * xx)
        by0 = max(0, int(np.floor(min(ys_all))) - 2)
        by1 = min(H, int(np.ceil(max(ys_all))) + 2)
        sub = wm[by0:by1, bx0:bx1]
        yy2, xx2 = np.where(sub > 16)
        win_boxes.append({"id": win["id"], "bbox": [int(xx2.min() + bx0), int(yy2.min() + by0),
                                                     int(xx2.max() - xx2.min() + 1), int(yy2.max() - yy2.min() + 1)]})
        per[win["id"]] = int((sub > 16).sum())
    return wm, win_boxes, per


def write_window_mask_assets(update_map=False):
    """assets/v9/window-glass-mask.png + docs/window-mask-measurements.json(+ map.json weatherAreas) 갱신."""
    wm, win_boxes, per = build_window_mask()
    wm_rgba = np.zeros((H, W, 4), np.uint8)
    wm_rgba[..., :3] = 255
    wm_rgba[..., 3] = wm
    Image.fromarray(wm_rgba, "RGBA").save(os.path.join(OUT, "window-glass-mask.png"), optimize=True)
    ys, xs = np.where(wm > 16)
    meas = {
        "generatedFrom": "tools/make_room_v92.py (build_window_mask — geometry panes, 2026-12-20)",
        "source": "assets/v9/room-base.png",
        "mask": {"path": "assets/v9/window-glass-mask.png", "x": 0, "y": 0, "w": W, "h": H, "size": [W, H]},
        "windows": [w["id"] for w in WINDOW_PANES],
        "perWindowPx": per,
        "glassPixels": int(sum(per.values())),
        "bbox": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())],
        "paneGeometry": [
            {"id": w["id"], "slope": w["s"], "cols": [list(c) for c in w["cols"]],
             "upperV": list(w["upper"]), "lowerV": list(w["lower"]), "archRadii": [w["rx"], w["rv"]]}
            for w in WINDOW_PANES
        ],
        "note": "아치 창 3개(대표실 1 + AI 사무실 위-오른쪽 2)의 유리판 4개(2열x2행)만 알파 255(가장자리 1px 페더). 창살·창틀·벽은 0. 밤 틴트·비/눈 파티클 공용.",
    }
    with open(os.path.join(ROOT, "docs/window-mask-measurements.json"), "w", encoding="utf-8") as f:
        json.dump(meas, f, ensure_ascii=False, indent=2)
    if update_map:
        mp = os.path.join(V91, "map.json")
        doc = json.load(open(mp, encoding="utf-8"))
        for area in doc.get("weatherAreas", []):
            if area.get("mask", {}).get("src") == "assets/v9/window-glass-mask.png":
                area["windows"] = win_boxes
                area["glassPixels"] = int(sum(per.values()))
        with open(mp, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=1)
        print("map.json weatherAreas windows/glassPixels updated")
    print("window mask px", int(sum(per.values())), per, "bbox", meas["bbox"])
    return win_boxes, per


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
            emissive=None, note=None, coversSlots=None, crop_add=None, crop_remove=None):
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
        # (2026-12-20) crop(final px) 좌표 픽셀 단위 보정 — 의자 팔걸이 훅을 의자 파츠로 / desk 파츠에서 제거
        if crop_add is not None:
            mask = cv2.bitwise_or(mask, crop_add)
        if crop_remove is not None:
            mask = cv2.bitwise_and(mask, cv2.bitwise_not(crop_remove))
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
        lu, lv = tile_of_final_px(axs, ays)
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
        if coversSlots:
            # (2026-12-20) 의자 레이어 규칙: 이 chair 파츠가 감싸는 좌석 슬롯 목록(배우보다 뒤에 그린다)
            info["coversSlots"] = coversSlots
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


def crop_final_box(crop_v1):
    x0, y0, x1, y1 = crop_v1
    fx0, fy0 = v1_to_final_xy(x0, y0)
    fx1, fy1 = v1_to_final_xy(x1, y1)
    fx0, fy0, fx1, fy1 = int(math.floor(fx0)), int(math.floor(fy0)), int(math.ceil(fx1)), int(math.ceil(fy1))
    fx0, fy0 = max(0, fx0), max(0, fy0)
    fx1, fy1 = min(W, fx1), min(H, fy1)
    return fx0, fy0, fx1, fy1


def arm_spans_crop_mask(crop_v1, spans):
    """(2026-12-20) 의자 왼쪽 팔걸이 훅 픽셀 마스크 (파츠 crop 의 final px 기준, spans = (y, x0, x1) 포함 범위).

    AI·대표실 책상의 의자 팔걸이 훅은 chair_poly 밖(= 왼쪽)으로 튀어나와 있어 desk 파츠에 섞였고,
    desk 파츠는 착석 배우보다 뒤(나중)에 그려지므로 팔걸이 조각이 캐릭터 손·팔 위로 보였다.
    이 픽셀들은 desk 에서 빼고 chair 파츠(등받이 — 배우 뒤 레이어)로 귀속시킨다.
    """
    fx0, fy0, fx1, fy1 = crop_final_box(crop_v1)
    w, h = fx1 - fx0, fy1 - fy0
    m = np.zeros((h, w), np.uint8)
    for (yy, xa, xb) in spans:
        if 0 <= yy < h:
            m[yy, max(0, xa):min(w, xb + 1)] = 255
    return m


def drop_small_components(mask, min_area=400):
    """desk 마스크에서 본체와 떨어진 작은 잔여 조각(이웃 가구·바닥 반점)을 제거한다."""
    n, lab, stats, _ = cv2.connectedComponentsWithStats((mask > 16).astype(np.uint8), 8)
    out = np.zeros_like(mask)
    for i in range(1, n):
        if stats[i, cv2.CC_STAT_AREA] >= min_area:
            out[lab == i] = mask[lab == i]
    return out


# ======================================================================
#  LAYOUT  (all distances in v1 px unless noted)
# ======================================================================

# --- AI 책상 6세트: (defId, crop bbox, (cx,cy) 좌석 바닥 기준 px)
AI_DESKS = [('desk-ai-1', (679.4, 266.6, 763.4, 344.6), (742.4, 306.6)), ('desk-ai-2', (769.4, 294.6, 853.4, 371.6), (833.4, 334.6)), ('desk-ai-3', (849.4, 331.6, 933.4, 406.6), (910.4, 371.6)), ('desk-ai-4', (700.4, 339.6, 783.4, 419.6), (762.4, 378.6)), ('desk-ai-5', (783.4, 368.6, 870.4, 450.6), (844.4, 408.6)), ('desk-ai-6', (919.4, 373.6, 1003.4, 452.6), (984.4, 413.6))]
# (2026-12-20) 의자 왼쪽 팔걸이 훅 — 파츠 crop(final px) 기준 (y, x0, x1) 포함 범위.
#  chair_poly 왼쪽 밖으로 튀어나와 desk 파츠에 섞이던 픽셀을 chair-back(배우 뒤)으로 옮긴다.
AI_DESK_ARM_SPANS = {
    'desk-ai-1': [(16, 44, 52), (17, 43, 52), (18, 43, 52), (19, 43, 52), (20, 44, 52)],
    'desk-ai-2': [(16, 48, 53), (17, 45, 53), (18, 43, 53), (19, 44, 53), (20, 44, 53)],
    'desk-ai-3': [(15, 47, 52), (16, 44, 52), (17, 42, 52), (18, 43, 52)],
    'desk-ai-4': [(18, 46, 50), (19, 43, 50), (20, 41, 50), (21, 41, 50), (22, 41, 42)],
    'desk-ai-5': [(12, 52, 52), (13, 52, 52), (14, 51, 52), (15, 50, 52), (16, 50, 52), (17, 49, 52),
                  (18, 44, 52), (19, 41, 52), (20, 40, 52), (21, 40, 52), (22, 40, 52), (23, 48, 52),
                  (24, 48, 52), (25, 48, 52), (26, 49, 52), (27, 49, 52), (28, 51, 52)],
    'desk-ai-6': [(19, 46, 52), (20, 45, 52), (21, 43, 52), (22, 43, 52), (23, 44, 47)],
}
# chair poly relative to bbox (w,h): (rx0,ry0,rx1,ry1) in fraction of w for x, px for y
CHAIR_REL = {"fx0": 0.56, "fx1": 0.92, "y1": 46, "seatLine": 32}
# (2026-12-21) 좌석 착석 보정(px) — 책상 상판 back edge 아래로 발·다리 픽셀이 1px도 안 뜨도록
# 하향(14px)·좌향 보정. apply_desk_keyboard.py SEAT_FIT_PX 와 동기.
SEAT_FIT_PX = {
    "desk-ai-1": (-1, 15), "desk-ai-2": (-2, 14), "desk-ai-3": (-6, 13),
    "desk-ai-4": (-6, 15), "desk-ai-5": (-1, 14), "desk-ai-6": (-4, 15),
    "desk-ceo-1": (0, 0), "desk-ceo-2": (0, 11),
}

# --- 대표실 책상 2세트
CEO_DESKS = [('desk-ceo-1', (458.4, 189.6, 598.4, 282.6), (564.4, 241.6), [(70, 2), (132, 2), (136, 28), (131, 56), (104, 56), (93, 40), (70, 28)], 36), ('desk-ceo-2', (336.4, 249.6, 472.4, 341.6), (434.4, 296.6), [(90, 3), (132, 3), (136, 30), (130, 56), (102, 56), (92, 40), (90, 28)], 38)]
# (2026-12-20) 대표실 의자 왼쪽 팔걸이 훅 — AI 책상과 같은 누수. 파츠 crop(final px) 기준 (y, x0, x1).
CEO_DESK_ARM_SPANS = {
    'desk-ceo-1': [(22, 83, 89), (23, 82, 91), (24, 80, 91), (25, 78, 91), (26, 76, 91), (27, 74, 91),
                   (28, 73, 91), (29, 73, 91), (30, 74, 79), (31, 74, 79), (32, 74, 79), (33, 74, 79)],
    'desk-ceo-2': [(23, 91, 101), (24, 89, 99), (25, 88, 98), (26, 86, 98), (27, 85, 98), (28, 84, 96),
                   (29, 84, 95), (30, 84, 92), (31, 84, 91), (32, 84, 90)],
}

# --- 6인 타원형 단체 테이블
COLLAB_ANCHOR = (607.4, 368.6)
COLLAB_TABLE_POLY = [(549.4, 368.6), (562.4, 350.6), (584.4, 340.6), (607.4, 335.6), (630.4, 339.6), (654.4, 350.6), (666.4, 368.6), (656.4, 386.6), (634.4, 396.6), (607.4, 401.6), (581.4, 396.6), (559.4, 384.6)]
COLLAB_CHAIRS_FAR = {'seat_tl': ((531.4, 318.6, 572.4, 370.6), [(532.4, 323.6), (566.4, 321.6), (572.4, 355.6), (566.4, 365.6), (538.4, 363.6), (532.4, 347.6)], (550.4, 363.6)), 'seat_tr': ((604.4, 324.6, 644.4, 376.6), [(606.4, 328.6), (638.4, 327.6), (644.4, 361.6), (638.4, 371.6), (610.4, 369.6), (606.4, 353.6)], (622.4, 369.6)), 'seat_l': ((527.4, 360.6, 575.4, 414.6), [(530.4, 365.6), (568.4, 363.6), (574.4, 397.6), (566.4, 409.6), (534.4, 407.6), (528.4, 391.6)], (552.4, 405.6))}
COLLAB_CHAIRS_NEAR = {'seat_r': ((646.4, 348.6, 685.4, 401.6), [(650.4, 352.6), (680.4, 352.6), (684.4, 383.6), (676.4, 395.6), (650.4, 393.6), (646.4, 375.6)], (666.4, 391.6)), 'seat_bl': ((571.4, 380.6, 626.4, 435.6), [(574.4, 385.6), (616.4, 383.6), (624.4, 419.6), (616.4, 431.6), (582.4, 429.6), (572.4, 413.6)], (600.4, 427.6)), 'seat_br': ((630.4, 385.6, 685.4, 439.6), [(634.4, 389.6), (676.4, 387.6), (684.4, 423.6), (674.4, 435.6), (640.4, 433.6), (630.4, 417.6)], (658.4, 431.6))}

# --- 탕비실 바테이블 · 스툴 2개
BAR_ANCHOR = (278.4, 469.6)
BAR_POLY = [(234.4, 432.6), (278.4, 421.6), (332.4, 435.6), (332.4, 479.6), (288.4, 483.6), (236.4, 475.6)]
STOOLS = [('pantry-stool-1', (258.4, 449.6, 292.4, 484.6), (274.4, 476.6)), ('pantry-stool-2', (294.4, 449.6, 328.4, 484.6), (310.4, 476.6))]

# --- 정원 벤치 2개
BENCHES = [('garden-bench-1', (386.4, 532.6, 464.4, 579.6), (424.4, 573.6)), ('garden-bench-2', (654.4, 530.6, 742.4, 579.6), (698.4, 573.6))]

# v1 px 직선/영역: 앞벽 밴드(y 498..545) 와 내부 벽(타일 공간 조건)
FRONT_WALL_BAND = rect(256.4, 475.6, 956.4, 522.6)
INNER_WALL_BAND = [(330, 250), (520, 250), (520, 520), (330, 520)]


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

    # ---- window mask (2026-12-20: 유리판 기하 실측 마스크로 재구축)
    win_boxes, per = write_window_mask_assets(update_map=False)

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
        x0, y0, x1, y1 = [int(round(v)) for v in crop]
        w = x1 - x0
        cx0 = int(round(x0 + CHAIR_REL["fx0"] * w))
        cx1 = int(round(x0 + CHAIR_REL["fx1"] * w))
        cy0, cy1 = y0, y0 + CHAIR_REL["y1"]
        seat_line = y0 + CHAIR_REL["seatLine"]
        chair_poly = [(cx0, cy0), (cx1, cy0), (cx1, cy0 + 24), (cx1 - 2, cy1),
                      (cx0 + 16, cy1), (cx0 + 10, cy0 + 30), (cx0, cy0 + 24)]
        ib = np.zeros((H, W), np.uint8)
        ib[y0:y1, x0:x1] = 255
        fg = cv2.bitwise_and(cv2.bitwise_not(green), ib)
        fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        cm = poly_mask(chair_poly)
        chair = cv2.bitwise_and(fg, cm)
        ygrid = np.arange(H)[:, None]
        back = np.where(ygrid < seat_line, chair, 0).astype(np.uint8)
        seatp = np.where(ygrid >= seat_line, chair, 0).astype(np.uint8)
        desk = cv2.bitwise_and(fg, cv2.bitwise_not(cm))
        # (2026-12-20) 의자 팔걸이 훅은 desk 파츠에서 제거하고 chair 파츠(배우 뒤)로 옮긴다.
        #  본체와 떨어진 작은 잔여 조각(이웃 책상·바닥 반점)도 desk 에서 뺀다.
        desk = drop_small_components(desk, 400)
        arm_rm = arm_spans_crop_mask(crop, AI_DESK_ARM_SPANS.get(def_id, []))
        arm_add = arm_rm
        _fx0, _fy0, _fx1, _fy1 = crop_final_box(crop)
        sl_local = v1_to_final_xy(crop[0], seat_line)[1] - _fy0
        _yg = np.arange(_fy1 - _fy0)[:, None]
        arm_add_back = np.where(_yg < sl_local, arm_add, 0).astype(np.uint8)
        arm_add_seat = np.where(_yg >= sl_local, arm_add, 0).astype(np.uint8)
        inst = tile_of(seat_px)
        anchor = seat_px
        b_crop = bounds_from_crop(crop, inst)
        # 콜라이더: 책상 상판(화면 타일) + 높이 보정(28px) — A1 기준 상대 오프셋을 각 bbox 폭에 맞춰 스케일
        sc = w / 97.0
        desk_h_px = 28.0 * sc
        corners = [tile_from_v1(x0 + dx * sc, y0 + (dy + 28.0) * sc) for dx, dy in
                   [(0, 29), (28, 16), (82, 43), (53, 55)]]
        dus = [c[0] for c in corners]
        dvs = [c[1] for c in corners]
        col = {
            "x": round(min(dus) - inst[0], 2), "y": round(min(dvs) - inst[1], 2),
            "w": round(max(dus) - min(dus), 2), "d": round(max(dvs) - min(dvs), 2),
        }
        chair_col = {"x": round(-0.32, 2), "y": round(-0.32, 2), "w": 0.64, "d": 0.64}
        mon_px = (x0 + 30 * sc, y0 + 26 * sc)   # emissive centre (monitor) approx
        mon_f = v1_to_final_xy(*mon_px)
        fx0, fy0 = v1_to_final_xy(x0, y0)
        emis = {"cx": round(mon_f[0] - fx0, 1), "cy": round(mon_f[1] - fy0 + 6 * S, 1), "radiusPx": round(34 * sc * S, 1)}
        parts = [
            PB.add(def_id, "chair-back", crop, back, anchor, inst, role="chair", localOrder=10, bounds=b_crop,
                   coversSlots=["seat_1"], crop_add=arm_add_back),
            PB.add(def_id, "chair-seat", crop, seatp, anchor, inst, role="chair", localOrder=22, bounds=b_crop,
                   coversSlots=["seat_1"], crop_add=arm_add_seat),
            PB.add(def_id, "desk", crop, desk, anchor, inst, role="desk", localOrder=30, bounds=b_crop, emissive=emis,
                   note="책상 상판+모니터(합성).", crop_remove=arm_rm),
        ]
        slots = [{
            "id": "seat_1", "groundLocal": {"x": 0, "y": 0}, "seatHeightPx": 27.5 * S,
            "pxOffset": {"x": SEAT_FIT_PX[def_id][0], "y": SEAT_FIT_PX[def_id][1]},
            "entryLocal": {"x": 0, "y": -1.4}, "facing": "SW", "capacity": 1,
        }]
        defs.append({
            "id": def_id, "name": f"AI 업무 데스크 {def_id[-1]}",
            "variants": {"SW": {
                "footprint": {"w": 1.9, "d": 1.0},
                "colliders": [col, chair_col],
                "noShadow": True,
                "parts": parts,
                "slots": slots,
                "order": ["chair-back", "chair-seat", "actor:seat_1", "desk"],
                "ao": {"note": "접지 그림자는 배경 그림에 포함(noShadow).", "legs": [], "bodyPool": False},
            }},
        })
        instances.append({"id": f"ai_desk_{def_id[-1]}", "defId": def_id, "x": inst[0], "y": inst[1],
                          "facing": "SW", "rotation": 0, "zone": "ai"})
        seats_meta.append({"seat": f"ai_desk_{def_id[-1]}:seat_1", "defId": def_id, "x": inst[0], "y": inst[1],
                           "anchorPx": list(anchor)})

    # ---------------- CEO desks
    for def_id, crop, seat_px, chair_rel, seat_line_off in CEO_DESKS:
        x0, y0, x1, y1 = [int(round(v)) for v in crop]
        ib = np.zeros((H, W), np.uint8)
        ib[y0:y1, x0:x1] = 255
        # fg: 어두운 나무(책상·모니터·다리) + 밝은 쿠션(의자)
        fg = (((G < 132) & (B < 75)) | ((B > 130) & (R > 240) & (G > 195))).astype(np.uint8) * 255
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
        # (2026-12-20) 의자 팔걸이 훅 → chair 파츠, desk 의 잔여 조각 제거 (AI 책상과 같은 처리)
        desk = drop_small_components(desk, 400)
        arm_rm = arm_spans_crop_mask(crop, CEO_DESK_ARM_SPANS.get(def_id, []))
        arm_add = arm_rm
        _fx0, _fy0, _fx1, _fy1 = crop_final_box(crop)
        sl_local = v1_to_final_xy(crop[0], sl)[1] - _fy0
        _yg = np.arange(_fy1 - _fy0)[:, None]
        arm_add_back = np.where(_yg < sl_local, arm_add, 0).astype(np.uint8)
        arm_add_seat = np.where(_yg >= sl_local, arm_add, 0).astype(np.uint8)
        inst = tile_of(seat_px)
        b_crop = bounds_from_crop(crop, inst)
        # footprint from top-face px corners + height correction
        if def_id == "desk-ceo-1":
            top_pts = [(465.4, 216.6), (511.4, 201.6), (580.4, 225.6), (538.4, 242.6)]
            dh = 32.0
        else:
            top_pts = [(345.4, 287.6), (396.4, 267.6), (467.4, 297.6), (415.4, 311.6)]
            dh = 26.4
        corners = [tile_from_v1(px, py + dh) for px, py in top_pts]
        dus = [c[0] for c in corners]
        dvs = [c[1] for c in corners]
        col = {"x": round(min(dus) - inst[0], 2), "y": round(min(dvs) - inst[1], 2),
               "w": round(max(dus) - min(dus), 2), "d": round(max(dvs) - min(dvs), 2)}
        chair_col = {"x": -0.34, "y": -0.34, "w": 0.68, "d": 0.68}
        parts = [
            PB.add(def_id, "chair-back", crop, back, seat_px, inst, role="chair", localOrder=10, bounds=b_crop,
                   coversSlots=["seat_1"], crop_add=arm_add_back),
            PB.add(def_id, "chair-seat", crop, seatp, seat_px, inst, role="chair", localOrder=22, bounds=b_crop,
                   coversSlots=["seat_1"], crop_add=arm_add_seat),
            PB.add(def_id, "desk", crop, desk, seat_px, inst, role="desk", localOrder=30, bounds=b_crop,
                   note="대표실 책상 상판+모니터.", crop_remove=arm_rm),
        ]
        slots = [{
            "id": "seat_1", "groundLocal": {"x": 0, "y": 0}, "seatHeightPx": 28.0 * S,
            "pxOffset": {"x": SEAT_FIT_PX[def_id][0], "y": SEAT_FIT_PX[def_id][1]},
            "entryLocal": {"x": 0, "y": -1.4}, "facing": "SW", "capacity": 1,
        }]
        defs.append({
            "id": def_id, "name": f"대표실 데스크 {def_id[-1]}",
            "variants": {"SW": {
                "footprint": {"w": 2.1, "d": 1.4},
                "colliders": [col, chair_col],
                "noShadow": True,
                "parts": parts,
                "slots": slots,
                "order": ["chair-back", "chair-seat", "actor:seat_1", "desk"],
                "ao": {"legs": [], "bodyPool": False},
            }},
        })
        instances.append({"id": f"ceo_desk_{def_id[-1]}", "defId": def_id, "x": inst[0], "y": inst[1],
                          "facing": "SW", "rotation": 0, "zone": "boss"})
        seats_meta.append({"seat": f"ceo_desk_{def_id[-1]}:seat_1", "defId": def_id, "x": inst[0], "y": inst[1]})

    # ---------------- (2026-12-20 3사 취합안 → 2026-12-21 위치·레이어 수정) 8개 책상 키보드 파츠
    #  desk PNG 좌상단 기준 keyboardMountPx = 키보드 상판 중심(anchorPx[16,9] 와 같은 점) 위치.
    #  초기판은 anchorPx 를 한 번 더 더해 키보드가 책상 앞-오른쪽 모서리로 밀렸다(사용자 캡처 2026-12-21).
    #  새 좌표: 모니터 오른쪽 끝 + 8px(키보드 왼쪽 ~7px 이 모니터 뒤로 가림), 상판 back edge 바로 아래.
    #  8개 책상의 order 는 chair-back → chair-seat → actor:seat_1 → desk → keyboard → monitor.
    #  monitor.png(elevated 가림 레이어)는 tools/repair_desk_top.py 가 desk.png 에서 분리해 만든다.
    KB_MOUNT_PX = {
        "desk-ai-1": (54, 31), "desk-ai-2": (54, 31), "desk-ai-3": (54, 30),
        "desk-ai-4": (52, 30), "desk-ai-5": (53, 35), "desk-ai-6": (55, 32),
        "desk-ceo-1": (79, 43), "desk-ceo-2": (90, 43),
    }
    for d in defs:
        did = d["id"]
        if did not in KB_MOUNT_PX:
            continue
        v = d["variants"]["SW"]
        v["parts"] = [p for p in v["parts"] if p["id"] not in ("keyboard", "monitor")]
        parts = {p["id"]: p for p in v["parts"]}
        desk = parts["desk"]
        inst = next(i for i in instances if i["defId"] == did)
        aS = to_screen(inst["x"] + desk["local"]["x"], inst["y"] + desk["local"]["y"])
        drect = (aS[0] - desk["anchorPx"]["x"], aS[1] - desk["anchorPx"]["y"])
        mx, my = KB_MOUNT_PX[did]
        kx, ky = tile_of_final_px(drect[0] + mx, drect[1] + my)
        local = {"x": round(kx - inst["x"], 4), "y": round(ky - inst["y"], 4), "z": 0}
        # bounds 는 depth-DAG 교차 그룹 AABB 판정 전용 — 책상과 같은 상자(사이클 방지, 2026-12-21)
        kb = {
            "id": "keyboard", "src": "assets/v9/furniture/keyboard-sw.png",
            "size": {"w": 32, "h": 20}, "anchorPx": {"x": 16, "y": 9}, "local": local,
            "role": "keyboard", "localOrder": (desk.get("localOrder", 30) + 1),
            "bounds": dict(desk["bounds"]),
            "note": "타이핑용 키보드(8석 공용 keyboard-sw.png). desk 다음·monitor 앞 레이어 — 모니터 뒤로 일부 가려진다.",
        }
        mon = {
            "id": "monitor", "src": f"assets/v9/furniture/{did}/monitor.png",
            "size": dict(desk["size"]), "anchorPx": dict(desk["anchorPx"]), "local": dict(desk["local"]),
            "role": "monitor", "localOrder": (desk.get("localOrder", 30) + 3),
            "bounds": dict(desk["bounds"]),
            "note": "모니터 픽셀(desk.png 에서 분리한 가림 레이어). keyboard 다음 — 키보드가 모니터 뒤로 들어가 보인다.",
        }
        v["parts"].append(kb)
        v["parts"].append(mon)
        v["order"] = ["chair-back", "chair-seat", "actor:seat_1", "desk", "keyboard", "monitor"]
        v["keyboardMountPx"] = [mx, my]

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
               note="원거리 의자 3개(테이블 뒤).", coversSlots=["seat_tl", "seat_tr", "seat_l"]),
        PB.add("collab-table", "table", ct, _cropmask(table_mask, ct), COLLAB_ANCHOR, t_inst, role="desk", localOrder=30,
               bounds=bounds_from_crop(ct, t_inst), note="6인 타원형 단체 테이블."),
        PB.add("collab-table", "chairs-near", cn, _cropmask(near_mask, cn), COLLAB_ANCHOR, t_inst, role="chair",
               localOrder=50, bounds=bounds_from_crop(cn, t_inst), note="근거리 의자 3개(테이블 앞).",
               coversSlots=["seat_r", "seat_bl", "seat_br"]),
    ]
    slots_t = []
    order_t = ["chairs-far"]
    for sid, (crop, poly, spx) in COLLAB_CHAIRS_FAR.items():
        loc = r2((tile_from_v1(*spx)[0] - t_inst[0], tile_from_v1(*spx)[1] - t_inst[1]))
        slots_t.append({"id": sid, "groundLocal": {"x": loc[0], "y": loc[1]}, "seatHeightPx": 27.5 * S,
                        "pxOffset": {"x": 0, "y": 0}, "entryLocal": {"x": loc[0], "y": loc[1] - 1.3},
                        "facing": "SW", "capacity": 1})
        order_t.append("actor:" + sid)
        seats_meta.append({"seat": "collab_table:" + sid, "defId": "collab-table",
                           "x": tile_from_v1(*spx)[0], "y": tile_from_v1(*spx)[1]})
    order_t.append("table")
    # (2026-12-20) 근거리 의자(chairs-near)는 근거리 좌석 배우들보다 먼저(뒤) — 팔걸이·등받이가 캐릭터 위로 올라오지 않게
    order_t.append("chairs-near")
    for sid, (crop, poly, spx) in COLLAB_CHAIRS_NEAR.items():
        loc = r2((tile_from_v1(*spx)[0] - t_inst[0], tile_from_v1(*spx)[1] - t_inst[1]))
        slots_t.append({"id": sid, "groundLocal": {"x": loc[0], "y": loc[1]}, "seatHeightPx": 27.5 * S,
                        "pxOffset": {"x": 0, "y": 0}, "entryLocal": {"x": loc[0] + 0.2, "y": loc[1] + 1.3},
                        "facing": "SW", "capacity": 1})
        order_t.append("actor:" + sid)
        seats_meta.append({"seat": "collab_table:" + sid, "defId": "collab-table",
                           "x": tile_from_v1(*spx)[0], "y": tile_from_v1(*spx)[1]})
    # table collider (ground footprint) : 테이블 상판 화면 타일 + 높이 보정(38px)
    tt = [(551.4, 367.6), (607.4, 335.6), (666.4, 367.6), (608.4, 401.6)]
    tc = [tile_from_v1(px, py + 38) for px, py in tt]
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
    bcorn = [tile_from_v1(px, py + 38) for px, py in [(238.4, 443.6), (281.4, 427.6), (328.4, 442.6), (286.4, 461.6)]]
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
        x0, y0, x1, y1 = [int(round(v)) for v in crop]
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        m = np.zeros((H, W), np.uint8)
        cv2.ellipse(m, (int(cx), int(y0 + 0.375 * (y1 - y0))), (int((x1 - x0) / 2), int(0.29 * (y1 - y0))), 0, 0, 360, 255, -1)
        m2 = np.zeros((H, W), np.uint8)
        cv2.rectangle(m2, (int(cx - (x1 - x0) * 0.22), int(y0 + 0.33 * (y1 - y0))), (int(cx + (x1 - x0) * 0.22), y1 - 2), 255, -1)
        sm = np.maximum(m, m2)
        inst = tile_of(spx)
        PB.add(def_id, "stool", bbox_of_mask(sm, 2), _cropmask(sm, bbox_of_mask(sm, 2)), spx, inst, role="chair", localOrder=12,
               bounds=bounds_from_crop(crop, inst), note="탕비실 스툴.", coversSlots=["seat_1"])
        defs.append({
            "id": def_id, "name": "탕비실 스툴",
            "variants": {"SW": {
                "footprint": {"w": 0.8, "d": 0.8},
                "colliders": [{"x": -0.3, "y": -0.3, "w": 0.6, "d": 0.6}], "noShadow": True,
                "parts": [PB.parts[def_id]["stool"]],
                "slots": [{"id": "seat_1", "groundLocal": {"x": 0, "y": 0}, "seatHeightPx": 21.6 * S + 7.02,  # v93 sit 하단이 바닥선에 닿도록 — 2026-12-20 표준 sit 앵커 190→172(−7.02px) 하향분 보상(21.6*S = 23.4px)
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
        x0, y0, x1, y1 = [int(round(v)) for v in crop]
        ib = np.zeros((H, W), np.uint8)
        ib[y0:y1, x0:x1] = 255
        wood = ((R > 185) & (G > 85) & (G < 205) & (B < 120) & (R - G > 35)).astype(np.uint8) * 255
        bm = cv2.bitwise_and(wood, ib)
        bm = cv2.morphologyEx(bm, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
        bm = cv2.morphologyEx(bm, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        inst = tile_of(spx)
        PB.add(def_id, "bench", bbox_of_mask(bm, 2), _cropmask(bm, bbox_of_mask(bm, 2)), spx, inst, role="chair", localOrder=14,
               bounds=bounds_from_crop(crop, inst), note="정원 벤치.", coversSlots=["seat_1"])
        defs.append({
            "id": def_id, "name": "정원 벤치",
            "variants": {"SW": {
                "footprint": {"w": 1.7, "d": 0.8},
                "colliders": [{"x": -0.95, "y": -0.35, "w": 1.9, "d": 0.7}], "noShadow": True,
                "parts": [PB.parts[def_id]["bench"]],
                "slots": [{"id": "seat_1", "groundLocal": {"x": 0, "y": 0}, "seatHeightPx": 22.0 * S + 7.02,  # 2026-12-20 sit 앵커 190→172 하향분 보상(벤치·스툴은 좌면이 바닥선에 이미 닿아 추가 하향 불가)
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
    entrance_poly = [(442.4, 525.6), (442.4, 482.6), (453.4, 461.6), (468.4, 449.6), (484.4, 445.6), (502.4, 449.6), (516.4, 461.6), (525.4, 482.6), (525.4, 525.6)]
    entrance_mask = poly_mask(entrance_poly)
    door_ai_poly = [(474.4, 447.6), (474.4, 405.6), (482.4, 394.6), (493.4, 388.6), (504.4, 390.6), (513.4, 400.6), (518.4, 413.6), (518.4, 447.6)]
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

    # (2026-12-20 3사 취합안) 벽·문 가림 파츠의 월드 기하 메타 + 실제 footprint bounds.
    # 월드 전역 bounds 확장(0..GRID)은 폐기 — 알파 마스크의 밑변(벽 바닥선)에서
    # 벽선(axis·line·s0·s1)을 읽어 variant.wall 로 기록하고, bounds 는 그 footprint 로 둔다.
    # 문 아치 2종은 variant.portal(출입구 통과 범위)도 함께 기록한다.
    WALL_THICKNESS = 0.25
    DOOR_PORTAL = {"door-entrance", "door-ai"}

    def widen_bounds(def_id):
        inst = next(i for i in instances if i["defId"] == def_id)
        d = next(x for x in defs if x["id"] == def_id)
        v = d["variants"]["SW"]
        part = v["parts"][0]
        arr = np.array(Image.open(os.path.join(ROOT, part["src"])).convert("RGBA"))[:, :, 3]
        ax, ay = to_screen(inst["x"] + part["local"]["x"], inst["y"] + part["local"]["y"])
        dx = ax - part["anchorPx"]["x"]
        dy = ay - part["anchorPx"]["y"]
        pts = []
        for xx in range(arr.shape[1]):
            col = np.where(arr[:, xx] > 16)[0]
            if len(col):
                pts.append(tile_of_final_px(dx + xx, dy + col.max()))
        us = np.array([p[0] for p in pts])
        vs = np.array([p[1] for p in pts])
        axis = "x" if np.std(vs) < np.std(us) else "y"
        if axis == "x":
            line, s0, s1 = float(np.median(vs)), float(us.min()), float(us.max())
        else:
            line, s0, s1 = float(np.median(us)), float(vs.min()), float(vs.max())
        v["wall"] = {"axis": axis, "line": round(line, 2), "s0": round(s0, 2), "s1": round(s1, 2),
                     "thickness": WALL_THICKNESS}
        if def_id in DOOR_PORTAL:
            v["portal"] = {"half": 0.5, "alongPad": 0.5}
        ix, iy = inst["x"], inst["y"]
        if axis == "x":
            bx0, bx1 = s0 - ix, s1 - ix
            by0, by1 = line - iy - WALL_THICKNESS, line - iy + WALL_THICKNESS
        else:
            by0, by1 = s0 - iy, s1 - iy
            bx0, bx1 = line - ix - WALL_THICKNESS, line - ix + WALL_THICKNESS
        part["bounds"] = {"minX": round(bx0, 2), "maxX": round(bx1, 2), "minY": round(by0, 2),
                          "maxY": round(by1, 2), "minZ": 0.0, "maxZ": 2.0}

    # 폭 60px 안팎 조각
    fw_segs = [(x, min(956, x + 64)) for x in range(256, 956, 64)]
    fw_ids = add_strip_def("wall-front", "앞벽 가림부", fw, fw_segs)
    # 내부 벽: 타일 공간 조건(보스|AI 칸막이 + 복도 둘레 벽). 앞벽(u+v>21.3)은 제외
    _ys, _xs = np.mgrid[0:H, 0:W]
    _u1, _v1 = v1_tile(_xs.astype(float), _ys.astype(float))
    _c = (CXY[1] - OLD_ORIGIN_Y) / 32.0   # v9.2 타일 좌표계 기준(7.6875)
    _U = (_u1 - _c) / K_OLD + _c
    _V = (_v1 - _c) / K_OLD + _c
    inner_cond = (((_U > 3.75) & (_U < 5.75) & (_V > 1.1) & (_V < 9.55)) |
                  ((_U > 3.9) & (_U < 10.35) & (_V > 9.2) & (_V < 15.1) & ((_U + _V) <= 21.3)))
    iw = cv2.bitwise_and(wallish, (inner_cond.astype(np.uint8) * 255))
    iw = cv2.bitwise_and(iw, cv2.bitwise_not(entrance_mask))
    iw = cv2.bitwise_and(iw, cv2.bitwise_not(door_ai_mask))
    iw_segs = [(x, min(776, x + 56)) for x in range(386, 776, 56)]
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

    def otp(p):  # v9.2(18x18) 시절 실측 타일 폴리곤 → 새 20x20 타일 좌표
        return [list(r2(oldtile_to_tile(u, v))) for u, v in p]

    def olab(u, v):  # v9.2 타일 좌표 → 새 20x20 타일 좌표(라벨)
        nu, nv = oldtile_to_tile(u, v)
        return {"x": round(nu, 2), "y": round(nv, 2)}

    walk_polys = {
        "boss": otp([(0.4, 2.2), (2.9, 2.2), (2.9, 10.25), (0.4, 10.25)]),
        "arch_boss": otp([(2.85, 9.35), (4.3, 9.35), (4.3, 10.9), (2.85, 10.9)]),
        "pantry": otp([(0.4, 11.35), (3.55, 11.35), (4.85, 12.65), (5.15, 14.1), (4.0, 15.05), (2.35, 15.35),
                       (0.4, 13.8)]),
        "corridor": otp([(3.8, 9.55), (4.7, 9.3), (5.8, 9.55), (7.9, 10.8), (9.0, 11.5), (9.55, 11.95),
                         (9.5, 12.7), (8.7, 13.0), (7.1, 13.75), (5.7, 14.15), (4.8, 13.7), (3.8, 12.7),
                         (3.7, 11.4)]),
        "ai": otp([(5.3, 0.95), (13.97, 0.95), (14.9, 4.4), (8.77, 10.69), (5.3, 8.35)]),
        "garden": otp([(16.3, 5.2), (17.8, 10.65), (10.9, 17.6), (5.3, 16.6)]),
        # 문 통과 띠
        "door_ai": otp([(5.5, 8.1), (7.8, 9.7), (8.0, 11.4), (5.5, 10.1)]),
        "door_entrance": otp([(8.8, 11.75), (10.15, 11.75), (10.15, 12.75), (8.8, 12.75)]),
    }

    # ================================================================ zones, seats, spawns
    zones = [
        {"id": "boss", "label": "대표실", "color": "#B98A4E", "labelAt": olab(1.6, 6.0)},
        {"id": "pantry", "label": "탕비실", "color": "#7AA05B", "labelAt": olab(2.4, 13.6)},
        {"id": "corridor", "label": "중앙 복도", "color": "#C9A25E", "labelAt": olab(6.4, 11.6)},
        {"id": "ai", "label": "AI 사무실", "color": "#5B8AA6", "labelAt": olab(9.7, 5.0)},
        {"id": "garden", "label": "정원", "color": "#6FAF5F", "labelAt": olab(13.3, 10.2)},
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

    # spawns (actorId -> 자유 타일) — v9.2(18x18) 좌표를 새 20x20 좌표로 옮긴 뒤 자유 셀에 스냅
    spawns = []
    for aid, u, v in [
        ("boss", 0.75, 3.75), ("wife", 0.75, 8.25), ("pickle", 7.75, 1.25), ("gpt", 9.75, 1.25),
        ("gemini", 12.25, 1.25), ("claude", 10.25, 6.25), ("grok", 11.75, 6.25), ("muse", 12.75, 1.25),
    ]:
        nu, nv = oldtile_to_tile(u, v)
        spawns.append({"actorId": aid, "x": nu, "y": nv})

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
    NC = int(round(GRID_COLS / 0.5))   # 0.5 타일 셀 격자 크기 (20 x 20 → 40 x 40)
    NR = int(round(GRID_ROWS / 0.5))

    def cell_free(cx, cy):
        u = (cx + 0.5) * 0.5; vv = (cy + 0.5) * 0.5
        if not (0 <= u <= GRID_COLS and 0 <= vv <= GRID_ROWS):
            return False
        if not any(_pip((u, vv), p) for p in poly_list):
            return False
        for (x0, y0, x1, y1) in all_cols:
            if x0 - RAD < u < x1 + RAD and y0 - RAD < vv < y1 + RAD:
                return False
        return True

    def nearest_free(u, vv, max_ring=14):
        cx = int(min(NC - 1, max(0, math.floor(u / 0.5)))); cy = int(min(NR - 1, max(0, math.floor(vv / 0.5))))
        best = None
        for ring in range(0, max_ring + 1):
            for dy in range(-ring, ring + 1):
                for dx in range(-ring, ring + 1):
                    if max(abs(dx), abs(dy)) != ring:
                        continue
                    nx, ny = cx + dx, cy + dy
                    if 0 <= nx < NC and 0 <= ny < NR and cell_free(nx, ny):
                        cu, cv = (nx + 0.5) * 0.5, (ny + 0.5) * 0.5
                        d = math.hypot(cu - u, cv - vv)
                        if best is None or d < best[0]:
                            best = (d, cu, cv)
            if best is not None and ring >= 1:
                break
        return None if best is None else (best[1], best[2])

    # 4-이웃 연결 요소 중 가장 큰 요소(모든 구역이 이어진 본체) 안에서만 진입점을 고른다
    from collections import deque
    free_cells = [[cell_free(cx, cy) for cx in range(NC)] for cy in range(NR)]
    comp_id = [[-1] * NC for _ in range(NR)]
    best_comp = []
    cid = 0
    for cy0 in range(NR):
        for cx0 in range(NC):
            if not free_cells[cy0][cx0] or comp_id[cy0][cx0] >= 0:
                continue
            q = deque([(cx0, cy0)]); comp_id[cy0][cx0] = cid; cells = []
            while q:
                cx, cy = q.popleft(); cells.append((cx, cy))
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = cx + dx, cy + dy
                    if 0 <= nx < NC and 0 <= ny < NR and free_cells[ny][nx] and comp_id[ny][nx] < 0:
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

    fc_l = [int(round(v)) for v in to_screen(0, GRID_ROWS)]
    fc_t = [int(round(v)) for v in to_screen(0, 0)]
    fc_r = [int(round(v)) for v in to_screen(GRID_COLS, 0)]
    fc_b = [int(round(v)) for v in to_screen(GRID_COLS, GRID_ROWS)]
    map_doc = {
        "schemaVersion": 1,
        "mapVersion": "v9-p2c-003",
        "gridCols": GRID_COLS,
        "gridRows": GRID_ROWS,
        "projection": {"tileW": TILE_W, "tileH": TILE_H, "originX": ORIGIN_X, "originY": ORIGIN_Y,
                       "heightPxPerUnit": 96, "cols": GRID_COLS, "rows": GRID_ROWS, "measured": True},
        "room": {"src": "assets/v9/room-base.png", "width": 1200, "height": 800,
                 "floorCorners": [fc_l, fc_t, fc_r, fc_b]}, 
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

    catalog = {"schemaVersion": 1, "catalogVersion": "v9-catalog-009", "defs": defs}
    with open(os.path.join(V91, "map.json"), "w", encoding="utf-8") as f:
        json.dump(map_doc, f, ensure_ascii=False, indent=1)
    with open(os.path.join(V91, "furniture-catalog.json"), "w", encoding="utf-8") as f:
        json.dump(catalog, f, ensure_ascii=False, indent=1)

    # (2026-12-21) chair_poly 로 잘려 나간 책상 상판 뒤쪽을 복원하고 모니터 픽셀을 monitor.png 로 분리한다.
    #  → desk 가 착석 배우의 하체·발을 가리고, keyboard 는 monitor 뒤로 들어가 가려진다.
    try:
        import repair_desk_top as _repair
        _repair.main()
    except Exception as _e:  # pragma: no cover
        print("WARN repair_desk_top:", _e)

    # actors.json: 스케일 조정(새 배경 가구 크기에 맞춤 — 18x18 0.34 × S·K_OLD = 0.39)
    ap = os.path.join(V91, "actors.json")
    actors = json.load(open(ap, encoding="utf-8"))
    for a in actors["actors"]:
        a["scale"] = 0.39
    actors["actorsVersion"] = "v9-actors-004"
    actors["scaleNote"] = "0.39 logical px per source px (256 cell ≈ 100 px sprite) — 20x20 1차 생성본 가구 비율"
    with open(ap, "w", encoding="utf-8") as f:
        json.dump(actors, f, ensure_ascii=False, indent=1)

    # geometry report
    with open(os.path.join(ROOT, "docs/room-geometry.json"), "w", encoding="utf-8") as f:
        json.dump({
            "generatedFrom": "tools/make_room_v92.py",
            "source": os.path.basename(SRC),
            "sourceSize": [1536, 1024],
            "method": "2:1 slope-fit affine(원본 iso 축 −0.5857/+0.5830 → ±0.500) + 20x20 격자 fit(v1 중앙 기준 S=1.0833 확대 + (5.42,39.54) 이동) + 원점 (600,154)→(600,174)",
            "homographySourceToV1": H_OPT.tolist(),
            "scaleAbout600_400": S,
            "translateFinalPx": [TX, TY],
            "grid": {"cols": GRID_COLS, "rows": GRID_ROWS, "origin": [ORIGIN_X, ORIGIN_Y], "tile": [TILE_W, TILE_H]}, 
            "output": "assets/v9/room-base.png", "outputSize": [1200, 800],
            "axisSlopesV1": {"aiLeftBackWall": -0.503, "aiRightBackWall": 0.501, "sourceAiLeftBack": -0.5857, "sourceAiRightBack": 0.5830},
            "note": "v1 좌표에서 AI 사무실 좌·우 뒷벽 바닥선 기울기 ±0.50 확인. 최종 room-base.png 는 균일 확대(S)+이동이라 기울기 유지(최종 실측 −0.5075 / +0.5017).",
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
    import sys as _sys
    if "--window-mask-only" in _sys.argv:
        # 방 베이스(assets/v9/room-base.png)는 그대로 두고 창유리 마스크·계측·맵 weatherAreas 만 갱신
        write_window_mask_assets(update_map=("--update-map" in _sys.argv))
    else:
        main()

#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — 책상 상판 복원 + 모니터 파츠 분리 (2026-12-21).

사용자 실기기 캡처(2026-12-21 07:17)에서 확인된 두 그래픽 오류의 근본 원인 수정:

  ① "윤찌·은진·GPT·그록은 책상 위로 발이 보여"
     - make_room_v92.py 가 의자(chair_poly)를 desk.png 에서 잘라내면서, **의자 뒤에 있던 책상 상판
       뒤쪽 모서리까지 함께 투명하게 비워졌다**(desk.png 알파에 chair_poly 모양 구멍).
     - desk 파츠는 착석 배우보다 뒤(나중)에 그려지지만, 그 구멍 자리에는 알파가 없어서 배우의
       하체·발이 그대로 드러나 보였다. (레이어 순서는 정상: chair → actor → desk)
     - 이 도구는 8개 책상 desk.png 의 구멍(chair_poly) 안에서 **책상 상판 뒤쪽 경계선(back edge)
       아래**를 주변 상판 색(주황)만으로 inpaint 해 메운다. 경계선은 구멍 좌우에 실제로 보이는
       상판 뒤쪽 모서리 픽셀을 앵커로 잇는다(2:1 아이소 축).
     - (2단계) 상판 위에 있던 기물(예: desk-ai-5 의 노란 초록 화분)이 바닥색 삭제 마스크에 잘못
       빠져 생긴 **내부 구멍**도 room-base 원화 픽셀로 메운다 — 이 구멍으로도 발이 보였다.
     - 결과: desk 파츠가 배우의 하체·발을 정상적으로 가린다 (의자 → 캐릭터 → 책상).

  ② "키보드가 모니터 뒷쪽으로 가려져서 들어가야 하는데 전혀 이상한 곳에 위치"
     - desk.png 안에는 모니터가 합성돼 있어(책상 상판+모니터 한 장), 키보드를 desk 다음에 그리면
       모니터 위로 덮여 보인다. 모니터 픽셀만 떼어 별도 파츠 monitor.png 로 만들고
       draw 순서를 chair → actor → desk → keyboard → monitor 로 두어 키보드가 모니터 뒤로
       자연스럽게 가려지게 한다.

산출:
  - assets/v9/furniture/desk-*/desk.png      (상판 구멍 메움; 픽셀 시드 고정)
  - assets/v9/furniture/desk-*/monitor.png   (모니터 픽셀만; desk 와 같은 크기·anchor)
  - docs/desk-top-repair.json                (책상별 복원 픽셀 수·경계선·모니터 bbox 기록)

Usage: python3 tools/repair_desk_top.py
"""
import json
import math
import os

import cv2
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FURN = os.path.join(ROOT, "assets/v9/furniture")
DOCS = os.path.join(ROOT, "docs")

# make_room_v92.py 와 같은 v1→final 변환 (chair_poly 를 desk 파츠 픽셀 좌표로 환산)
S = 1.0832791151594015
TX, TY = 5.416395575796969, 39.53968770331812
CXY = (600.0, 400.0)

AI_DESKS = [('desk-ai-1', (679.4, 266.6, 763.4, 344.6)), ('desk-ai-2', (769.4, 294.6, 853.4, 371.6)),
            ('desk-ai-3', (849.4, 331.6, 933.4, 406.6)), ('desk-ai-4', (700.4, 339.6, 783.4, 419.6)),
            ('desk-ai-5', (783.4, 368.6, 870.4, 450.6)), ('desk-ai-6', (919.4, 373.6, 1003.4, 452.6))]
CEO_DESKS = [('desk-ceo-1', (458.4, 189.6, 598.4, 282.6),
              [(70, 2), (132, 2), (136, 28), (131, 56), (104, 56), (93, 40), (70, 28)]),
             ('desk-ceo-2', (336.4, 249.6, 472.4, 341.6),
              [(90, 3), (132, 3), (136, 30), (130, 56), (102, 56), (92, 40), (90, 28)])]
CHAIR_REL = {"fx0": 0.56, "fx1": 0.92, "y1": 46, "seatLine": 32}

# 상판 뒤쪽 모서리(back edge) 앵커 — 구멍 좌우에 실제로 보이는 상판 윗변 픽셀(파츠 좌표, px)
#   왼쪽 앵커: chair_poly 왼쪽에 마지막으로 보이는 desk 알파 최상단
#   오른쪽 앵커: chair_poly 오른쪽에 처음으로 보이는 desk 알파 최상단
BACK_EDGE = {
    "desk-ai-1": [(49, 23), (85, 43)],
    "desk-ai-2": [(50, 24), (85, 43)],
    "desk-ai-3": [(50, 23), (85, 42)],
    "desk-ai-4": [(47, 22), (84, 46)],
    "desk-ai-5": [(51, 29), (88, 49)],
    "desk-ai-6": [(49, 23), (85, 46)],
    "desk-ceo-1": [(75, 34), (148, 39)],
    "desk-ceo-2": [(96, 29), (144, 59)],
}


def v1_to_final_xy(x, y):
    return (CXY[0] + (x - CXY[0]) * S + TX, CXY[1] + (y - CXY[1]) * S + TY)


def crop_final_box(crop_v1):
    x0, y0, x1, y1 = crop_v1
    fx0, fy0 = v1_to_final_xy(x0, y0)
    fx1, fy1 = v1_to_final_xy(x1, y1)
    fx0, fy0, fx1, fy1 = int(math.floor(fx0)), int(math.floor(fy0)), int(math.ceil(fx1)), int(math.ceil(fy1))
    return fx0, fy0, fx1, fy1


def chair_polys():
    """def_id -> 파츠 픽셀 좌표(px) chair_poly."""
    out = {}
    for def_id, crop in AI_DESKS:
        fx0, fy0, fx1, fy1 = crop_final_box(crop)
        x0, y0, x1, y1 = [int(round(v)) for v in crop]
        w = x1 - x0
        cx0 = int(round(x0 + CHAIR_REL["fx0"] * w))
        cx1 = int(round(x0 + CHAIR_REL["fx1"] * w))
        cy0, cy1 = y0, y0 + CHAIR_REL["y1"]
        poly_v1 = [(cx0, cy0), (cx1, cy0), (cx1, cy0 + 24), (cx1 - 2, cy1), (cx0 + 16, cy1),
                   (cx0 + 10, cy0 + 30), (cx0, cy0 + 24)]
        out[def_id] = [(round(v1_to_final_xy(px, py)[0] - fx0, 1), round(v1_to_final_xy(px, py)[1] - fy0, 1))
                       for px, py in poly_v1]
    for def_id, crop, cp in CEO_DESKS:
        fx0, fy0, fx1, fy1 = crop_final_box(crop)
        out[def_id] = [(round(v1_to_final_xy(crop[0] + px, crop[1] + py)[0] - fx0, 1),
                        round(v1_to_final_xy(crop[0] + px, crop[1] + py)[1] - fy0, 1)) for px, py in cp]
    return out


def _line_y(line, x):
    (x0, y0), (x1, y1) = line
    return y0 + (y1 - y0) * (x - x0) / float(x1 - x0)


def _is_wood_top(rgb, def_id):
    """책상 상판(나무) 색 — AI 책상은 밝은 주황, 대표실 책상은 진한 주황."""
    R, G, B = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    if def_id.startswith("desk-ceo"):
        return (R >= 190) & (G >= 100) & (G <= 175) & (B >= 8) & (B <= 75) & ((R - B) >= 130)
    return (R >= 225) & (G >= 130) & (G <= 205) & (B >= 35) & (B <= 115) & ((R - B) >= 115)


def repair_one(def_id, poly):
    """desk.png 의 chair_poly 구멍 중 상판 back edge 아래를 메운다. 반환: 기록 dict.

    - 경계선(back edge)은 구멍 좌우에 보이는 상판 윗변 앵커를 잇는 직선. 4x 슈퍼샘플로 안티에일리어싱.
    - 색은 주변의 '나무 상판' 픽셀만 모아 거리 가우시안 가중 평균(노트·컵·그림자·모니터 색이 섞이지 않게).
    - 구멍 경계에 남은 반투명 조각(이전 컷 마스크의 안티에일리어싱)은 인접 불투명 책상 픽셀 옆이면 불투명으로 막는다.
    """
    path = os.path.join(FURN, def_id, "desk.png")
    im = Image.open(path).convert("RGBA")
    arr = np.array(im)
    H, W = arr.shape[:2]
    al = arr[..., 3].astype(np.float32) / 255.0
    line = BACK_EDGE[def_id]

    # 4x 슈퍼샘플 마스크: chair_poly ∩ (back edge 선 아래)
    ss = 4
    yy, xx = np.mgrid[0:H * ss, 0:W * ss].astype(np.float32)
    sx = (xx + 0.5) / ss
    sy = (yy + 0.5) / ss
    inside_poly = np.zeros((H * ss, W * ss), np.uint8)
    cv2.fillPoly(inside_poly, [np.array([[round(x * ss), round(y * ss)] for x, y in poly], np.int32)], 1)
    # 구멍 경계 바깥 1px 에 남은 옛 컷 마스크 안티에일리어싱(반투명)도 함께 정리하기 위해 팽창 1px
    pad1 = cv2.dilate(inside_poly.reshape(H, ss, W, ss).max(axis=(1, 3)), np.ones((3, 3), np.uint8)) > 0
    inside_poly = np.repeat(np.repeat(pad1, ss, axis=0), ss, axis=1)
    x0, y0 = line[0]
    x1, y1 = line[1]
    yline = y0 + (y1 - y0) * (sx - x0) / float(x1 - x0)
    below = sy >= yline
    cov = ((inside_poly > 0) & below).astype(np.float32).reshape(H, ss, W, ss).mean(axis=(1, 3))

    # 기존 알파가 충분히 불투명한 픽셀은 건드리지 않는다(구멍/반투명 조각만)
    fill_cov = np.where(al > 0.98, 0.0, cov)
    fill_bin = fill_cov > 0.02

    # 색: 주변 '나무 상판' 픽셀만 거리 가우시안 가중 평균
    rgb = arr[..., :3].astype(np.float32)
    wood = _is_wood_top(arr[..., :3].astype(int), def_id) & (arr[..., 3] > 200)
    # 구멍에서 너무 먼 픽셀(전면·다리 등)은 제외하기 위해 구멍 반경 18px 이내만 후보
    ys_f, xs_f = np.where(fill_bin)
    near = np.zeros((H, W), bool)
    pad = 18
    near[max(0, ys_f.min() - pad):min(H, ys_f.max() + pad + 1), max(0, xs_f.min() - pad):min(W, xs_f.max() + pad + 1)] = True
    wood = wood & near
    oy, ox = np.where(wood)
    oc = rgb[oy, ox]

    out = arr.copy()
    sigma, rad = 5.0, 16.0
    if len(oy):
        for y, x in zip(ys_f, xs_f):
            d2 = (ox - x) ** 2 + (oy - y) ** 2
            sel = d2 < rad * rad
            if not sel.any():
                sel = np.argsort(d2)[:6]
            w = np.exp(-d2[sel] / (2 * sigma * sigma))
            col = (oc[sel] * w[:, None]).sum(0) / w.sum()
            out[y, x, :3] = np.clip(np.round(col), 0, 255).astype(np.uint8)
    # 경계 안티에일리어싱: 새 알파 = 슈퍼샘플 커버리지
    new_a = np.clip(np.round(fill_cov * 255.0), 0, 255).astype(np.uint8)
    out[..., 3] = np.maximum(arr[..., 3], new_a)
    # 구멍 경계에 남은 반투명 조각(기존 컷 마스크 AA) 정리 — 8방향 이웃에 불투명 책상 픽셀이 있으면
    # 같은 상판 색으로 채우고 불투명 처리한다(분홍 실금 방지).
    opaque = arr[..., 3] > 250
    nb_opaque = cv2.dilate(opaque.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    seam = fill_bin & (out[..., 3] < 250) & nb_opaque
    out[..., 3][seam] = 255
    Image.fromarray(out, "RGBA").save(path, optimize=True)
    return {"defId": def_id, "backEdge": line, "filledPx": int(fill_bin.sum()),
            "filledArea": round(float(fill_cov.sum()), 1), "seamSealedPx": int(seam.sum()), "size": [W, H]}


def _desk_rect(def_id):
    """책상 파츠 PNG 의 캔버스(1200x800) 좌상단 좌표 — room-base 크롭과 1:1 정렬."""
    cat = json.load(open(os.path.join(ROOT, "data/v9/furniture-catalog.json"), encoding="utf-8"))
    mp = json.load(open(os.path.join(ROOT, "data/v9/map.json"), encoding="utf-8"))
    proj = mp["projection"]
    inst = next(i for i in mp["furniture"] if i["defId"] == def_id)
    d = next(x for x in cat["defs"] if x["id"] == def_id)["variants"]["SW"]
    desk = next(p for p in d["parts"] if p["id"] == "desk")
    ax = proj["originX"] + (inst["x"] + desk["local"]["x"] - inst["y"] - desk["local"]["y"]) * proj["tileW"] / 2.0
    ay = proj["originY"] + (inst["x"] + desk["local"]["x"] + inst["y"] + desk["local"]["y"]) * proj["tileH"] / 2.0
    return int(round(ax - desk["anchorPx"]["x"])), int(round(ay - desk["anchorPx"]["y"]))


def heal_interior_holes(def_id):
    """desk.png 내부의 투명 구멍(바깥과 이어지지 않는다)을 room-base 원화 픽셀로 매우고 불투명 처리.

    - ai_desk_5 처럼 상판 위 기물(화분)이 바닥색 삭제 마스크(make_room_v92 green)에 잘못 빠져
      구멍이 난 경우, 그 구멍으로 착석 배우의 하체가 보였다.
    - 책상 스프라이트는 room-base 크롭과 1:1 픽셀 정렬이므로 원화 픽셀을 그대로 채우면 된다.
    """
    path = os.path.join(FURN, def_id, "desk.png")
    arr = np.array(Image.open(path).convert("RGBA"))
    al = arr[..., 3]
    H, W = al.shape
    solid = al > 128
    outside = np.zeros((H, W), bool)
    dq = []
    for x in range(W):
        for y in (0, H - 1):
            if not solid[y, x] and not outside[y, x]:
                outside[y, x] = True; dq.append((y, x))
    for y in range(H):
        for x in (0, W - 1):
            if not solid[y, x] and not outside[y, x]:
                outside[y, x] = True; dq.append((y, x))
    while dq:
        y, x = dq.pop()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ny, nx = y + dy, x + dx
            if 0 <= ny < H and 0 <= nx < W and not solid[ny, nx] and not outside[ny, nx]:
                outside[ny, nx] = True; dq.append((ny, nx))
    holes = (~solid) & (~outside)
    n = int(holes.sum())
    if n:
        rx, ry = _desk_rect(def_id)
        rb = np.array(Image.open(os.path.join(ROOT, "assets/v9/room-base.png")).convert("RGB"))
        crop = rb[ry:ry + H, rx:rx + W]
        out = arr.copy()
        out[..., :3][holes] = crop[holes]
        out[..., 3][holes] = 255
        Image.fromarray(out, "RGBA").save(path, optimize=True)
    return n


def monitor_part(def_id):
    """desk.png 에서 모니터 픽셀만 떼어 monitor.png 로 저장."""
    path = os.path.join(FURN, def_id, "desk.png")
    im = Image.open(path).convert("RGBA")
    arr = np.array(im)
    rgb = arr[..., :3].astype(int)
    al = arr[..., 3]
    dark = (rgb.max(axis=2) < 140) & (al > 128)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(dark.astype(np.uint8), 8)
    H = arr.shape[0]
    cands = [i for i in range(1, n)
             if stats[i, cv2.CC_STAT_AREA] >= 300 and stats[i, cv2.CC_STAT_HEIGHT] <= 45
             and stats[i, cv2.CC_STAT_TOP] < H * 0.45]
    if not cands:
        raise RuntimeError(f"{def_id}: monitor component not found")
    best = max(cands, key=lambda i: stats[i, cv2.CC_STAT_AREA])
    m = (lab == best).astype(np.uint8)
    # 모니터 외곽 안티에일리어싱 픽셀(밝은 테두리 포함)을 위해 1px 팽창 후, 데스크 픽셀 중 어두운 부분만 포함
    m2 = cv2.dilate(m, np.ones((3, 3), np.uint8), iterations=1)
    mask = (m2 > 0).astype(np.uint8) * 255
    out = arr.copy()
    out[..., 3] = (al * (mask > 0)).astype(np.uint8)   # 모니터 주변만 alpha 유지 (원본 알파 그대로 × 마스크)
    Image.fromarray(out, "RGBA").save(os.path.join(FURN, def_id, "monitor.png"), optimize=True)
    ys, xs = np.where(m > 0)
    return {"defId": def_id, "bbox": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())],
            "area": int(m.sum()), "partPx": int((out[..., 3] > 16).sum())}


def main():
    polys = chair_polys()
    os.makedirs(DOCS, exist_ok=True)
    report = {"generatedBy": "tools/repair_desk_top.py", "desks": [], "monitor": []}
    for def_id in ["desk-ai-1", "desk-ai-2", "desk-ai-3", "desk-ai-4", "desk-ai-5", "desk-ai-6",
                   "desk-ceo-1", "desk-ceo-2"]:
        r = repair_one(def_id, polys[def_id])
        r["healedHolePx"] = heal_interior_holes(def_id)
        report["desks"].append(r)
        print("repair", r)
    for def_id in ["desk-ai-1", "desk-ai-2", "desk-ai-3", "desk-ai-4", "desk-ai-5", "desk-ai-6",
                   "desk-ceo-1", "desk-ceo-2"]:
        m = monitor_part(def_id)
        report["monitor"].append(m)
        print("monitor", m)
    with open(os.path.join(DOCS, "desk-top-repair.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()

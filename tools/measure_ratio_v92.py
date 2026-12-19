#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — 원본 시안 vs 앱 사무실 이미지: 크기·비율 정밀 실측.

측정 대상
  1. 확정 원본  downloads/햇살이 비추는 아치형 창의 AI 사무실.png (1536×1024)
  2. 배포 배경  assets/v9/room-base.png (1200×800)
  3. 변환 규칙  tools/make_room_v91.py 의 H_OPT(호모그래피) + 1/K(균일 축소)
  4. 앱 렌더링  index.html / app/office.js — 캔버스 1200×800(3:2) · office-inner 3:2 · CSS 비대칭 스케일 여부

산출물
  - qa/evidence/ratio-measurement-v92.json
  - qa/evidence/ratio-source-vs-roombase-v92.png  (원본 | 2:1 변환 후 나란히)
"""
import json
import os

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = "/workspace/downloads/정밀한 디메트릭 오피스 정원 디오라마.png"
BASE = os.path.join(ROOT, "assets/v9/room-base.png")
EVID = os.path.join(ROOT, "qa/evidence")

H_OPT = np.array([
    [0.661490810, 0.0, 87.6145533],
    [0.000764107635, 0.566005656, 75.9673347],
    [0.0, 0.0, 1.0],
], dtype=float)
# v9.3(20x20): v1 → final 은 중앙(600,400) 기준 S 배율 + (TX,TY) 이동 (v9.2 의 1/1.06 축소 대체)
S = 1.0832791151594015
TX, TY = 5.416395575796969, 39.53968770331812


def load(p):
    return np.asarray(Image.open(p).convert("RGB"))


def silhouette_mask(img, s_thr=0.30):
    """배경(분홍 단색·저채도)이 아닌 건물 실루엣 — 가장 큰 연결 요소."""
    im = img.astype(np.int32)
    r, g, b = im[..., 0], im[..., 1], im[..., 2]
    mx = im.max(axis=2); mn = im.min(axis=2)
    s = (mx - mn) / np.maximum(mx, 1)
    pink = (r > g) & (g > b) & ((r - b) < 75) & (s < s_thr) & (r > 225)
    m = (~pink).astype(np.uint8) * 255
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m, 8)
    k = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    return (lab == k)


def bbox_of(mask):
    ys, xs = np.nonzero(mask)
    x0, x1, y0, y1 = int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())
    w, h = x1 - x0 + 1, y1 - y0 + 1
    return {"x0": x0, "x1": x1, "y0": y0, "y1": y1, "w": w, "h": h,
            "aspectWperH": round(w / h, 4)}


def hough_roi(img, roi, slope_lo, slope_hi, min_len=25):
    x0, y0, x1, y1 = roi
    crop = img[y0:y1, x0:x1]
    g = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY)
    e = cv2.Canny(g, 30, 100)
    lines = cv2.HoughLinesP(e, 1, np.pi / 3600, threshold=18, minLineLength=min_len, maxLineGap=3)
    out = []
    if lines is None:
        return out
    for xa, ya, xb, yb in lines.reshape(-1, 4):
        if abs(xb - xa) < 8:
            continue
        sl = float(yb - ya) / float(xb - xa)
        if slope_lo <= sl <= slope_hi:
            out.append({"slope": round(sl, 4), "lenPx": round(float(np.hypot(xb - xa, yb - ya)), 1),
                        "p": [int(xa + x0), int(ya + y0), int(xb + x0), int(yb + y0)]})
    out.sort(key=lambda d: -d["lenPx"])
    return out


def weighted_slope(lines, top_n=4):
    """가장 긴 선 top_n 개를 길이 가중 평균한 축 기울기."""
    sel = lines[:top_n]
    if not sel:
        return None
    tot = sum(x["lenPx"] for x in sel)
    return round(sum(x["slope"] * x["lenPx"] for x in sel) / tot, 4)


def jacobian(px, py):
    """원본 px → 최종(room-base) px 변환의 국소 야코비안."""
    def tf(x, y):
        v = H_OPT @ np.array([x, y, 1.0])
        v1 = v[:2] / v[2]
        return np.array([600.0 + (v1[0] - 600.0) * S + TX, 400.0 + (v1[1] - 400.0) * S + TY])
    eps = 1.0
    p0 = tf(px, py); pxx = tf(px + eps, py); pyy = tf(px, py + eps)
    J = np.column_stack([(pxx - p0) / eps, (pyy - p0) / eps])
    sx = float(np.linalg.norm(J[:, 0])); sy = float(np.linalg.norm(J[:, 1]))
    return {"atSource": [px, py],
            "xScale": round(sx, 4), "yScale": round(sy, 4),
            "yOverX": round(sy / sx, 4), "verticalSqueezePct": round((1 - sy / sx) * 100, 1),
            "jacobian": [[round(float(v), 4) for v in row] for row in J]}


def slope_map(slope):
    """원본의 +slope / -slope 방향(등각 축)이 야코비안 뒤 어떤 기울기가 되는지."""
    out = {}
    for sgn in (1, -1):
        v = np.array([1.0, sgn * slope])
        def tf(x, y):
            vv = H_OPT @ np.array([x, y, 1.0]); v1 = vv[:2] / vv[2]
            return np.array([600.0 + (v1[0] - 600.0) * S + TX, 400.0 + (v1[1] - 400.0) * S + TY])
        p0 = tf(760, 500); p1 = tf(760 + v[0], 500 + v[1])
        w = p1 - p0
        out["+slope" if sgn > 0 else "-slope"] = round(float(w[1] / w[0]), 4)
    return out


def main():
    os.makedirs(EVID, exist_ok=True)
    src = load(SRC)
    base = load(BASE)
    res = {"generatedFrom": "tools/measure_ratio_v92.py",
           "source": {"path": "downloads/정밀한 디메트릭 오피스 정원 디오라마.png", "size": [src.shape[1], src.shape[0]],
                      "aspect": round(src.shape[1] / src.shape[0], 4)},
           "roomBase": {"path": "assets/v9/room-base.png", "size": [base.shape[1], base.shape[0]],
                        "aspect": round(base.shape[1] / base.shape[0], 4)},
           "appCanvas": {"attr": [1200, 800], "cssAspectInLayout": "1536/1024 = 1.5 (app/office.js layout())"}}

    # 1) 건물 실루엣 바운딩박스
    ms = silhouette_mask(src)
    mb = silhouette_mask(base)
    bs, bb = bbox_of(ms), bbox_of(mb)
    res["silhouette"] = {"source": bs, "roomBase": bb}
    res["silhouette"]["aspectChangePct"] = round((bb["aspectWperH"] / bs["aspectWperH"] - 1) * 100, 1)
    res["silhouette"]["widthScale"] = round(bb["w"] / bs["w"], 4)
    res["silhouette"]["heightScale"] = round(bb["h"] / bs["h"], 4)
    res["silhouette"]["heightVsWidthPct"] = round((bb["h"] / bs["h"]) / (bb["w"] / bs["w"]) * 100 - 100, 1)

    # 2) 등각 축 기울기 (AI 사무실 좌·우 뒷벽 바닥선)
    axis = {
        "source": {
            "aiLeftBack": weighted_slope(hough_roi(src, (700, 270, 1020, 540), -0.8, -0.3)),
            "aiRightBack": weighted_slope(hough_roi(src, (960, 250, 1470, 620), 0.3, 0.8)),
        },
        "roomBase": {
            "aiLeftBack": weighted_slope(hough_roi(base, (513, 210, 812, 462), -0.8, -0.3)),
            "aiRightBack": weighted_slope(hough_roi(base, (720, 198, 1134, 508), 0.3, 0.8)),
        },
    }
    axis["leftRatio"] = round(axis["roomBase"]["aiLeftBack"] / axis["source"]["aiLeftBack"], 4)
    axis["rightRatio"] = round(axis["roomBase"]["aiRightBack"] / axis["source"]["aiRightBack"], 4)
    axis["meanRatio"] = round((axis["leftRatio"] + axis["rightRatio"]) / 2, 4)
    axis["meanSlopeReductionPct"] = round((1 - axis["meanRatio"]) * 100, 1)
    res["isoAxisSlopes"] = axis

    # 3) 호모그래피 국소 배율 (원본 px → 최종 px)
    res["homography"] = {
        "S_v1ToFinal": S,
        "translateFinalPx": [TX, TY],
        "jacobianAt": {
            "ceoRoom": jacobian(430, 330),
            "center": jacobian(760, 500),
            "aiOffice": jacobian(1050, 500),
            "garden": jacobian(770, 860),
        },
        "slopeMappingFromCenter": {"src0.55": slope_map(0.55), "src0.605": slope_map(0.605)},
    }

    # 4) 나란히 비교 이미지
    H = 520
    def fit(im):
        h, w = im.shape[:2]
        return Image.fromarray(im).resize((int(round(w * H / h)), H), Image.LANCZOS)
    a, b = fit(src), fit(base)
    pad = 18
    label_h = 40
    W = a.width + b.width + pad * 3
    canvas = Image.new("RGB", (W, H + label_h + pad * 2), (250, 246, 238))
    canvas.paste(a, (pad, pad + label_h))
    canvas.paste(b, (pad * 2 + a.width, pad + label_h))
    d = ImageDraw.Draw(canvas)
    d.text((pad, 16), "SOURCE 1536x1024 - silhouette %dx%d (W/H %.3f)" % (bs["w"], bs["h"], bs["aspectWperH"]), fill=(60, 45, 25))
    d.text((pad * 2 + a.width, 16), "room-base 1200x800 (2:1 homography) - silhouette %dx%d (W/H %.3f)" % (bb["w"], bb["h"], bb["aspectWperH"]), fill=(60, 45, 25))
    out_png = os.path.join(EVID, "ratio-source-vs-roombase-v92.png")
    canvas.save(out_png)
    res["evidenceImage"] = "qa/evidence/ratio-source-vs-roombase-v92.png"

    with open(os.path.join(EVID, "ratio-measurement-v92.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

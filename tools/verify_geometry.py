#!/usr/bin/env python3
"""D3 geometry verification — guide image, room-base, furniture part, actor anchors.
Writes qa/evidence/geometry-verification.json and prints a summary.
"""
import json
import math
import os
import numpy as np
import cv2
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "qa/evidence/geometry-verification.json")
LOCK = {
    "corners": {"L": [24, 442], "T": [600, 154], "R": [1176, 442], "B": [600, 730]},
    "slopes": {"+x": 0.5, "-y": -0.5},
}


def hough_lines(mask, min_len=120, max_gap=6):
    edges = cv2.Canny(mask, 40, 120)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 3600, threshold=80, minLineLength=min_len, maxLineGap=max_gap)
    out = []
    if lines is None:
        return out
    for l in np.asarray(lines).reshape(-1, 4):
        x1, y1, x2, y2 = [float(v) for v in l]
        dx, dy = x2 - x1, y2 - y1
        if dx == 0:
            continue
        s = dy / dx
        L = math.hypot(dx, dy)
        out.append((L, s, x1, y1, x2, y2))
    return out


def slope_stats(lines):
    pos = [l for l in lines if 0.3 < l[1] < 0.7]
    neg = [l for l in lines if -0.7 < l[1] < -0.3]
    def wmean(ls):
        if not ls:
            return None
        return sum(l[0] * l[1] for l in ls) / sum(l[0] for l in ls)
    return {"+x": wmean(pos), "-y": wmean(neg), "nPos": len(pos), "nNeg": len(neg)}


def fitline(pts):
    x = pts[:, 0]; y = pts[:, 1]
    A = np.vstack([x, np.ones_like(x)]).T
    m, b = np.linalg.lstsq(A, y, rcond=None)[0]
    return m, b


def main():
    report = {}

    # ---------------- 1. guide image ----------------
    g = np.array(Image.open(os.path.join(ROOT, "assets/v9/guide/2to1-grid-guide.png")).convert("RGB")).astype(int)
    # floor border is dark brown (74,62,46); mask restricted to the floor diamond neighbourhood
    dark = (abs(g[..., 0] - 74) < 30) & (abs(g[..., 1] - 62) < 30) & (abs(g[..., 2] - 46) < 30)
    yy, xx = np.mgrid[0:800, 0:1200]
    # grid coordinates of each pixel (locked projection, z=0)
    u = (xx - 600) / 32.0
    v = (yy - 154) / 16.0
    gx = (v + u) / 2.0
    gy = (v - u) / 2.0
    near_floor = (gx > -0.6) & (gx < 18.6) & (gy > -0.6) & (gy < 18.6)
    mask = ((dark & near_floor).astype(np.uint8) * 255)
    lines = hough_lines(mask, min_len=260, max_gap=5)
    def classify(lines):
        fam = {"TR": [], "BL": [], "TL": [], "BR": []}
        for L, s_, x1, y1, x2, y2 in lines:
            mx = (x1 + x2) / 2; my = (y1 + y2) / 2
            if abs(s_) < 0.2 or abs(s_) > 0.8:
                continue
            # y at x=600 on this segment's line
            y600 = my + s_ * (600 - mx)
            if s_ > 0:
                fam["TR" if y600 < 450 else "BL"].append((L, s_, x1, y1, x2, y2))
            else:
                fam["TL" if y600 < 450 else "BR"].append((L, s_, x1, y1, x2, y2))
        return fam
    fam = classify(lines)
    st = slope_stats(lines)
    fitted = {}
    for k, ls in fam.items():
        pts = []
        for L, s_, x1, y1, x2, y2 in ls:
            pts.append([x1, y1]); pts.append([x2, y2])
        if len(pts) >= 4:
            fitted[k] = fitline(np.array(pts))
    corners = {}
    def inter(a, b):
        (m1, b1), (m2, b2) = a, b
        x = (b2 - b1) / (m1 - m2)
        return [float(x), float(m1 * x + b1)]
    corner_err = {}
    if all(k in fitted for k in ("TR", "BL", "TL", "BR")):
        corners = {
            "L": inter(fitted["BL"], fitted["TL"]),
            "T": inter(fitted["TL"], fitted["TR"]),
            "R": inter(fitted["TR"], fitted["BR"]),
            "B": inter(fitted["BR"], fitted["BL"]),
        }
        for k, p in corners.items():
            t = LOCK["corners"][k]
            corner_err[k] = {"measured": [round(p[0], 2), round(p[1], 2)], "locked": t,
                             "errorPx": round(float(math.hypot(p[0] - t[0], p[1] - t[1])), 2)}
    # mean fitted slopes per axis (from the 4 border line families)
    slope_fit_pos = []
    slope_fit_neg = []
    if "TR" in fitted and "BL" in fitted:
        slope_fit_pos = [fitted["TR"][0], fitted["BL"][0]]
    if "TL" in fitted and "BR" in fitted:
        slope_fit_neg = [fitted["TL"][0], fitted["BR"][0]]
    mean_pos = float(np.mean(slope_fit_pos)) if slope_fit_pos else (st["+x"])
    mean_neg = float(np.mean(slope_fit_neg)) if slope_fit_neg else (st["-y"])
    guide_report = {
        "slopePlusX": round(mean_pos, 4), "slopeMinusY": round(mean_neg, 4),
        "fittedSlopes": {k: round(v[0], 4) for k, v in fitted.items()},
        "slopeTolerance": 0.03,
        "slopePass": bool(abs(mean_pos - 0.5) <= 0.03 and abs(mean_neg + 0.5) <= 0.03),
        "corners": corner_err,
        "maxCornerErrorPx": round(max((v["errorPx"] for v in corner_err.values()), default=None), 2) if corner_err else None,
        "cornerPass": bool(corner_err and max(v["errorPx"] for v in corner_err.values()) <= 3.0),
        "nSegments": {"pos": st["nPos"], "neg": st["nNeg"],
                      "TR": len(fam["TR"]), "BL": len(fam["BL"]), "TL": len(fam["TL"]), "BR": len(fam["BR"])},
    }
    guide_report["pass"] = guide_report["slopePass"] and guide_report["cornerPass"]
    report["guide"] = guide_report

    # ---------------- 2. room base ----------------
    with open(os.path.join(ROOT, "docs/room-geometry.json"), encoding="utf-8") as f:
        rg = json.load(f)
    report["roomBase"] = {
        "lines": rg["lines"], "corners": rg["corners"],
        "maxErrorPx": rg["maxErrorPx"], "pass": rg["pass"], "tolerancePx": 3.0,
        "method": rg.get("method"),
    }

    # ---------------- 3. furniture part geometry (desk-top diamond) ----------------
    im = Image.open(os.path.join(ROOT, "assets/v9/furniture/desk-a/desk-top.png")).convert("RGBA")
    a = np.array(im).astype(int)
    R, G, B, A = a[..., 0], a[..., 1], a[..., 2], a[..., 3]
    top_face = (A > 200) & (R > 228) & (G > 185) & (G < 235) & (B > 125) & (B < 190)
    alpha_ok = A > 128
    Hh, Ww = A.shape
    def sample_bool(maskarr, x, y):
        xi, yi = int(round(x)), int(round(y))
        if xi < 0 or yi < 0 or xi >= Ww or yi >= Hh:
            return False
        return bool(maskarr[yi, xi])
    exp = {"T": [144.0, 142.0], "R": [208.0, 174.0], "B": [176.0, 190.0], "L": [112.0, 158.0]}
    centroid = (176.0, 166.0)
    edges = {"TR": ("T", "R"), "BR": ("R", "B"), "BL": ("B", "L"), "TL": ("L", "T")}
    edge_lines = {}
    edge_dev = {}
    meas = {}
    for name, (ka, kb) in edges.items():
        p0 = np.array(exp[ka]); p1 = np.array(exp[kb])
        d = p1 - p0
        L = np.linalg.norm(d)
        n = np.array([d[1], -d[0]]) / L
        mid = (p0 + p1) / 2
        if np.dot(n, mid - np.array(centroid)) < 0:
            n = -n  # outward
        # inside test: for top silhouette edges use alpha; for inner lower edges use bright top-face colour
        use_alpha_only = name in ("TR", "TL")
        pts = []
        for t in np.linspace(0.14, 0.86, 37):
            base = p0 + t * d
            prev_in = None
            boundary_s = None
            for sdist in np.arange(-4.0, 4.01, 0.25):
                q = base + n * sdist
                inside = sample_bool(alpha_ok, q[0], q[1]) and (True if use_alpha_only else sample_bool(top_face, q[0], q[1]))
                if prev_in is True and not inside:
                    boundary_s = sdist - 0.125
                    break
                prev_in = inside
            if boundary_s is not None and -3.8 < boundary_s < 3.8:
                pts.append(base + n * boundary_s)
        if len(pts) >= 8:
            pts = np.array(pts)
            m_, b_ = fitline(pts)
            # robust refit: drop outliers (>1.2 px perpendicular residual)
            res = np.abs(pts[:, 1] - (m_ * pts[:, 0] + b_)) / math.sqrt(1 + m_ * m_)
            keep = pts[res <= 1.2]
            if len(keep) >= 8:
                pts = keep
                m_, b_ = fitline(pts)
            edge_lines[name] = (m_, b_)
            # perpendicular deviation from expected line through p0,p1
            exp_n = n
            dev = np.abs((pts - p0) @ exp_n)
            edge_dev[name] = {"meanPx": round(float(dev.mean()), 2), "maxPx": round(float(dev.max()), 2),
                              "n": int(len(pts)), "slope": round(float(m_), 4)}
    if all(k in edge_lines for k in ("TR", "BR", "BL", "TL")):
        meas = {
            "L": inter(edge_lines["BL"], edge_lines["TL"]),
            "T": inter(edge_lines["TL"], edge_lines["TR"]),
            "R": inter(edge_lines["TR"], edge_lines["BR"]),
            "B": inter(edge_lines["BR"], edge_lines["BL"]),
        }
    part_err = {}
    for k in "TRBL":
        if k in meas:
            part_err[k] = round(float(math.hypot(meas[k][0] - exp[k][0], meas[k][1] - exp[k][1])), 2)
    pslopes = {k: round(v[0], 4) for k, v in edge_lines.items()}
    max_dev = max((v["maxPx"] for v in edge_dev.values()), default=None)
    slope_ok = bool(pslopes) and all(abs(abs(v) - 0.5) <= 0.03 for v in pslopes.values())
    report["deskTopPart"] = {
        "measuredCorners": {k: [round(v[0], 2), round(v[1], 2)] for k, v in meas.items()},
        "expectedCorners": exp, "cornerErrorPx": part_err,
        "maxCornerErrorPx": max(part_err.values()) if part_err else None,
        "slopes": pslopes, "edgeDeviation": edge_dev, "maxEdgeDeviationPx": max_dev,
        "slopePass": slope_ok,
        "pass": bool(part_err and max(part_err.values()) <= 3.0 and slope_ok and max_dev is not None and max_dev <= 3.0),
    }

    # ---------------- 4. actor anchors ----------------
    with open(os.path.join(ROOT, "docs/asset-measurements.json"), encoding="utf-8") as f:
        am = json.load(f)["actorMeasurements"]
    idle = am["idle"]; walk = am["walk"]; sit = am["sit"]
    actor_report = {
        "idle": {"topRow": idle["topRow"], "lastOpaqueRow": idle["lastOpaqueRow"], "heightPx": idle["heightPx"],
                 "centerX": idle["centerX"], "footAnchor": idle["frame"]["anchorPx"],
                 "pass": idle["topRow"] == 39 and idle["lastOpaqueRow"] == 242 and idle["heightPx"] == 204 and abs(idle["centerX"] - 127.5) <= 1.0},
        "walk": {"frames": walk["frameCount"], "topRows": walk["topRows"], "topShakePx": walk["topShakePx"],
                 "bottomRows": walk["bottomRows"], "anchorPx": walk["anchorPx"],
                 "pass": walk["topShakePx"] <= 2 and all(b == 242 for b in walk["bottomRows"])},
        "sit": {"topRow": sit["topRow"], "lastOpaqueRow": sit["lastOpaqueRow"], "anchorPx": sit["anchorPx"],
                "measured": sit.get("measured", False),
                "pass": sit["anchorPx"][0] == 128 and sit["lastOpaqueRow"] + 1 == sit["anchorPx"][1] and sit.get("measured", False)},
    }
    actor_report["pass"] = all(actor_report[k]["pass"] for k in ("idle", "walk", "sit"))
    report["actor"] = actor_report

    report["allPass"] = bool(guide_report["pass"] and report["roomBase"]["pass"] and
                             report["deskTopPart"]["pass"] and actor_report["pass"])

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("allPass:", report["allPass"])
    if not report["allPass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

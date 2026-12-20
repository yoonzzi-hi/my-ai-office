#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — 벽·문 가림 파츠 월드 기하 메타 적용 (2026-12-20 3사 취합안).

벽/문 cutout 파츠( wallOccluder )의 알파 마스크에서 벽 밑변(월드 타일 좌표)을 읽어
  variant.wall  = { axis:'x'|'y', line, s0, s1, thickness }
  variant.portal = { half, alongPad }   (문 아치 2종)
  part.bounds   = 실제 벽 footprint (월드 전역 확장 폐기)
를 data/v9/furniture-catalog.json 에 기록한다.

- axis='y' 벽: x=line 고정, y ∈ [s0, s1] 구간. '+' 방향(더 큰 좌표)이 카메라 쪽.
- axis='x' 벽: y=line 고정, x ∈ [s0, s1] 구간.

Usage: python3 tools/apply_wall_meta.py [--check]
"""
import json
import os
import sys

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAT = os.path.join(ROOT, "data/v9/furniture-catalog.json")
MAP = os.path.join(ROOT, "data/v9/map.json")
DOORS = {"door-entrance", "door-ai"}
WALL_THICKNESS = 0.25
PORTAL_HALF = 0.5
PORTAL_ALONG_PAD = 0.5


def main():
    check = "--check" in sys.argv
    cat = json.load(open(CAT, encoding="utf-8"))
    mp = json.load(open(MAP, encoding="utf-8"))
    proj = mp["projection"]
    oX, oY, tW, tH = proj["originX"], proj["originY"], proj["tileW"], proj["tileH"]

    def to_screen(x, y):
        return (oX + (x - y) * tW / 2.0, oY + (x + y) * tH / 2.0)

    def to_grid(sx, sy):
        u = (sx - oX) / (tW / 2.0)
        v = (sy - oY) / (tH / 2.0)
        return ((v + u) / 2.0, (v - u) / 2.0)

    insts = {i["defId"]: i for i in mp["furniture"]}
    out = {}
    for d in cat["defs"]:
        v = d["variants"]["SW"]
        if not v.get("wallOccluder"):
            continue
        inst = insts.get(d["id"])
        if not inst:
            print("skip (no instance):", d["id"])
            continue
        part = v["parts"][0]
        img = Image.open(os.path.join(ROOT, part["src"])).convert("RGBA")
        a = np.array(img)[:, :, 3]
        ax, ay = to_screen(inst["x"] + part["local"]["x"], inst["y"] + part["local"]["y"])
        dx = ax - part["anchorPx"]["x"]
        dy = ay - part["anchorPx"]["y"]
        pts = []
        for xx in range(a.shape[1]):
            col = np.where(a[:, xx] > 16)[0]
            if len(col) == 0:
                continue
            pts.append(to_grid(dx + xx, dy + col.max()))
        us = np.array([p[0] for p in pts])
        vs = np.array([p[1] for p in pts])
        axis = "x" if np.std(vs) < np.std(us) else "y"
        if axis == "x":
            line = float(np.median(vs)); s0 = float(us.min()); s1 = float(us.max())
        else:
            line = float(np.median(us)); s0 = float(vs.min()); s1 = float(vs.max())
        wall = {"axis": axis, "line": round(line, 2), "s0": round(s0, 2), "s1": round(s1, 2),
                "thickness": WALL_THICKNESS}
        if not check:
            v["wall"] = wall
            if d["id"] in DOORS:
                v["portal"] = {"half": PORTAL_HALF, "alongPad": PORTAL_ALONG_PAD}
            # bounds: 실제 footprint (인스턴스 기준 상대 좌표)
            if axis == "x":
                bx0, bx1 = s0 - inst["x"], s1 - inst["x"]
                by0, by1 = line - inst["y"] - WALL_THICKNESS, line - inst["y"] + WALL_THICKNESS
            else:
                by0, by1 = s0 - inst["y"], s1 - inst["y"]
                bx0, bx1 = line - inst["x"] - WALL_THICKNESS, line - inst["x"] + WALL_THICKNESS
            for p in v["parts"]:
                p["bounds"] = {"minX": round(bx0, 2), "maxX": round(bx1, 2),
                               "minY": round(by0, 2), "maxY": round(by1, 2), "minZ": 0.0, "maxZ": 2.0}
        out[d["id"]] = wall
    for k, w in out.items():
        print(f"{k:14s} axis={w['axis']} line={w['line']:.2f} s=[{w['s0']:.2f},{w['s1']:.2f}]")
    if not check:
        cat["catalogVersion"] = "v9-catalog-009"
        with open(CAT, "w", encoding="utf-8") as fh:
            json.dump(cat, fh, ensure_ascii=False, indent=1)
            fh.write("\n")
        print("updated", CAT, "catalogVersion", cat["catalogVersion"], "walls", len(out))


if __name__ == "__main__":
    main()

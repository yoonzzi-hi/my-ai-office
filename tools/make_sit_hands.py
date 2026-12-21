#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — 착석 캐릭터 손 전용 시트(sit_hands.png) 생성 (2026-12-21).

GPT 최종 승인안(2026-12-21, 3사 취합: 제미나이·클로드 → GPT 승인)에 따라:
  - 원본 sit.png(1024×256 = 256×256 셀 × 4프레임)는 수정하지 않는다.
  - tools/hand_masks.json 의 프레임별 손(leftHand/rightHand)·발(feet) 폴리곤으로
    각 프레임에서 양손 알파만 남긴 sit_hands.png 를 8명 전부에 대해 만든다.
  - 마스크: 폴리곤을 4배 슈퍼샘플링으로 래스터화 → 경계 안쪽 1.0px Feather(거리 기반) →
    원본 알파와 곱하고 → 발 폴리곤 픽셀은 Feather 후에도 다시 알파 0.
  - 좌표 이동·확대 없음. 추가 접촉 그림자 없음. RGB 는 원본 그대로.

산출:
  - assets/v9/actors/<actorId>/sit_hands.png   (8장, 1024×256 RGBA)
  - docs/sit-hands-report.json                 (프레임별 손 면적·중심·bbox, 손∩발 교집합 0)

Usage: python3 tools/make_sit_hands.py
"""
import json
import os

import cv2
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ACT = os.path.join(ROOT, "assets/v9/actors")
TOOLS = os.path.join(ROOT, "tools")
DOCS = os.path.join(ROOT, "docs")
CELL = 256
SIT_FRAMES = 4
SS = 4  # supersample

# (2026-12-21 2차 정밀 보정) 손 마스크 안에 섞여 들아온 복장·소품 픽셀만 뺄새 — 캐릭터별 색 규칙.
# GPT 2차 판정: "손 이외의 몸통·발·복장 픽셀 포함 여부 확인 → 필요한 부분만 정밀 수정".
#   gemini : 보라 스카프(B>R) · 노란 별/망토(R>200,G>150,B<120)
#   claude : 주황 넥타이(R>190,G<140,B<95)의 손 앞발 경계 잔여 픽셀
#   grok   : 어두운 갈색 벨트 잔여 픽셀(R<170,G<110,B<95)
def nonhand_color_mask(actor_id, r, g, b):
    if actor_id == "gemini":
        return (b > r + 8) | ((r > 200) & (g > 150) & (b < 120))
    if actor_id == "claude":
        return (r > 190) & (g < 140) & (b < 95)
    if actor_id == "grok":
        return (r < 170) & (g < 110) & (b < 95)
    return None



def rasterize(polys, ss=SS):
    """polygons(셀 로컬 px) -> 256×256 uint8 (0/255) via supersampling."""
    big = np.zeros((CELL * ss, CELL * ss), np.uint8)
    for poly in polys:
        pts = np.round(np.array(poly, dtype=np.float32) * ss).astype(np.int32)
        cv2.fillPoly(big, [pts], 255)
    return cv2.resize(big, (CELL, CELL), interpolation=cv2.INTER_AREA)


def inward_feather(mask_u8, feather_px):
    """경계에서 안쪽으로 feather_px 구간만큼 0→1 로 차오르는 알파(0..1)."""
    if feather_px <= 0:
        return (mask_u8 > 127).astype(np.float32)
    binm = (mask_u8 > 127).astype(np.uint8)
    dist = cv2.distanceTransform(binm, cv2.DIST_L2, 5)  # px, inside distance
    return np.clip(dist / float(feather_px), 0.0, 1.0)


def main():
    cfg = json.load(open(os.path.join(TOOLS, "hand_masks.json"), encoding="utf-8"))
    feather = float(cfg.get("featherPx", 1.0))
    report = {"generatedBy": "tools/make_sit_hands.py", "featherPx": feather, "actors": {}}
    ok_all = True
    for actor_id, adef in cfg["actors"].items():
        sit_path = os.path.join(ACT, actor_id, "sit.png")
        sit = np.array(Image.open(sit_path).convert("RGBA"))  # (256, 1024, 4)
        out = np.zeros_like(sit)
        a_rep = {"frames": {}}
        for f in range(SIT_FRAMES):
            fr = adef["frames"][str(f)]
            cell = sit[:, f * CELL:(f + 1) * CELL, :]
            hand_l = rasterize([fr["leftHand"]])
            hand_r = rasterize([fr["rightHand"]])
            hand_u = np.maximum(hand_l, hand_r)
            feet_u = rasterize(fr.get("feet", []))
            m_alpha = inward_feather(hand_u, feather)
            feet_bin = cv2.dilate((feet_u > 8).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0   # 발 경계 AA·1px 여유까지 0 처리
            # 손 알파 = 원본 알파 × 마스크 알파, 발 폴리곤은 Feather 후에도 0
            a = cell[..., 3].astype(np.float32) * m_alpha
            a[feet_bin] = 0.0
            out_cell = cell.copy()
            out_cell[..., 3] = np.clip(np.round(a), 0, 255).astype(np.uint8)
            rr = out_cell[..., 0].astype(np.int32)
            gg = out_cell[..., 1].astype(np.int32)
            bb = out_cell[..., 2].astype(np.int32)
            rule = nonhand_color_mask(actor_id, rr, gg, bb)
            if rule is not None:
                out_cell[..., 3][rule & (out_cell[..., 3] > 0)] = 0
            out[:, f * CELL:(f + 1) * CELL, :] = out_cell
            # 프레임별 검사·기록
            al = out_cell[..., 3].astype(np.float32)
            inter = int(np.sum((al > 0) & feet_bin))
            ys, xs = np.where(al > 0)
            wsum = float(al.sum())
            cx = float((xs * al[ys, xs]).sum() / wsum) if wsum > 0 else 0.0
            cy = float((ys * al[ys, xs]).sum() / wsum) if wsum > 0 else 0.0
            left_sum = float((al * (hand_l.astype(np.float32) / 255.0) * (1 - hand_r.astype(np.float32) / 255.0)).sum())
            right_sum = float((al * (hand_r.astype(np.float32) / 255.0) * (1 - hand_l.astype(np.float32) / 255.0)).sum())
            a_rep["frames"][str(f)] = {
                "alphaSum": round(wsum, 1),
                "pxCount": int((al > 16).sum()),
                "leftAlphaSum": round(left_sum, 1),
                "rightAlphaSum": round(right_sum, 1),
                "bbox": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())] if len(xs) else None,
                "centerPx": [round(cx, 1), round(cy, 1)],
                "feetIntersectionPx": inter,
                "handPolyPx": int((hand_u > 127).sum()),
            }
            if inter != 0:
                ok_all = False
        dst = os.path.join(ACT, actor_id, "sit_hands.png")
        Image.fromarray(out, "RGBA").save(dst)
        a_rep["saved"] = os.path.relpath(dst, ROOT)
        a_rep["size"] = [int(out.shape[1]), int(out.shape[0])]
        report["actors"][actor_id] = a_rep
        t = a_rep["frames"]["0"]
        print(actor_id, "saved", dst, "frame0 alphaSum", t["alphaSum"], "px", t["pxCount"],
              "center", t["centerPx"], "bbox", t["bbox"], "feet∩", t["feetIntersectionPx"])
    report["allOk"] = ok_all
    os.makedirs(DOCS, exist_ok=True)
    json.dump(report, open(os.path.join(DOCS, "sit-hands-report.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("allOk", ok_all)


if __name__ == "__main__":
    main()

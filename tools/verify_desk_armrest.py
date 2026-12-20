#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — 책상 파츠 잔여 의자 팔걸이 픽셀 제거 검증 (2026-12-20).

사용자 실기기 피드백(2026-12-20, 실기기 캡처 빨간 동그라미 — 피클 오른손 위):
    "내가 보내준 사진속 빨간 동그라미 안을 보면 의자 팔걸이가 작게 보이고있어 수정해줘"

원인: AI 책상 6종·대표실 책상 2종의 의자 왼쪽 팔걸이 훅이 chair_poly 밖으로 튀어나와 desk 파츠에 섞였고,
      desk 파츠는 착석 배우보다 나중(위)에 그려지므로 훅 조각이 캐릭터 손·팔 위로 보였다.
수정: tools/make_room_v92.py AI_DESK_ARM_SPANS / CEO_DESK_ARM_SPANS — 훅 픽셀을 desk.png 에서 빼고
      chair-back.png(배우 뒤 레이어)로 귀속. desk.png 의 본체와 떨어진 작은 잔여 조각(<400px)도 제거.

정적 검증(8개 책상 전수):
  deskArmLeakPx  : 훅 영역 안에서 배경(초록)이 아닌 픽셀 중 desk.png 알파>40 인 수 → 0 이어야 한다
  chairBackHookPx: 훅 영역 픽셀 중 chair-back.png 알파>40 인 수 == 훅 영역 픽셀 수(전부 의자 파츠로 귀속)
  smallStrays    : desk.png 에서 본체와 떨어진 400px 미만 연결성분 수 → 0
  sw / manifest  : sw.js BUILD == data/v9/cache-manifest.json build · 97 files

Usage: python3 tools/verify_desk_armrest.py        (qa/evidence/desk-armrest-check.json 생성)
"""
import json
import os
import re
import sys

import cv2
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import make_room_v92 as M  # noqa: E402

DESK_DEFS = ["desk-ai-1", "desk-ai-2", "desk-ai-3", "desk-ai-4", "desk-ai-5", "desk-ai-6",
             "desk-ceo-1", "desk-ceo-2"]


def arm_spans(def_id):
    return M.AI_DESK_ARM_SPANS.get(def_id) or M.CEO_DESK_ARM_SPANS.get(def_id) or []


def check_desk(def_id, base_rgb, assets_dir):
    d = os.path.join(assets_dir, "v9/furniture", def_id)
    desk = np.array(Image.open(os.path.join(d, "desk.png")).convert("RGBA"))
    cback = np.array(Image.open(os.path.join(d, "chair-back.png")).convert("RGBA"))
    crop = [t[1] for t in M.AI_DESKS if t[0] == def_id]
    crop = crop[0] if crop else [t[1] for t in M.CEO_DESKS if t[0] == def_id][0]
    fx0, fy0, fx1, fy1 = M.crop_final_box(crop)
    w, h = fx1 - fx0, fy1 - fy0
    sub = base_rgb[fy0:fy1, fx0:fx1].astype(int)
    R, G, B = sub[..., 0], sub[..., 1], sub[..., 2]
    green = (G >= R - 25) & (G > B + 40) & (G > 100) & (B < 115)
    fg = ~green
    spans = arm_spans(def_id)
    zone = np.zeros((h, w), bool)
    for (yy, xa, xb) in spans:
        if 0 <= yy < h:
            zone[yy, max(0, xa):min(w, xb + 1)] = True
    hook_fg = zone & fg
    leak = int((desk[..., 3][hook_fg] > 40).sum())
    back = int((cback[..., 3][zone] > 40).sum())
    a = (desk[..., 3] > 40).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(a, 8)
    areas = sorted([int(stats[i, cv2.CC_STAT_AREA]) for i in range(1, n)], reverse=True)
    small = [x for x in areas if x < 400]
    return {
        "defId": def_id,
        "size": [w, h],
        "hookZonePx": int(zone.sum()),
        "hookFgPx": int(hook_fg.sum()),
        "deskArmLeakPx": leak,
        "chairBackHookPx": back,
        "deskComponents": areas,
        "smallStrays": len(small),
        "pass": leak == 0 and back == int(zone.sum()) and len(small) == 0,
    }


def main():
    base_rgb = np.array(Image.open(os.path.join(ROOT, "assets/v9/room-base.png")).convert("RGB"))
    res = {}
    for did in DESK_DEFS:
        res[did] = check_desk(did, base_rgb, os.path.join(ROOT, "assets"))
    man = json.load(open(os.path.join(ROOT, "data/v9/cache-manifest.json"), encoding="utf-8"))
    swtxt = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()
    build = re.search(r"const BUILD = '([0-9a-f]+)'", swtxt).group(1)
    out = {
        "generatedFrom": "tools/verify_desk_armrest.py",
        "build": build,
        "manifestBuild": man["build"],
        "manifestFiles": len(man["files"]),
        "swMatch": build == man["build"],
        "desks": res,
        "ok": all(r["pass"] for r in res.values()) and build == man["build"] and len(man["files"]) == 97,
    }
    ev = os.path.join(ROOT, "qa/evidence")
    os.makedirs(ev, exist_ok=True)
    with open(os.path.join(ev, "desk-armrest-check.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    for did, r in res.items():
        print(f"{did:11s} hookZone {r['hookZonePx']:4d}  deskLeak {r['deskArmLeakPx']:3d}  chairBackHook {r['chairBackHookPx']:4d}"
              f"  smallStrays {r['smallStrays']}  comps {r['deskComponents']}  {'OK' if r['pass'] else 'FAIL'}")
    print("build", build, "manifest", man["build"], "files", len(man["files"]), "ok", out["ok"])
    if not out["ok"]:
        sys.exit(1)


if __name__ == "__main__":
    main()

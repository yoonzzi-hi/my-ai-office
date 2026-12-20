#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — 8개 책상에 키보드 파츠(keyboard-sw.png) 추가 (2026-12-20 3사 취합안).

- 신규 에셋 assets/v9/furniture/keyboard-sw.png (32×20, anchorPx [16,9], role keyboard) — 8석 공용
- 각 책상 def(desk-ai-1..6, desk-ceo-1..2)의 variants.SW에
    keyboardMountPx = [mx, my]  (desk PNG 좌상단 기준 키보드 상판 중심)
    parts[] += { id:'keyboard', src, size:[32,20], anchorPx:[16,9], local:{x,y,z:0}, role:'keyboard',
                 localOrder: desk.localOrder+1 = 31, bounds }
    order  = ["chair-back","chair-seat","actor:seat_1","desk","keyboard"]

초기 좌표(제미나이 제안 [54,46]/[89,56] 에서 실측 손 위치 기준으로 미세 조정): AI [46,43] · 대표실 [104,46]/[100,48].
책상마다 다른 desk PNG 크롭에 맞춰 필요하면 KEYBOARD_MOUNT_PX 로 미세 조정한다.

Usage: python3 tools/apply_desk_keyboard.py
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAT = os.path.join(ROOT, "data/v9/furniture-catalog.json")
MAP = os.path.join(ROOT, "data/v9/map.json")
KB_SRC = "assets/v9/furniture/keyboard-sw.png"
KB_SIZE = [32, 20]
KB_ANCHOR = [16, 9]
KB_MOUNT_PX = {
    # desk PNG 좌상단 기준 키보드 상판 중심 (px)
    "desk-ai-1": [46, 43], "desk-ai-2": [46, 43], "desk-ai-3": [46, 43],
    "desk-ai-4": [46, 43], "desk-ai-5": [46, 43], "desk-ai-6": [46, 43],
    "desk-ceo-1": [104, 46], "desk-ceo-2": [100, 48],
}
ORDER = ["chair-back", "chair-seat", "actor:seat_1", "desk", "keyboard"]


def main():
    cat = json.load(open(CAT, encoding="utf-8"))
    mp = json.load(open(MAP, encoding="utf-8"))
    proj = mp["projection"]
    oX, oY, tW, tH = proj["originX"], proj["originY"], proj["tileW"], proj["tileH"]

    def to_screen(x, y, z=0.0):
        return (oX + (x - y) * tW / 2.0, oY + (x + y) * tH / 2.0 - z * proj.get("heightPxPerUnit", 96))

    def to_grid(sx, sy):
        u = (sx - oX) / (tW / 2.0)
        v = (sy - oY) / (tH / 2.0)
        return ((v + u) / 2.0, (v - u) / 2.0)

    insts = {i["defId"]: i for i in mp["furniture"]}
    n = 0
    for d in cat["defs"]:
        did = d["id"]
        if not did.startswith("desk-ai-") and not did.startswith("desk-ceo-"):
            continue
        v = d["variants"]["SW"]
        parts = {p["id"]: p for p in v["parts"]}
        if "keyboard" in parts:
            v["parts"] = [p for p in v["parts"] if p["id"] != "keyboard"]
        desk = parts["desk"]
        inst = insts[did]
        anchorS = to_screen(inst["x"] + desk["local"]["x"], inst["y"] + desk["local"]["y"], desk["local"].get("z", 0))
        deskRect = (anchorS[0] - desk["anchorPx"]["x"], anchorS[1] - desk["anchorPx"]["y"])
        mount = KB_MOUNT_PX[did]
        kbAnchorS = (deskRect[0] + mount[0] + KB_ANCHOR[0], deskRect[1] + mount[1] + KB_ANCHOR[1])
        kx, ky = to_grid(*kbAnchorS)
        local = {"x": round(kx - inst["x"], 4), "y": round(ky - inst["y"], 4), "z": 0}
        # bounds: 상판 중심 ±0.35타일
        bx0, bx1 = kx - inst["x"] - 0.35, kx - inst["x"] + 0.35
        by0, by1 = ky - inst["y"] - 0.25, ky - inst["y"] + 0.25
        kb = {
            "id": "keyboard", "src": KB_SRC, "size": {"w": KB_SIZE[0], "h": KB_SIZE[1]},
            "anchorPx": {"x": KB_ANCHOR[0], "y": KB_ANCHOR[1]}, "local": local,
            "role": "keyboard", "localOrder": (desk.get("localOrder", 30) + 1),
            "bounds": {"minX": round(bx0, 2), "maxX": round(bx1, 2), "minY": round(by0, 2),
                       "maxY": round(by1, 2), "minZ": 0.0, "maxZ": 1.35},
            "note": "타이핑용 키보드(8석 공용 keyboard-sw.png). desk 다음(배우 앞) 레이어.",
        }
        v["parts"].append(kb)
        v["order"] = ORDER
        v["keyboardMountPx"] = mount
        n += 1
        print(f"{did:11s} mount={mount} local={local}")
    cat["catalogVersion"] = "v9-catalog-010"
    with open(CAT, "w", encoding="utf-8") as fh:
        json.dump(cat, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    print("updated desks", n, "catalogVersion", cat["catalogVersion"])


if __name__ == "__main__":
    main()

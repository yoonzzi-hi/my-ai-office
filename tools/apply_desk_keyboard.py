#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — 8개 책상 키보드 위치·레이어 + 모니터 가림 파츠 적용 (2026-12-21).

사용자 실기기 캡처(2026-12-21 07:17): "키보드가 모니터 뒷쪽으로 가려져서 들어가야 하는데
전혀 이상한 곳에 위치하고 있어".

원인
  - 초기 적용(apply_desk_keyboard v1, 2026-12-20)에서 keyboardMountPx 를 "상판 중심"으로 정의해 놓고
    좌표 계산에서 anchorPx[16,9] 를 한 번 더 더해, 키보드가 A안 좌표 (62,52) — 책상 앞-오른쪽 모서리 —
    에 놓였다.
  - desk 파츠는 책상 상판+모니터 합성 그림 한 장이라, 키보드를 desk 다음에 그리면 모니터 위로 덮여 보인다.

수정
  - keyboardMountPx = 책상 파츠 PNG 좌상단 기준 "키보드 상판 중심" 그대로 사용(anchorPx 재가산 제거).
    새 좌표: 모니터 오른쪽 실루엣에 왼쪽 7px 가량이 걸리도록 모니터 오른끝 + 8px, 세로는 책상 상판
    뒤쪽 경계선(back edge) 바로 아래 — 캐릭터가 타이핑하는 손 바로 앞, 모니터 뒤 자리.
  - desk.png 에서 모니터 픽셀만 분리한 monitor 파츠(tools/repair_desk_top.py 가 생성)를 추가하고
    order = chair-back → chair-seat → actor:seat_1 → desk → keyboard → monitor.
    → actor 하체는 desk 가 가리고, keyboard 는 desk 위에 놓이되 monitor 가 그 위를 덮는다.

Usage: python3 tools/repair_desk_top.py && python3 tools/apply_desk_keyboard.py
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAT = os.path.join(ROOT, "data/v9/furniture-catalog.json")
MAP = os.path.join(ROOT, "data/v9/map.json")
KB_SRC = "assets/v9/furniture/keyboard-sw.png"
KB_SIZE = [32, 20]
KB_ANCHOR = [16, 9]
# 책상 파츠 PNG 좌상단 기준 키보드 상판 중심(px). 모니터 오른쪽 끝 + 8px, 상판 back edge 아래.
KB_MOUNT_PX = {
    "desk-ai-1": [54, 31], "desk-ai-2": [54, 31], "desk-ai-3": [54, 30],
    "desk-ai-4": [52, 30], "desk-ai-5": [53, 35], "desk-ai-6": [55, 32],
    "desk-ceo-1": [79, 43], "desk-ceo-2": [90, 43],
}
ORDER = ["chair-back", "chair-seat", "actor:seat_1", "desk", "keyboard", "monitor"]
# 좌석 착석 보정(px): 책상 상판 복원 후에도 상판 뒤쪽 경계선(back edge)이 오른쪽으로 기울어
# 캐릭터 오른쪽 발끝이 경계선 위로 몇 px 튀어나오는 책상이 있어(특히 AI 6석), 좌석 접점(contact)을
# 아래로 14px(대표실 2석은 10px/0px)·왼쪽으로 살짝 이동해 **발·다리 픽셀이 하나도 안 보이게** 맞췄다.
# (원래 chair → actor → desk 순서대로 가리지만, 기존 좌석 높이에서는 발끝 일부가 경계선 위로 보였다)
SEAT_FIT_PX = {
    "desk-ai-1": [-1, 15], "desk-ai-2": [-2, 14], "desk-ai-3": [-6, 13],
    "desk-ai-4": [-6, 15], "desk-ai-5": [-1, 14], "desk-ai-6": [-4, 15],
    "desk-ceo-1": [0, 0], "desk-ceo-2": [0, 11],
}
CATALOG_VERSION = "v9-catalog-011"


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
        v["parts"] = [p for p in v["parts"] if p["id"] not in ("keyboard", "monitor")]
        parts = {p["id"]: p for p in v["parts"]}
        desk = parts["desk"]
        inst = insts[did]
        anchorS = to_screen(inst["x"] + desk["local"]["x"], inst["y"] + desk["local"]["y"], desk["local"].get("z", 0))
        deskRect = (anchorS[0] - desk["anchorPx"]["x"], anchorS[1] - desk["anchorPx"]["y"])
        mx, my = KB_MOUNT_PX[did]
        # keyboardMountPx = 키보드 상판 중심(anchorPx) 그대로 — anchorPx 재가산 없음
        kbAnchorS = (deskRect[0] + mx, deskRect[1] + my)
        kx, ky = to_grid(*kbAnchorS)
        local = {"x": round(kx - inst["x"], 4), "y": round(ky - inst["y"], 4), "z": 0}
        # bounds 는 depth-DAG 의 교차 그룹 AABB 판정에만 쓰인다.
        #  키보드가 상판 위(뒤쪽)로 옮겨가면서 작은 자체 bounds 로는 서 있는 배우와의 AABB 간선이
        #  좌석 그룹 체인(chair → actor → desk → keyboard)과 사이클을 만들 수 있어(2026-12-21,
        #  벽 스캔에서 순환 17건) 책상(desk)과 같은 상자로 둔다 — 책상이 닿는 관계는 그대로 상속.
        kb = {
            "id": "keyboard", "src": KB_SRC, "size": {"w": KB_SIZE[0], "h": KB_SIZE[1]},
            "anchorPx": {"x": KB_ANCHOR[0], "y": KB_ANCHOR[1]}, "local": local,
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
        v["order"] = ORDER
        v["keyboardMountPx"] = [mx, my]
        sx, sy = SEAT_FIT_PX[did]
        if v.get("slots"):
            v["slots"][0]["pxOffset"] = {"x": sx, "y": sy}
        v["seatFitNote"] = ("좌석 착석 pxOffset — 책상 상판 back edge 아래로 발·다리 픽셀이 1px도 안 뜨도록"
                            " 하향(14px)·좌향 보정(apply_desk_keyboard.py SEAT_FIT_PX).")
        n += 1
        print(f"{did:11s} mount={mx,my} local={local}")
    cat["catalogVersion"] = CATALOG_VERSION
    with open(CAT, "w", encoding="utf-8") as fh:
        json.dump(cat, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    print("updated desks", n, "catalogVersion", cat["catalogVersion"])


if __name__ == "__main__":
    main()

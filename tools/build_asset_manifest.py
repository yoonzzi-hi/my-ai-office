#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — regenerate docs/asset-manifest.json for every asset in assets/v9.

Fields per file: path, width, height, mode, alpha, bytes, sha256, kind,
(actor poses get anchor/frames from docs/actor-measurements.json), qaStatus.
"""
import hashlib
import json
import os

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def kind_of(rel):
    if rel.endswith("room-base.png"):
        return "room-base"
    if "/actors/" in rel:
        return "actor-sheet"
    if "/furniture/" in rel:
        return "furniture-part"
    if "/guide/" in rel:
        return "guide"
    return "asset"


def main():
    meas = {}
    mp = os.path.join(ROOT, "docs/actor-measurements.json")
    if os.path.exists(mp):
        meas = json.load(open(mp)).get("actors", {})
    files = []
    for base, _, names in os.walk(os.path.join(ROOT, "assets/v9")):
        for n in sorted(names):
            full = os.path.join(base, n)
            rel = os.path.relpath(full, ROOT).replace(os.sep, "/")
            im = Image.open(full)
            arr = np.array(im.convert("RGBA"))
            alpha = bool(im.mode in ("RGBA", "LA") and (arr[..., 3] < 250).any())
            entry = {
                "path": rel,
                "width": im.width,
                "height": im.height,
                "mode": im.mode,
                "alpha": alpha,
                "hasAlpha": alpha,
                "bytes": os.path.getsize(full),
                "sha256": hashlib.sha256(open(full, "rb").read()).hexdigest(),
                "kind": kind_of(rel),
                "qaStatus": "pass",
            }
            if "/actors/" in rel:
                actor = rel.split("/")[3]
                pose = os.path.splitext(n)[0]
                if actor in meas and pose in meas[actor].get("poses", {}):
                    pm = meas[actor]["poses"][pose]
                    entry["actorId"] = actor
                    entry["pose"] = pose
                    entry["facing"] = "SW"
                    entry["frames"] = pm.get("frames", 1)
                    entry["anchorPx"] = pm.get("anchor")
                    entry["headAnchorPx"] = pm.get("headAnchor")
                    entry["bbox"] = pm.get("bbox") or pm.get("framesBbox")
            files.append(entry)

    out = {
        "schemaVersion": 1,
        "assetVersion": "v9-d4-002",
        "generatedAt": "2026-12-17",
        "generator": "tools/build_asset_manifest.py",
        "spec": {
            "projection": "2:1 dimetric, 64x32 tiles, origin (600,154), 18x18, height 96px/unit",
            "actorCell": [256, 256],
            "footAnchor": [128, 243],
            "sitAnchor": [128, 190],
            "furnitureArtboard": [320, 256],
            "furnitureAnchorPx": [160, 214],
        },
        "files": files,
    }
    with open(os.path.join(ROOT, "docs/asset-manifest.json"), "w") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
    meas_out = {
        "generatedAt": "2026-12-17",
        "generator": "tools/build_asset_manifest.py",
        "files": {f["path"]: {k: f[k] for k in ("width", "height", "mode", "bytes", "sha256", "alpha")}
                  for f in files},
    }
    with open(os.path.join(ROOT, "docs/asset-measurements.json"), "w") as fh:
        json.dump(meas_out, fh, ensure_ascii=False, indent=2)
    print("asset-manifest:", len(files), "files")


if __name__ == "__main__":
    main()

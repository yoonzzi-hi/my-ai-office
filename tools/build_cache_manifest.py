#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — build the service-worker precache manifest.

Lists only the files the v9 app actually loads (index, app module, engine modules,
data, v9 assets, icons, manifest, gas-adapter). Nothing from /chars/, bg-*.jpg,
/v4/ or masks.png can enter this list: they no longer exist in the tree.
"""
import hashlib
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CORE = [
    "index.html",
    "manifest.json",
    "gas-adapter.js",
    "app/office.js",
    "engine/projection.js",
    "engine/navigation.js",
    "engine/seat.js",
    "engine/depth-dag.js",
    "engine/loader.js",
    "engine/renderer.js",
    "data/v9/map.json",
    "data/v9/furniture-catalog.json",
    "data/v9/actors.json",
    "data/v9/environments.json",
    "icon-192.png",
    "icon-512.png",
]


def main():
    files = list(CORE)
    for base, _, names in os.walk(os.path.join(ROOT, "assets/v9")):
        for n in sorted(names):
            if n.startswith("."):
                continue
            rel = os.path.relpath(os.path.join(base, n), ROOT).replace(os.sep, "/")
            files.append(rel)
    missing = [f for f in files if not os.path.exists(os.path.join(ROOT, f))]
    if missing:
        raise SystemExit("missing files: " + ", ".join(missing))
    h = hashlib.sha256()
    for f in files:
        with open(os.path.join(ROOT, f), "rb") as fh:
            h.update(fh.read())
    # 서비스 워커(sw.js) 자체의 변경도 빌드에 반영한다. BUILD 줄은 해시에서 제외해
    # 스크립트를 다시 돌려도 같은 해시가 나오게 한다(순환 방지).
    with open(os.path.join(ROOT, "sw.js"), encoding="utf-8") as fh:
        sw_norm = re.sub(r"const BUILD = '[^']*';", "const BUILD = '<build>';", fh.read())
    h.update(sw_norm.encode("utf-8"))
    build = h.hexdigest()[:10]
    out = {"schemaVersion": 1, "build": build, "generatedFrom": "tools/build_cache_manifest.py", "files": files}
    with open(os.path.join(ROOT, "data/v9/cache-manifest.json"), "w") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print(f"manifest build {build} · {len(files)} files")


if __name__ == "__main__":
    main()

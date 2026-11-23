# -*- coding: utf-8 -*-
"""Phase 7 cleanup: remove stale artifacts from dist/ and the unused root config."""
import glob
import os
import shutil

ROOT = r"D:\Programs\BunnySwitch"
DIST = os.path.join(ROOT, "dist")

targets = []
targets += glob.glob(os.path.join(DIST, "*.bak*"))
targets.append(os.path.join(DIST, "BunnySwitch.new.exe"))
targets += glob.glob(os.path.join(DIST, "bridge", "*.bak*"))
targets += glob.glob(os.path.join(DIST, "config", "*.bak*"))
targets.append(os.path.join(DIST, "bridge", "__pycache__"))
# repo-root _tmp screenshots (BMP/PNG only; scripts stay)
targets += glob.glob(os.path.join(ROOT, "_tmp", "*.bmp"))
targets += glob.glob(os.path.join(ROOT, "_tmp", "*.png"))
# unused root config (GUI reads config next to the exe, i.e. dist/config)
targets.append(os.path.join(ROOT, "config", "settings.json"))

for path in targets:
    if not os.path.exists(path):
        print("skip (absent):", os.path.relpath(path, ROOT))
        continue
    if os.path.isdir(path):
        shutil.rmtree(path)
    else:
        os.remove(path)
    print("removed:", os.path.relpath(path, ROOT))

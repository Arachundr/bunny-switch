# -*- coding: utf-8 -*-
"""Copy phase-1 artifacts into the isolated test instance."""
import os
import shutil

SRC = r"D:\Programs\BunnySwitch"
DST = r"D:\Programs\BunnySwitch_test"

pairs = [
    (os.path.join(SRC, "dist", "BunnySwitch.new.exe"), os.path.join(DST, "BunnySwitch.exe")),
    (os.path.join(SRC, "dist", "bridge", "bunny_bridge.py"), os.path.join(DST, "bridge", "bunny_bridge.py")),
]

for src, dst in pairs:
    shutil.copyfile(src, dst)
    print("copied", dst, os.path.getsize(dst))

pycache = os.path.join(DST, "bridge", "__pycache__")
if os.path.isdir(pycache):
    shutil.rmtree(pycache, ignore_errors=True)
    print("removed __pycache__")

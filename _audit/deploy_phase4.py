# -*- coding: utf-8 -*-
"""Deploy phase 4 (TLS + browser cache flag) to the test instance."""
import os
import shutil
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
SRC = r"D:\Programs\BunnySwitch"
DST = r"D:\Programs\BunnySwitch_test"

pairs = [
    (os.path.join(SRC, "dist", "BunnySwitch.new.exe"), os.path.join(DST, "BunnySwitch.exe")),
    (os.path.join(SRC, "build", "bunny_api.py"), os.path.join(DST, "bridge", "bunny_api.py")),
    (os.path.join(SRC, "build", "providers.py"), os.path.join(DST, "bridge", "providers.py")),
    (os.path.join(SRC, "build", "selftest.py"), os.path.join(DST, "bridge", "selftest.py")),
    (os.path.join(SRC, "build", "bunny_bridge.py"), os.path.join(DST, "bridge", "bunny_bridge.py")),
    (os.path.join(SRC, "dist", "PORTABLE-README.md"), os.path.join(DST, "PORTABLE-README.md")),
]
for src, dst in pairs:
    if not os.path.exists(src):
        raise SystemExit("нет файла: " + src)
    shutil.copyfile(src, dst)
    print("ok", dst, os.path.getsize(dst), "bytes")

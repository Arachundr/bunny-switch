# -*- coding: utf-8 -*-
import os
import shutil
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

out = subprocess.run([r"C:\Windows\System32\tasklist.exe", "/FO", "CSV", "/NH"],
                     capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
rows = [l for l in out.splitlines() if "bunnyswitch" in l.lower() or "proxybridge" in l.lower()
        or "bunny_runner" in l.lower()]
print("\n".join(rows) or "(none)")

src = r"D:\Programs\BunnySwitch\dist\BunnySwitch.new.exe"
dst_root = r"D:\Programs\BunnySwitch_test"
dst = os.path.join(dst_root, "BunnySwitch.exe")
bak = os.path.join(dst_root, "BunnySwitch.exe.bak-phase1")
if os.path.exists(dst) and not os.path.exists(bak):
    shutil.copy2(dst, bak)
    print("backup ->", bak)
shutil.copy2(src, dst)
print("deployed", dst, os.path.getsize(dst), "bytes")

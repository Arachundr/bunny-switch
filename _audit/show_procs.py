# -*- coding: utf-8 -*-
import subprocess, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
out = subprocess.run([r"C:\Windows\System32\tasklist.exe", "/FO", "CSV", "/NH"],
                     capture_output=True, text=True, encoding="utf-8",
                     errors="replace").stdout
for line in out.splitlines():
    low = line.lower()
    if "proxybridge" in low or "bunnyswitch" in low or "bunny_runner" in low:
        print(line)

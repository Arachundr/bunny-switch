# -*- coding: utf-8 -*-
import subprocess
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
out = subprocess.run([r"C:\Windows\System32\tasklist.exe", "/FO", "CSV", "/NH"],
                     capture_output=True, text=True, encoding="utf-8",
                     errors="replace").stdout
for line in out.splitlines():
    low = line.lower()
    if any(n in low for n in ("proxybridge", "bunnyswitch", "bunny_runner")):
        print(line)
try:
    with urllib.request.urlopen("http://127.0.0.1:8899/bunny-bridge-ping", timeout=5) as r:
        print("8899:", r.read().decode("utf-8", "replace").strip())
except Exception as e:
    print("8899 ERR", e)

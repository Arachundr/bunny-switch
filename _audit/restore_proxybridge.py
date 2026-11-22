# -*- coding: utf-8 -*-
"""Restore the live ProxyBridge process (was killed during the phase-2 test)."""
import os
import subprocess
import sys
import time
import winreg

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                     r"SYSTEM\CurrentControlSet\Services\ProxyBridgeSvc")
image = winreg.QueryValueEx(key, "ImagePath")[0].strip().strip('"')
d = os.path.dirname(image)
exe = os.path.join(d, "ProxyBridge.exe")
print("svc image:", image)
print("exe exists:", os.path.exists(exe), exe)


def pids():
    out = subprocess.run([r"C:\Windows\System32\tasklist.exe", "/FO", "CSV", "/NH"],
                         capture_output=True, text=True, encoding="utf-8",
                         errors="replace").stdout
    res = []
    for line in out.splitlines():
        c = [x.strip('"') for x in line.split('","')]
        if len(c) >= 2 and c[0].lower() == "proxybridge.exe":
            res.append(int(c[1]))
    return res


print("before:", pids())
if not pids():
    subprocess.Popen([exe], cwd=d, close_fds=True)
    for _ in range(20):
        time.sleep(1)
        if pids():
            break
print("after:", pids())

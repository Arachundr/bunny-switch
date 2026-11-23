# -*- coding: utf-8 -*-
import winreg, json, sys
sys.stdout.reconfigure(encoding="utf-8")
k = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                   r"Software\Microsoft\Windows\CurrentVersion\Internet Settings")
out = {}
for n in ("ProxyEnable", "ProxyServer", "ProxyOverride"):
    try:
        out[n] = winreg.QueryValueEx(k, n)[0]
    except FileNotFoundError:
        out[n] = None
print(json.dumps(out, ensure_ascii=False))

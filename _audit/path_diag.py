# -*- coding: utf-8 -*-
"""Diagnose PATH: current process vs registry (user + machine)."""
import os
import winreg

print("process PATH =", os.environ.get("PATH", "<unset>")[:500])
print("SystemRoot   =", os.environ.get("SystemRoot"))
print("ComSpec      =", os.environ.get("ComSpec"))

for hive, key, label in [
    (winreg.HKEY_CURRENT_USER, r"Environment", "HKCU Environment Path"),
    (winreg.HKEY_LOCAL_MACHINE,
     r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment", "HKLM Path"),
]:
    try:
        with winreg.OpenKey(hive, key) as k:
            value, _ = winreg.QueryValueEx(k, "Path")
        print(label, "=", value[:600])
        parts = [p for p in value.split(";") if p.strip()]
        print("  entries:", len(parts))
        for p in parts[:40]:
            print("   ", ("OK  " if os.path.isdir(p) else "MISS"), p)
    except OSError as e:
        print(label, "error:", e)

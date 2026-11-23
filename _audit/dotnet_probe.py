# -*- coding: utf-8 -*-
"""Check admin rights and probe DOTNET-related env + references to D:\\dotnet."""
import ctypes
import os
import sys
import winreg

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
print("admin:", bool(ctypes.windll.shell32.IsUserAnAdmin()))
print("dotnet in C:Program Files:", os.path.isdir(r"C:\Program Files\dotnet"))
print("free space C: %.1f GB" % (__import__("shutil").disk_usage("C:\\").free / 1e9))
print("D:\\dotnet size: %.2f GB" % (sum(
    os.path.getsize(os.path.join(d, f))
    for d, _, fs in os.walk(r"D:\dotnet") for f in fs) / 1e9))

for label, hive, sub in [("HKLM env", winreg.HKEY_LOCAL_MACHINE,
                          r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                         ("HKCU env", winreg.HKEY_CURRENT_USER, r"Environment")]:
    with winreg.OpenKey(hive, sub) as k:
        n = winreg.QueryInfoKey(k)[1]
        for i in range(n):
            name, val, _ = winreg.EnumValue(k, i)
            if name.upper() in ("DOTNET_ROOT", "DOTNET_ROOT_X64", "DOTNET_CLI_TELEMETRY_OPTOUT", "PATH"):
                print("[%s] %s = %s" % (label, name, str(val)[:200]))

# -*- coding: utf-8 -*-
"""Move the .NET SDK from D:\\dotnet to the standard C:\\Program Files\\dotnet
and fix the PATH entries (system PATH gets the new folder, user PATH loses D:\\dotnet).
Keeps a junction D:\\dotnet -> new location so old shortcuts keep working.
"""
import ctypes
import os
import shutil
import subprocess
import sys
import winreg

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

OLD = r"D:\dotnet"
NEW = r"C:\Program Files\dotnet"
HKLM = (winreg.HKEY_LOCAL_MACHINE,
        r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment")
HKCU = (winreg.HKEY_CURRENT_USER, r"Environment")


def read(key):
    with winreg.OpenKey(key[0], key[1]) as k:
        return winreg.QueryValueEx(k, "Path")[0]


def write(key, value):
    with winreg.OpenKey(key[0], key[1], 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "Path", 0, winreg.REG_EXPAND_SZ, value)


def broadcast():
    ctypes.windll.user32.SendMessageTimeoutW(
        0xFFFF, 0x001A, 0, ctypes.c_wchar_p("Environment"), 0x0002, 5000,
        ctypes.byref(ctypes.c_ulong(0)))


# sanity
if not os.path.isdir(OLD):
    print("ABORT: %s not found" % OLD)
    sys.exit(1)
if os.path.exists(NEW):
    print("ABORT: %s already exists" % NEW)
    sys.exit(1)
out = subprocess.run([r"C:\Windows\System32\tasklist.exe", "/FO", "CSV", "/NH"],
                     capture_output=True, text=True, encoding="utf-8",
                     errors="replace").stdout
running = [l for l in out.splitlines() if '"dotnet.exe"' in l]
if running:
    print("ABORT: dotnet is running:", running)
    sys.exit(1)

before = {"HKLM": read(HKLM), "HKCU": read(HKCU)}
print("before HKLM:", before["HKLM"])
print("before HKCU:", before["HKCU"])
with open(r"D:\Programs\BunnySwitch\_audit\path-before-dotnet-move.txt", "w",
          encoding="utf-8") as f:
    f.write("before HKLM: %s\nbefore HKCU: %s\n" % (before["HKLM"], before["HKCU"]))

print("moving %s -> %s ..." % (OLD, NEW))
shutil.move(OLD, NEW)
print("moved")

hklm_parts = [p for p in before["HKLM"].split(";") if p]
hkcu_parts = [p for p in before["HKCU"].split(";") if p]
if NEW not in hklm_parts:
    hklm_parts.insert(0, NEW)
hkcu_parts = [p for p in hkcu_parts if p.lower() != OLD.lower()]

write(HKLM, ";".join(hklm_parts))
write(HKCU, ";".join(hkcu_parts))
broadcast()

print("after HKLM:", read(HKLM))
print("after HKCU:", read(HKCU))

# junction so that anything hardcoding D:\dotnet still works
subprocess.run([r"C:\Windows\System32\cmd.exe", "/c", "mklink", "/J", OLD, NEW],
               capture_output=True, text=True)
print("junction D:\\dotnet exists:", os.path.isdir(OLD))

env = dict(os.environ)
env["PATH"] = r"C:\Windows\System32;" + NEW
p = subprocess.run([os.path.join(NEW, "dotnet.exe"), "--list-sdks"],
                   capture_output=True, text=True, encoding="utf-8",
                   errors="replace", env=env)
print("list-sdks:", p.stdout.strip() or p.stderr.strip())

# -*- coding: utf-8 -*-
"""Find a running process whose PATH still looks healthy (pre-damage snapshot)."""
import ctypes
from ctypes import wintypes
import sys

sys.path.insert(0, r"D:\Programs\BunnySwitch\_audit")
import read_env  # noqa: E402

k32 = ctypes.windll.kernel32
TH32CS_SNAPPROCESS = 0x2


class PE32(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_void_p),
                ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_char * 260)]


def procs():
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    e = PE32()
    e.dwSize = ctypes.sizeof(PE32)
    out = []
    if k32.Process32First(snap, ctypes.byref(e)):
        while True:
            out.append((e.th32ProcessID, e.szExeFile.decode("mbcs", "ignore")))
            if not k32.Process32Next(snap, ctypes.byref(e)):
                break
    k32.CloseHandle(snap)
    return out


healthy = []
for pid, name in procs():
    if pid in (0, 4):
        continue
    try:
        env = read_env.env_of(pid)
    except Exception:
        continue
    path = env.get("PATH", "")
    if "system32" in path.lower():
        healthy.append((pid, name, path, env.get("USERNAME", "?")))

print("healthy candidates:", len(healthy))
seen = set()
for pid, name, path, user in healthy:
    key = path.lower()
    if key in seen:
        continue
    seen.add(key)
    print("\npid", pid, name, "user", user)
    print(path)

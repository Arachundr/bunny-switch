# -*- coding: utf-8 -*-
"""Find every running process whose PATH contains the literal '%PATH%'."""
import ctypes
import sys
from ctypes import wintypes

sys.path.insert(0, r"D:\Programs\BunnySwitch\_audit")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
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
            out.append((e.th32ProcessID, e.th32ParentProcessID,
                        e.szExeFile.decode("mbcs", "ignore")))
            if not k32.Process32Next(snap, ctypes.byref(e)):
                break
    k32.CloseHandle(snap)
    return out


rows = procs()
byid = {pid: (ppid, name) for pid, ppid, name in rows}
for pid, ppid, name in rows:
    try:
        env = read_env.env_of(pid)
    except OSError:
        continue
    path = env.get("PATH", "")
    if "%PATH%" in path:
        parent = byid.get(ppid, ("?", "?"))
        print("%-6d %-28s parent=%-6d %-24s %s" % (pid, name[:28], ppid, parent[1][:24], path[:160]))

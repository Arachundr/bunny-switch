# -*- coding: utf-8 -*-
"""Ask Explorer to launch notepad and inspect the child's PATH (explorer's real env at spawn)."""
import ctypes
import subprocess
import sys
import time

sys.path.insert(0, r"D:\Programs\BunnySwitch\_audit")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import read_env  # noqa: E402

k32 = ctypes.windll.kernel32
TH32CS_SNAPPROCESS = 0x2


class PE32(ctypes.Structure):
    from ctypes import wintypes as w
    _fields_ = [("dwSize", w.DWORD), ("cntUsage", w.DWORD),
                ("th32ProcessID", w.DWORD), ("th32DefaultHeapID", ctypes.c_void_p),
                ("th32ModuleID", w.DWORD), ("cntThreads", w.DWORD),
                ("th32ParentProcessID", w.DWORD), ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", w.DWORD), ("szExeFile", ctypes.c_char * 260)]


def pids_of(name):
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    e = PE32()
    e.dwSize = ctypes.sizeof(PE32)
    out = []
    if k32.Process32First(snap, ctypes.byref(e)):
        while True:
            if e.szExeFile.decode("mbcs", "ignore").lower() == name:
                out.append(e.th32ProcessID)
            if not k32.Process32Next(snap, ctypes.byref(e)):
                break
    k32.CloseHandle(snap)
    return out


before = set(pids_of("notepad.exe"))
subprocess.Popen([r"C:\Windows\explorer.exe", r"C:\Windows\System32\notepad.exe"])
time.sleep(3)
after = [p for p in pids_of("notepad.exe") if p not in before]
print("new notepad pids:", after)
for pid in after:
    try:
        env = read_env.env_of(pid)
        print("PATH =", env.get("PATH"))
    except OSError as e:
        print("read error", e)
for pid in after:
    subprocess.run([r"C:\Windows\System32\taskkill.exe", "/F", "/PID", str(pid)],
                   capture_output=True)

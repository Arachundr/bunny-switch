# -*- coding: utf-8 -*-
"""Read the environment block of an already-running process (e.g. explorer.exe).

Uses the PEB via NtQueryInformationProcess + ReadProcessMemory. Read-only.
Purpose: recover the real PATH that existed before it was overwritten in the
registry with the literal "%PATH%;D:\dotnet".
"""
import ctypes
import subprocess
import sys
from ctypes import wintypes

k32 = ctypes.windll.kernel32
ntdll = ctypes.windll.ntdll

PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_READ = 0x0010


class PROCESS_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("Reserved1", ctypes.c_void_p),
        ("PebBaseAddress", ctypes.c_void_p),
        ("Reserved2", ctypes.c_void_p * 2),
        ("UniqueProcessId", ctypes.c_void_p),
        ("Reserved3", ctypes.c_void_p),
    ]


class UNICODE_STRING(ctypes.Structure):
    _fields_ = [("Length", wintypes.USHORT), ("MaximumLength", wintypes.USHORT),
                ("Buffer", ctypes.c_void_p)]


def read_mem(h, addr, size):
    buf = ctypes.create_string_buffer(size)
    done = ctypes.c_size_t(0)
    if not k32.ReadProcessMemory(h, ctypes.c_void_p(addr), buf, size,
                                 ctypes.byref(done)):
        raise OSError("ReadProcessMemory failed at %#x" % addr)
    return buf.raw[:done.value]


def read_ptr(h, addr):
    return int.from_bytes(read_mem(h, addr, 8), "little")


def env_of(pid):
    h = k32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
    if not h:
        raise OSError("OpenProcess(%d) err %d" % (pid, k32.GetLastError()))
    try:
        pbi = PROCESS_BASIC_INFORMATION()
        ret = ctypes.c_ulong(0)
        status = ntdll.NtQueryInformationProcess(
            h, 0, ctypes.byref(pbi), ctypes.sizeof(pbi), ctypes.byref(ret))
        if status != 0:
            raise OSError("NtQueryInformationProcess status %#x" % status)
        peb = int(pbi.PebBaseAddress)
        # PEB->ProcessParameters is at offset 0x20 (x64)
        params = read_ptr(h, peb + 0x20)
        # RTL_USER_PROCESS_PARAMETERS->Environment at 0x80 (x64)
        env_ptr = read_ptr(h, params + 0x80)
        raw = read_mem(h, env_ptr, 65536)
    finally:
        k32.CloseHandle(h)
    text = raw.decode("utf-16-le", "ignore")
    out = {}
    for chunk in text.split("\x00"):
        if not chunk:
            continue
        if chunk.startswith("="):
            continue
        name, sep, value = chunk.partition("=")
        if sep:
            out[name.upper()] = value
    return out


def main():
    names = sys.argv[1:] or ["explorer.exe"]
    for name in names:
        pids = []
        from ctypes import wintypes as w

        TH32CS_SNAPPROCESS = 0x2

        class PE32(ctypes.Structure):
            _fields_ = [("dwSize", w.DWORD), ("cntUsage", w.DWORD),
                        ("th32ProcessID", w.DWORD), ("th32DefaultHeapID", ctypes.c_void_p),
                        ("th32ModuleID", w.DWORD), ("cntThreads", w.DWORD),
                        ("th32ParentProcessID", w.DWORD), ("pcPriClassBase", ctypes.c_long),
                        ("dwFlags", w.DWORD), ("szExeFile", ctypes.c_char * 260)]

        snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        entry = PE32()
        entry.dwSize = ctypes.sizeof(PE32)
        if k32.Process32First(snap, ctypes.byref(entry)):
            while True:
                if entry.szExeFile.decode("mbcs", "ignore").lower() == name.lower():
                    pids.append(entry.th32ProcessID)
                if not k32.Process32Next(snap, ctypes.byref(entry)):
                    break
        k32.CloseHandle(snap)
        print("==", name, "pids:", pids)
        for pid in pids[:3]:
            try:
                env = env_of(pid)
                print("pid", pid, "PATH =", env.get("PATH", "<none>"))
            except OSError as e:
                print("pid", pid, "error:", e)


if __name__ == "__main__":
    main()

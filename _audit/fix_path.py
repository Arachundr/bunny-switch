# -*- coding: utf-8 -*-
"""Restore the damaged PATH in the registry.

Current (broken) values in both hives: "%PATH%;D:\\dotnet"
Recovered real list was read from live processes (sihost.exe / steam.exe).

Plan:
  HKLM Path -> standard Windows entries only
  HKCU Path -> everything else the machine had (dotnet, git, nodejs, ProxyBridge, ...)
Effective PATH for new processes = HKLM + ";" + HKCU, so nothing is lost.
"""
import ctypes
import datetime
import os
import winreg

BACKUP = os.path.join(r"D:\Programs\BunnySwitch\_audit",
                      "path-backup-%s.txt" % datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))

HKLM_KEY = (winreg.HKEY_LOCAL_MACHINE,
            r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment")
HKCU_KEY = (winreg.HKEY_CURRENT_USER, r"Environment")

NEW_HKLM = [
    r"C:\Windows\system32",
    r"C:\Windows",
    r"C:\Windows\System32\Wbem",
    r"C:\Windows\System32\WindowsPowerShell\v1.0",
    r"C:\Windows\System32\OpenSSH",
]

NEW_HKCU = [
    r"D:\dotnet",
    r"C:\Program Files (x86)\Common Files\Acronis\SnapAPI",
    r"C:\Program Files\NVIDIA Corporation\NVIDIA app\NvDLISR",
    r"C:\Program Files\Git\cmd",
    r"C:\Program Files (x86)\ZeroTier\One",
    r"C:\Program Files\dotnet",
    r"C:\Program Files\nodejs",
    r"D:\Programs\agenty\ProxyBridge",
    r"D:\Programs\agenty\ProxyBridge420",
    r"C:\Users\nelom\AppData\Local\hermes\bin",
    r"C:\Users\nelom\AppData\Local\Microsoft\WindowsApps",
    r"C:\Users\nelom\AppData\Roaming\npm",
    r"C:\Users\nelom\.dotnet\tools",
]


def read_path(key):
    try:
        with winreg.OpenKey(key[0], key[1]) as k:
            value, kind = winreg.QueryValueEx(k, "Path")
        return value, kind
    except OSError as e:
        return "<error: %s>" % e, None


def write_path(key, value):
    with winreg.OpenKey(key[0], key[1], 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "Path", 0, winreg.REG_EXPAND_SZ, value)


def main():
    old_hklm, _ = read_path(HKLM_KEY)
    old_hkcu, _ = read_path(HKCU_KEY)

    with open(BACKUP, "w", encoding="utf-8") as f:
        f.write("backup taken %s\n" % datetime.datetime.now().isoformat(timespec="seconds"))
        f.write("[HKLM] %s\n" % old_hklm)
        f.write("[HKCU] %s\n" % old_hkcu)
    print("backup:", BACKUP)
    print("old HKLM:", old_hklm)
    print("old HKCU:", old_hkcu)

    print("\nmissing directories (will be dropped):")
    dropped = []
    for path in NEW_HKLM + NEW_HKCU:
        if not os.path.isdir(path):
            dropped.append(path)
            print("  MISSING", path)
    hklm = [p for p in NEW_HKLM if p not in dropped]
    hkcu = [p for p in NEW_HKCU if p not in dropped]

    try:
        write_path(HKLM_KEY, ";".join(hklm))
        print("\nHKLM written")
    except PermissionError:
        print("\nHKLM: no permission (needs admin) - skipped, will report")
    except OSError as e:
        print("\nHKLM error:", e)

    write_path(HKCU_KEY, ";".join(hkcu))
    print("HKCU written")

    # tell running apps (Explorer) to re-read the environment
    HWND_BROADCAST = 0xFFFF
    WM_SETTINGCHANGE = 0x001A
    SMTO_ABORTIFHUNG = 0x0002
    result = ctypes.c_ulong(0)
    ctypes.windll.user32.SendMessageTimeoutW(
        HWND_BROADCAST, WM_SETTINGCHANGE, 0, ctypes.c_wchar_p("Environment"),
        SMTO_ABORTIFHUNG, 5000, ctypes.byref(result))
    print("WM_SETTINGCHANGE broadcast sent")

    new_hklm, _ = read_path(HKLM_KEY)
    new_hkcu, _ = read_path(HKCU_KEY)
    print("\nnow HKLM:", new_hklm)
    print("now HKCU:", new_hkcu)


if __name__ == "__main__":
    main()

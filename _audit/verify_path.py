# -*- coding: utf-8 -*-
"""Verify the repaired PATH by letting a fresh cmd.exe resolve tools (cmd uses
its own env's PATH, unlike CreateProcess which uses the parent's)."""
import os
import subprocess
import sys
import winreg

sys.path.insert(0, r"D:\Programs\BunnySwitch\_audit")
import read_env  # noqa: E402

CMD = r"C:\Windows\System32\cmd.exe"


def reg_path(hive, key):
    with winreg.OpenKey(hive, key) as k:
        value, _ = winreg.QueryValueEx(k, "Path")
    return os.path.expandvars(value)


hklm = reg_path(winreg.HKEY_LOCAL_MACHINE,
                r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment")
hkcu = reg_path(winreg.HKEY_CURRENT_USER, r"Environment")

env = dict(os.environ)
env["PATH"] = hklm + ";" + hkcu

checks = [
    ("powershell", "powershell -NoProfile -Command Write-Output PS_OK"),
    ("git", "git --version"),
    ("findstr", "findstr /? >nul && echo FINDSTR_OK"),
    ("node", "node --version"),
    ("where powershell", "where powershell"),
]

for label, cmd in checks:
    p = subprocess.run([CMD, "/c", cmd], env=env, capture_output=True, timeout=60)
    out = (p.stdout + p.stderr).decode("cp866", "replace").strip().splitlines()
    print("%-18s rc=%s  %s" % (label, p.returncode, out[0][:80] if out else ""))

print()
for pid in (3972, 8968):
    try:
        p = read_env.env_of(pid).get("PATH", "")
        print("explorer pid", pid, "PATH repaired:", "system32" in p.lower())
    except OSError as e:
        print("explorer pid", pid, "error", e)

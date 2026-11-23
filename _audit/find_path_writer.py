# -*- coding: utf-8 -*-
"""Find what could rewrite PATH to '%PATH%;D:\\dotnet'."""
import os
import re
import sys
import winreg
import datetime

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
PAT = re.compile(r"(setx|Set-ItemProperty|Environment\\Path|\"Path\"|PATH=)", re.I)
SUS = re.compile(r"dotnet", re.I)


def reg_run():
    for hive, path, label in [
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", "HKCU Run"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Run", "HKLM Run"),
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\RunOnce", "HKCU RunOnce"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\RunOnce", "HKLM RunOnce"),
    ]:
        try:
            with winreg.OpenKey(hive, path) as k:
                n = winreg.QueryInfoKey(k)[1]
                for i in range(n):
                    name, val, _ = winreg.EnumValue(k, i)
                    print("[%s] %s = %s" % (label, name, val))
        except OSError:
            pass


def task_files():
    root = r"C:\Windows\System32\Tasks"
    for dirpath, dirnames, filenames in os.walk(root):
        for f in filenames:
            p = os.path.join(dirpath, f)
            try:
                if os.path.getsize(p) > 400000:
                    continue
                data = open(p, "rb").read().decode("utf-16", "replace")
            except OSError:
                continue
            if SUS.search(data):
                print("[task] %s :: %s" % (p.replace(root, ""),
                                        " | ".join(sorted(set(SUS.findall(data))))))


def scan_scripts(days=30):
    roots = [r"C:\Users\nelom", r"D:\Programs", r"D:\dotnet", r"C:\ProgramData"]
    cutoff = (datetime.datetime.now() - datetime.timedelta(days=days)).timestamp()
    exts = (".cmd", ".bat", ".ps1", ".vbs")
    skip_dirs = {"node_modules", ".git", "__pycache__", "AppData\\Local\\Temp", ".cache"}
    for root in roots:
        if not os.path.isdir(root):
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in skip_dirs]
            for f in filenames:
                if not f.lower().endswith(exts):
                    continue
                p = os.path.join(dirpath, f)
                try:
                    if os.path.getmtime(p) < cutoff:
                        continue
                    text = open(p, "r", encoding="utf-8", errors="replace").read()
                except OSError:
                    continue
                if PAT.search(text):
                    print("[script] %s :: %s" % (p, text[:300].replace("\n", " / ")))


print("== Run keys ==")
reg_run()
print("\n== scheduled tasks mentioning dotnet ==")
task_files()
print("\n== recent scripts touching PATH ==")
scan_scripts()

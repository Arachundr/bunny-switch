# -*- coding: utf-8 -*-
"""Cleanup: drop __pycache__ created by tests and check for stray processes."""
import os
import shutil
import subprocess

for path in [
    r"D:\Programs\BunnySwitch\dist\bridge\__pycache__",
    r"D:\Programs\BunnySwitch_test\bridge\__pycache__",
]:
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
        print("removed", path)

out = subprocess.run(
    ["powershell", "-NoProfile", "-Command",
     "Get-Process BunnySwitch -ErrorAction SilentlyContinue | Select-Object Id,Path | Format-Table -AutoSize"],
    capture_output=True, text=True, encoding="utf-8", errors="replace",
)
print(out.stdout.strip() or "(no BunnySwitch processes)")

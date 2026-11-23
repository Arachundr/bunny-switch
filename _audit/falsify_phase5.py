# -*- coding: utf-8 -*-
"""Фальсификация фазы 5: тот же тест на коде ДО правок должен упасть.

Берём версии bridge-файлов из HEAD (коммит фазы 4) в отдельную папку и
запускаем test_phase5.py с BUNNY_TEST_BRIDGE на неё.
"""
import os
import shutil
import subprocess
import sys

REPO = r"D:\Programs\BunnySwitch"
GIT = r"C:\Program Files\Git\cmd\git.exe"
PY = os.path.join(REPO, "dist", "python", "python.exe")
OLD = os.path.join(REPO, "_audit", "test-dist", "bridge_old")
FILES = ["bunny_bridge.py", "bunny_api.py", "providers.py"]

shutil.rmtree(OLD, ignore_errors=True)
os.makedirs(OLD, exist_ok=True)
env = dict(os.environ)
env["PATH"] = r"C:\Windows\System32;C:\Windows;C:\Program Files\Git\cmd"

for name in FILES:
    spec = "HEAD:dist/bridge/" + name
    data = subprocess.run([GIT, "show", spec], cwd=REPO, env=env,
                          capture_output=True)
    if data.returncode != 0:
        print("не удалось достать", spec, data.stderr.decode("utf-8", "replace"))
        sys.exit(2)
    with open(os.path.join(OLD, name), "wb") as f:
        f.write(data.stdout)

run_env = dict(os.environ)
run_env["BUNNY_TEST_BRIDGE"] = OLD
run_env["BUNNY_EXPECT"] = "old"
proc = subprocess.run([PY, "-W", "ignore",
                       os.path.join(REPO, "_audit", "falsify_phase5_probe.py")],
                      cwd=REPO, env=run_env, capture_output=True, text=True,
                      encoding="utf-8", errors="replace")
print(proc.stdout.strip())
if proc.returncode == 0:
    print("FALSIFIED: старый код показывает прежнее поведение (баг воспроизводится)")
    sys.exit(0)
print("НЕ ФАЛЬСИФИЦИРОВАНО: старый код ведёт себя как исправленный")
sys.exit(1)

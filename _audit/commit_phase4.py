# -*- coding: utf-8 -*-
"""Коммит Фазы 4."""
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
GIT = r"C:\PROGRA~1\Git\cmd\git.exe"
ROOT = r"D:\Programs\BunnySwitch"

files = [
    "build/BunnySwitch.cs",
    "build/bunny_api.py",
    "build/bunny_bridge.py",
    "build/providers.py",
    "build/selftest.py",
    "dist/PORTABLE-README.md",
    "dist/bridge/bunny_api.py",
    "dist/bridge/bunny_bridge.py",
    "dist/bridge/providers.py",
    "dist/bridge/selftest.py",
    "dist/config/settings.json",
    "_audit/apply_phase4_live.py",
    "_audit/deploy_phase4.py",
    "_audit/falsify_phase4.py",
    "_audit/set_test_flag.py",
    "_audit/test_phase4.py",
]
msg = ("Фаза 4 (К4, З3): TLS-проверка API и флаг браузерного резерва\n\n"
       "- bunny_api: ssl.create_default_context() вместо непроверяющего контекста\n"
       "- SessionManager(allow_browser_cache): выключено — read_browser_sessions\n"
       "  не вызывается, сессия только из API\n"
       "- providers: флаг из settings.json (allow_browser_cache) доходит до Bunny\n"
       "- GUI: галочка «Браузерный резерв», сохранение и перезапуск моста\n"
       "- selftest: --no-browser-cache и печать состояния резерва\n"
       "- логи: install_id больше не пишется, host:port без секретов\n"
       "- build/bunny_bridge.py синхронизирован с dist (фиксы Фаз 1-2)\n")


def run(*args):
    p = subprocess.run([GIT] + list(args), cwd=ROOT, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    print("git", " ".join(args), "->", p.returncode)
    if p.stdout.strip():
        print(p.stdout.strip())
    if p.returncode:
        print(p.stderr.strip())
    return p.returncode


if run("add", *files):
    sys.exit(1)
sys.exit(run("-c", "user.name=BunnySwitch audit", "-c",
             "user.email=audit@localhost", "commit", "-m", msg))

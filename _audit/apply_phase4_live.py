# -*- coding: utf-8 -*-
"""Поставить новую GUI-сборку (Фаза 4) в живую установку.

Запускать только когда BunnySwitch закрыт (правый клик по значку в трее →
«Выход»). Скрипт сам проверяет, что процесс не запущен, чтобы не сломать
работающий мост.
"""
import os
import shutil
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
SRC = r"D:\Programs\BunnySwitch\dist\BunnySwitch.new.exe"
DST = r"D:\Programs\BunnySwitch\dist\BunnySwitch.exe"

out = subprocess.run([r"C:\Windows\System32\tasklist.exe", "/FO", "CSV", "/NH"],
                     capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
if any("bunnyswitch.exe" in line.lower() for line in out.splitlines()):
    print("BunnySwitch ещё запущен: закройте его (трей → «Выход») и повторите.")
    sys.exit(1)

shutil.copyfile(SRC, DST)
print("ok:", DST, os.path.getsize(DST), "bytes")

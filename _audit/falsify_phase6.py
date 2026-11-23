"""Фальсификация фазы 6: те же тесты на коде из HEAD (до правок) должны падать.

Копирует каталог bridge, подменяет bunny_bridge.py версией из git HEAD
и запускает test_phase6.py --module-dir. Ожидается ненулевой код возврата.

Запуск: dist\\python\\python.exe -W ignore _audit\\falsify_phase6.py
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)
DIST_BRIDGE = os.path.join(BASE, "dist", "bridge")
TMP = os.path.join(HERE, "_tmp_head_bridge")
PY = os.path.join(BASE, "dist", "python", "python.exe")
GIT = r"C:\Program Files\Git\cmd\git.exe"


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    if os.path.isdir(TMP):
        shutil.rmtree(TMP)
    shutil.copytree(DIST_BRIDGE, TMP, ignore=shutil.ignore_patterns("__pycache__"))
    head = subprocess.run([GIT, "-C", BASE, "show",
                           "HEAD:dist/bridge/bunny_bridge.py"],
                          capture_output=True, check=True).stdout
    with open(os.path.join(TMP, "bunny_bridge.py"), "wb") as f:
        f.write(head)
    result = subprocess.run(
        [PY, "-W", "ignore", os.path.join(HERE, "test_phase6.py"),
         "--module-dir", TMP], capture_output=True)
    out = result.stdout.decode("utf-8", "replace")
    fails = [line for line in out.splitlines() if line.startswith("FAIL")]
    print(out)
    if result.returncode == 0:
        print("НЕ ФАЛЬСИФИЦИРОВАНО: тест прошёл на старом коде")
        return 1
    print(f"FALSIFIED: на коде HEAD падает {len(fails)} проверок")
    return 0


if __name__ == "__main__":
    sys.exit(main())

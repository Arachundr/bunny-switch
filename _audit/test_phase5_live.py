# -*- coding: utf-8 -*-
"""Фаза 5, живая проверка на тестовом стенде (D:\\Programs\\BunnySwitch_test).

Что проверяем:
  * мост с провайдером browsec (allow_ports=[443]) на запрос http://… (порт 80)
    не падает, а уходит через провайдера, который умеет 80 (bunny/dp);
  * в bridge.log за серию запросов появляется одна строка про порт, а не пачка;
  * мост отвечает на ping и останавливается по /bunny-bridge-stop.

Стенд свой: свой config\\settings.json, свои logs, порт 8892.
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO = r"D:\Programs\BunnySwitch"
STAND = r"D:\Programs\BunnySwitch_test"
PORT = 8892
PY = os.path.join(STAND, "python", "python.exe")
BRIDGE = os.path.join(STAND, "bridge", "bunny_bridge.py")
SETTINGS = os.path.join(STAND, "config", "settings.json")
LOG = os.path.join(STAND, "logs", "bridge.log")

fails = []


def check(name, ok, detail=""):
    print(("  [OK] " if ok else "  [FAIL] ") + name + ((" — " + detail) if detail else ""))
    if not ok:
        fails.append(name)


def read(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def log_tail(start):
    """Новые байты bridge.log после отметки start (учёт ротации файла)."""
    if not os.path.isfile(LOG):
        return ""
    with open(LOG, "rb") as f:
        raw = f.read()
    if len(raw) < start:
        start = 0
    return raw[start:].decode("utf-8", "replace")


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def request_via_bridge(raw):
    try:
        s = socket.create_connection(("127.0.0.1", PORT), timeout=25)
        s.sendall(raw)
        data = b""
        while True:
            chunk = s.recv(4096)
            if not chunk:
                break
            data += chunk
            if len(data) > 4096:
                break
        s.close()
        return data
    except Exception as e:
        return ("ERR " + repr(e)).encode()


def ping():
    data = request_via_bridge(
        b"GET /bunny-bridge-ping HTTP/1.0\r\n\r\n")
    return b"OK BunnySwitch bridge" in data


# 0. подготовка: новые файлы в стенд, config -> browsec на время теста
for name in ("bunny_bridge.py", "bunny_api.py", "providers.py"):
    shutil.copy2(os.path.join(REPO, "dist", "bridge", name),
                 os.path.join(STAND, "bridge", name))

original = read(SETTINGS)
data = json.loads(original)
data["provider"] = "browsec"
data["current_server"] = "lv"
data["autoswitch"] = True
write(SETTINGS, json.dumps(data, ensure_ascii=False, indent=2))
start_size = os.path.getsize(LOG) if os.path.isfile(LOG) else 0

env = dict(os.environ)
env["BUNNY_BRIDGE_PORT"] = str(PORT)
env["BUNNY_NO_PROXYBRIDGE"] = "1"
proc = subprocess.Popen([PY, "-W", "ignore", BRIDGE], cwd=STAND, env=env,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    up = False
    for _ in range(40):
        if ping():
            up = True
            break
        time.sleep(0.5)
    check("тестовый мост поднялся на 8892", up)

    # 1. серия http-запросов на порт 80
    codes = []
    for _ in range(5):
        resp = request_via_bridge(
            b"GET http://example.com/ HTTP/1.0\r\nHost: example.com\r\n\r\n")
        head = resp.split(b"\r\n", 1)[0].decode("latin1", "replace")
        codes.append(head)
    good = [c for c in codes if (" 200 " in c or " 30" in c)]
    check("http:// (порт 80) уходит через провайдера, умеющего 80",
          len(good) >= 1, " | ".join(codes))
    check("в ответах нет 'порт 80 не разрешён'",
          not any("порт 80" in c for c in codes), " | ".join(codes))

    # 2. лог не раздут
    time.sleep(0.5)
    new_lines = log_tail(start_size)
    port_lines = [l for l in new_lines.splitlines() if "port blocked" in l]
    check("в логе одна строка про порт 80, а не пять",
          len(port_lines) == 1, f"строк={len(port_lines)}")
    check("строка про порт относится к browsec",
          bool(port_lines) and "browsec" in port_lines[0],
          port_lines[0] if port_lines else "")
    check("в логе нет 'CONNECT/HTTP … FAIL' пачками",
          len([l for l in new_lines.splitlines() if " FAIL " in l]) <= 2,
          str(len([l for l in new_lines.splitlines() if " FAIL " in l])))
finally:
    try:
        request_via_bridge(b"GET /bunny-bridge-stop HTTP/1.0\r\n\r\n")
    except Exception:
        pass
    try:
        proc.wait(timeout=10)
    except Exception:
        proc.kill()
    write(SETTINGS, original)

if os.path.isfile(LOG):
    print("\n--- новые строки bridge.log (тестовый стенд) ---")
    print(log_tail(start_size).strip() or "(пусто)")

print("\nитог:", "OK" if not fails else f"FAIL {len(fails)}: {fails}")
sys.exit(0 if not fails else 1)

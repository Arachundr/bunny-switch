# -*- coding: utf-8 -*-
"""Приёмка Фазы 10 — автоматическая часть.

Что проверяет (без ProxyBridge и без живых настроек):
  1. чистая папка: копия dist без config/settings.json и без логов;
  2. GUI стартует, поднимает мост на свободном порту, отвечает ping v3;
  3. переключение сервера через мост сохраняется в settings.json
     (и не затирается последующей записью GUI при выходе);
  4. штатный выход по таймеру: мост погашен, порт закрыт;
  5. системный прокси не изменился;
  6. чужие процессы BunnySwitch/ProxyBridge, живые до старта, живы после.

Ручные пункты приёмки (30 минут работы, Browsec+HTTP глазами, 100/150% DPI)
описаны в _audit/ACCEPTANCE-phase10.md.
"""

import ctypes
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from ctypes import wintypes

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = r"D:\Programs\BunnySwitch"
DIST = os.path.join(ROOT, "dist")
PY = os.path.join(DIST, "python", "python.exe")
TMPROOT = r"C:\Users\nelom\AppData\Local\Temp\opencode"
FRESH = os.path.join(TMPROOT, "BunnySwitch-accept-fresh")

fails = []
results = []


def check(name, ok, detail=""):
    results.append((name, ok, detail))
    print(("  [OK]   " if ok else "  [FAIL] ") + name + ((" :: " + str(detail)[:200]) if detail else ""))
    if not ok:
        fails.append(name)


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def port_closed(port):
    s = socket.socket()
    s.settimeout(1)
    try:
        s.connect(("127.0.0.1", port))
        return False
    except OSError:
        return True
    finally:
        s.close()


def ping(port):
    try:
        with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/bunny-bridge-ping", timeout=1) as r:
            return r.read().decode("utf-8", "replace")
    except Exception:
        return ""


def switch(port, server):
    try:
        with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/bunny-bridge-switch?server={server}",
                timeout=3) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception as e:
        return {"ok": False, "error": str(e)}


def proxy_state():
    import winreg
    path = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            def get(name):
                try:
                    return winreg.QueryValueEx(key, name)[0]
                except OSError:
                    return None
            return (get("ProxyEnable"), get("ProxyServer"), get("ProxyOverride"))
    except OSError:
        return None


TH32CS_SNAPPROCESS = 0x2


class PROCESSENTRY32(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", ctypes.c_char * 260),
    ]


def process_pids(names):
    """{exe_lower: set(pids)} по снимку Toolhelp."""
    kernel32 = ctypes.windll.kernel32
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    wanted = {n.lower() for n in names}
    found = {}
    if snap == -1:
        return found
    entry = PROCESSENTRY32()
    entry.dwSize = ctypes.sizeof(PROCESSENTRY32)
    try:
        ok = kernel32.Process32First(snap, ctypes.byref(entry))
        while ok:
            exe = entry.szExeFile.decode("mbcs", "replace").lower()
            if exe in wanted:
                found.setdefault(exe, set()).add(int(entry.th32ProcessID))
            ok = kernel32.Process32Next(snap, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snap)
    return found


def pid_alive(pid):
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFORMATION
    if not handle:
        return False
    try:
        code = wintypes.DWORD()
        if kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return code.value == 259  # STILL_ACTIVE
        return True
    finally:
        kernel32.CloseHandle(handle)


def prepare_fresh(built_exe):
    if os.path.isdir(FRESH):
        shutil.rmtree(FRESH, ignore_errors=True)
    os.makedirs(FRESH)

    def ignore(dirpath, names):
        skip = set()
        rel = os.path.relpath(dirpath, DIST)
        if rel == "config":
            skip.update(n for n in names if n == "settings.json")
        if rel == "logs":
            skip.update(names)
        return skip

    shutil.copytree(DIST, FRESH, dirs_exist_ok=True, ignore=ignore)
    os.makedirs(os.path.join(FRESH, "config"), exist_ok=True)
    os.makedirs(os.path.join(FRESH, "logs"), exist_ok=True)
    # Доказываем, что собранный по README exe работает.
    shutil.copy2(built_exe, os.path.join(FRESH, "BunnySwitch.exe"))
    return FRESH


def main():
    print("1) сборка exe по README")
    built = os.path.join(TMPROOT, "BunnySwitch-accept.exe")
    p = subprocess.run([PY, os.path.join(ROOT, "_audit", "build_exe.py"), built],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=180)
    check("csc build exit 0", p.returncode == 0, (p.stdout or p.stderr)[-200:])
    check("exe exists", os.path.isfile(built),
          os.path.getsize(built) if os.path.exists(built) else "missing")

    print("2) чистая папка")
    fresh = prepare_fresh(built)
    check("no settings.json in fresh config",
          not os.path.exists(os.path.join(fresh, "config", "settings.json")))
    check("logs empty in fresh copy",
          not any(os.scandir(os.path.join(fresh, "logs"))))

    port = free_port()
    before_proxy = proxy_state()
    foreign = process_pids(["BunnySwitch.exe", "ProxyBridge.exe",
                            "ProxyBridgeSvc.exe", "bunny_runner.exe"])
    foreign_pids = {name: set(pids) for name, pids in foreign.items()}

    env = dict(os.environ)
    env.update({
        "BUNNY_NO_PROXYBRIDGE": "1",
        "BUNNY_NO_ELEVATE": "1",
        "BUNNY_BRIDGE_PORT": str(port),
        "BUNNY_TEST_EXIT_MS": "15000",
        "BUNNY_TEST_UI_DPI": "96",
        "PYTHONIOENCODING": "utf-8",
    })
    exe = os.path.join(fresh, "BunnySwitch.exe")
    print(f"3) запуск GUI (порт {port})")
    proc = subprocess.Popen([exe], cwd=fresh, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    our_pid = proc.pid
    body = ""
    up_after = None
    started = time.time()
    for _ in range(100):
        time.sleep(0.25)
        body = ping(port)
        if body:
            up_after = time.time() - started
            break
    check("bridge answers ping", bool(body), body[:60])
    check("ping says v3", "v3" in body, body[:60])
    if up_after is not None:
        check("startup under 20 s", up_after < 20, f"{up_after:.1f} s")

    print("4) переключение сохраняется в settings.json")
    switched = switch(port, "netherlands_free")
    check("switch accepted", bool(switched.get("ok")), switched)
    settings_path = os.path.join(fresh, "config", "settings.json")
    saved_ok = False
    if os.path.exists(settings_path):
        with open(settings_path, "r", encoding="utf-8") as f:
            saved = json.load(f)
        saved_ok = saved.get("current_server") == "netherlands_free"
        check("settings.json exists after start", True, settings_path)
        check("current_server persisted", saved_ok, saved.get("current_server"))
    else:
        check("settings.json exists after start", False, "missing")

    print("5) штатный выход (BUNNY_TEST_EXIT_MS)")
    exited = False
    try:
        proc.wait(timeout=40)
        exited = True
    except subprocess.TimeoutExpired:
        pass
    check("GUI exited on its own", exited, "" if exited else "still running")
    time.sleep(1.0)
    check("bridge port closed after exit", port_closed(port), port)

    # Переключение не должно быть затёрто записью GUI при выходе.
    if os.path.exists(settings_path):
        with open(settings_path, "r", encoding="utf-8") as f:
            final = json.load(f)
        check("switch survived GUI exit write",
              final.get("current_server") == "netherlands_free",
              final.get("current_server"))

    print("6) системный прокси и чужие процессы")
    after_proxy = proxy_state()
    check("system proxy unchanged", before_proxy == after_proxy,
          f"{before_proxy} -> {after_proxy}")

    alive_ok = True
    detail = []
    for name, pids in foreign_pids.items():
        for pid in pids:
            if pid == our_pid:
                continue
            if not pid_alive(pid):
                alive_ok = False
                detail.append(f"{name}:{pid} dead")
    check("pre-existing processes survived", alive_ok,
          ", ".join(detail) if detail else "all alive")
    check("our GUI process is gone", not pid_alive(our_pid))

    print("\nRESULT:", "ALL OK" if not fails else ("FAILURES: " + ", ".join(fails)))
    print("fresh folder kept for inspection:", fresh)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())

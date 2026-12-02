# -*- coding: utf-8 -*-
"""Phase 3 test (K2): safe exit + system proxy backup/restore.

Runs the TEST instance (D:\\Programs\\BunnySwitch_test, bridge port 8891) with
BUNNY_FORCE_SYSTEM_PROXY=1 so the GUI really writes HKCU proxy settings.

  Part A  graceful exit: proxy set -> exit -> all three values restored,
          backup file removed, foreign ProxyBridge still alive.
  Part B  crash: proxy set -> GUI killed -> next start restores proxy
          from the backup file.

The user's real HKCU proxy values are saved first and put back at the end.
"""
import ctypes
import json
import os
import subprocess
import sys
import time
import urllib.request
from ctypes import wintypes

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
user32 = ctypes.windll.user32
user32.SetProcessDPIAware()

ROOT = r"D:\Programs\BunnySwitch_test"
EXE = os.path.join(ROOT, "BunnySwitch.exe")
CONFIG = os.path.join(ROOT, "config")
SETTINGS = os.path.join(CONFIG, "settings.json")
BACKUP = os.path.join(CONFIG, "system_proxy_backup.json")
GUI_LOG = os.path.join(ROOT, "logs", "gui.log")
LIVE_SETTINGS = r"D:\Programs\BunnySwitch\dist\config\settings.json"
PORT = 8891
TASKKILL = r"C:\Windows\System32\taskkill.exe"
NETSTAT = r"C:\Windows\System32\netstat.exe"
INTERNET_SETTINGS = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"

results = []


def ok(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + detail) if detail else ""))


# ---------------------------------------------------------------- registry

def reg_read():
    import winreg
    out = {}
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, INTERNET_SETTINGS) as key:
        for name in ("ProxyEnable", "ProxyServer", "ProxyOverride"):
            try:
                out[name] = winreg.QueryValueEx(key, name)[0]
            except FileNotFoundError:
                out[name] = None
    return out


def reg_write(values, keep_missing=False):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, INTERNET_SETTINGS, 0,
                        winreg.KEY_ALL_ACCESS) as key:
        for name in ("ProxyEnable", "ProxyServer", "ProxyOverride"):
            value = values.get(name)
            if value is None:
                if not keep_missing:
                    try:
                        winreg.DeleteValue(key, name)
                    except FileNotFoundError:
                        pass
            elif isinstance(value, int):
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
            else:
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)


def broadcast():
    HWND_BROADCAST = 0xFFFF
    WM_SETTINGCHANGE = 0x001A
    user32.SendMessageTimeoutW(HWND_BROADCAST, WM_SETTINGCHANGE, 0,
                               ctypes.c_wchar_p("Software\\Microsoft\\Windows\\CurrentVersion\\Internet Settings"),
                               0x0002, 2000, ctypes.byref(wintypes.DWORD()))


BASELINE = {
    "ProxyEnable": 0,
    "ProxyServer": "test-old-proxy:3128",
    "ProxyOverride": "<local>;*.corp.local",
}


# ---------------------------------------------------------------- helpers

def read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(data, path):
    tmp = path + ".test-tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def log_size():
    try:
        return os.path.getsize(GUI_LOG)
    except OSError:
        return 0


def log_tail(from_pos):
    try:
        with open(GUI_LOG, "r", encoding="utf-8", errors="replace") as f:
            f.seek(from_pos)
            return f.read()
    except OSError:
        return ""


def wait_until(pred, timeout, step=0.3):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if pred():
                return True
        except Exception:
            pass
        time.sleep(step)
    return False


def ping_ok():
    try:
        with urllib.request.urlopen(
                "http://127.0.0.1:%d/bunny-bridge-ping" % PORT, timeout=2) as r:
            return "OK BunnySwitch bridge" in r.read().decode("utf-8", "replace")
    except Exception:
        return False


def proc_names():
    out = subprocess.run([r"C:\Windows\System32\tasklist.exe", "/FO", "CSV", "/NH"],
                         capture_output=True, text=True, encoding="utf-8",
                         errors="replace").stdout
    mapping = {}
    for line in out.splitlines():
        cols = [c.strip('"') for c in line.split('","')]
        if len(cols) >= 2:
            try:
                mapping[int(cols[1])] = cols[0]
            except ValueError:
                pass
    return mapping


def proxybridge_pids():
    return sorted(pid for pid, name in proc_names().items()
                  if name.lower() == "proxybridge.exe")


def start_gui(extra_env=None):
    env = dict(os.environ)
    env["BUNNY_NO_ELEVATE"] = "1"
    env["BUNNY_TEST_INSTANCE"] = "1"
    env["BUNNY_BRIDGE_PORT"] = str(PORT)
    env["BUNNY_FORCE_SYSTEM_PROXY"] = "1"
    env.pop("BUNNY_NO_PROXYBRIDGE", None)
    if extra_env:
        env.update(extra_env)
    return subprocess.Popen([EXE, "--show"], cwd=ROOT, env=env)


def stop_gui(proc):
    try:
        subprocess.run([TASKKILL, "/F", "/PID", str(proc.pid)],
                       capture_output=True, timeout=30)
    except Exception:
        pass
    try:
        urllib.request.urlopen(
            "http://127.0.0.1:%d/bunny-bridge-stop" % PORT, timeout=5).read()
    except Exception:
        pass
    try:
        proc.wait(timeout=15)
    except Exception:
        pass


def reset_proxy_state():
    """Clean backup file and set a known user baseline in the registry."""
    if os.path.exists(BACKUP):
        os.remove(BACKUP)
    reg_write(BASELINE)
    broadcast()


def proxy_is_ours():
    values = reg_read()
    return (values["ProxyEnable"] == 1
            and values["ProxyServer"] == "127.0.0.1:%d" % PORT)


# ---------------------------------------------------------------- parts

def part_a(live_pids):
    print("\n--- Part A: graceful exit ---")
    reset_proxy_state()

    pos = log_size()
    proc = start_gui({"BUNNY_TEST_EXIT_MS": "6000"})
    try:
        ok("GUI started (pid %d)" % proc.pid, True)
        ok("system proxy switched to ours",
           wait_until(proxy_is_ours, 90, 0.5),
           str(reg_read()))
        ok("backup file created", os.path.exists(BACKUP), BACKUP)
        if os.path.exists(BACKUP):
            saved = read_json(BACKUP)
            ok("backup keeps the user's original values", saved == BASELINE,
               str(saved))
        ok("bridge answers on %d" % PORT, wait_until(ping_ok, 60, 0.5))

        exited = wait_until(lambda: proc.poll() is not None, 40, 0.5)
        ok("GUI exited by itself", exited, "rc=%s" % proc.poll())

        values = reg_read()
        ok("ProxyEnable restored", values["ProxyEnable"] == BASELINE["ProxyEnable"],
           str(values["ProxyEnable"]))
        ok("ProxyServer restored", values["ProxyServer"] == BASELINE["ProxyServer"],
           str(values["ProxyServer"]))
        ok("ProxyOverride restored", values["ProxyOverride"] == BASELINE["ProxyOverride"],
           str(values["ProxyOverride"]))
        ok("backup file removed after restore", not os.path.exists(BACKUP), BACKUP)

        tail = log_tail(pos)
        ok("log: proxy enabled", "Включён системный прокси" in tail, "")
        ok("log: proxy restored", "Системный прокси восстановлен из резерва" in tail,
           " | ".join(l for l in tail.splitlines() if "прокси" in l.lower()))

        alive = proxybridge_pids()
        ok("foreign ProxyBridge still alive", live_pids and all(p in alive for p in live_pids),
           "before=%s after=%s" % (live_pids, alive))
    finally:
        if proc.poll() is None:
            stop_gui(proc)


def part_b(live_pids):
    print("\n--- Part B: crash then restart ---")
    reset_proxy_state()

    proc = start_gui()
    try:
        ok("system proxy switched to ours (run 1)",
           wait_until(proxy_is_ours, 90, 0.5), str(reg_read()))
        ok("backup file created (run 1)", os.path.exists(BACKUP), BACKUP)
        killed = subprocess.run([TASKKILL, "/F", "/PID", str(proc.pid)],
                                capture_output=True, timeout=30).returncode == 0
        ok("GUI killed hard (simulated crash)", killed, "pid %d" % proc.pid)
        time.sleep(1.5)
        ok("proxy left enabled after crash (as expected)",
           reg_read()["ProxyEnable"] == 1, str(reg_read()["ProxyEnable"]))
        ok("backup survived the crash", os.path.exists(BACKUP), BACKUP)
    finally:
        if proc.poll() is None:
            stop_gui(proc)

    # Second start, WITHOUT forcing the proxy: startup must restore from backup.
    pos = log_size()
    env = dict(os.environ)
    env["BUNNY_NO_ELEVATE"] = "1"
    env["BUNNY_TEST_INSTANCE"] = "1"
    env["BUNNY_BRIDGE_PORT"] = str(PORT)
    env["BUNNY_NO_PROXYBRIDGE"] = "1"
    env.pop("BUNNY_FORCE_SYSTEM_PROXY", None)
    proc2 = subprocess.Popen([EXE, "--show"], cwd=ROOT, env=env)
    try:
        ok("GUI restarted", wait_until(ping_ok, 90, 0.5))
        ok("proxy restored at startup from backup",
           wait_until(lambda: reg_read() == BASELINE, 60, 0.5), str(reg_read()))
        ok("backup file removed at startup", not os.path.exists(BACKUP), BACKUP)
        tail = log_tail(pos)
        ok("log: restored after crash",
           "Восстановлен системный прокси после прошлого сбоя" in tail,
           " | ".join(l for l in tail.splitlines() if "прокси" in l.lower()))
    finally:
        stop_gui(proc2)

    alive = proxybridge_pids()
    ok("foreign ProxyBridge still alive (part B)", live_pids and all(p in alive for p in live_pids),
       "before=%s after=%s" % (live_pids, alive))


def main():
    original_settings = read_json(SETTINGS) if os.path.exists(SETTINGS) else None
    original_proxy = reg_read()
    live = read_json(LIVE_SETTINGS)
    test = original_settings or {}
    same_apps = live.get("apps") == test.get("apps")
    ok("test apps == live apps (profile rewrite safe)", same_apps,
       "test=%s live=%s" % (test.get("apps"), live.get("apps")))

    live_pids = proxybridge_pids()
    ok("live ProxyBridge present before tests", bool(live_pids), str(live_pids))

    try:
        only = (sys.argv[1].upper() if len(sys.argv) > 1 else "")
        if only in ("", "A"):
            part_a(live_pids)
        if only in ("", "B"):
            part_b(live_pids)
    finally:
        reg_write(original_proxy)
        broadcast()
        if original_settings is not None:
            write_json(original_settings, SETTINGS)
        if os.path.exists(BACKUP):
            os.remove(BACKUP)

    failed = [r for r in results if not r[1]]
    print("\n%d checks, %d failed" % (len(results), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

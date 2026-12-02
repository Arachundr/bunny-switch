# -*- coding: utf-8 -*-
"""Phase 2 test: self-healing of the bridge (K3) and ProxyBridge watchdog.

Part A (safe): test instance, BUNNY_NO_PROXYBRIDGE=1.
  kill the bunny_runner.exe that listens on 8891 -> GUI must restart it within
  ~10 s (2 failed pings + 30 s wait window) and show "Подключено" again.

Part B (careful): test instance with ProxyBridge enabled.
  settings.json of the test stand is identical to the live one, so the profile
  written at startup is the same; the live bridge on 8899 is not touched.
  kill ProxyBridge.exe -> watchdog must start it again (service RUNNING, process gone).
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from ctypes import wintypes
import ctypes

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
user32 = ctypes.windll.user32
user32.SetProcessDPIAware()

ROOT = r"D:\Programs\BunnySwitch_test"
EXE = os.path.join(ROOT, "BunnySwitch.exe")
SETTINGS = os.path.join(ROOT, "config", "settings.json")
GUI_LOG = os.path.join(ROOT, "logs", "gui.log")
LIVE_SETTINGS = r"D:\Programs\BunnySwitch\dist\config\settings.json"
PORT = 8891
TASKKILL = r"C:\Windows\System32\taskkill.exe"
NETSTAT = r"C:\Windows\System32\netstat.exe"

results = []


def ok(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + detail) if detail else ""))


def read_json(path=SETTINGS):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(data, path=SETTINGS):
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


def text_of(hwnd):
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def pid_of(hwnd):
    p = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
    return p.value


def find_window(pid):
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _l):
        if pid_of(hwnd) == pid and text_of(hwnd).startswith("BunnySwitch"):
            found.append(hwnd)
        return True

    user32.EnumWindows(cb, 0)
    return found[0] if found else None


def child_texts(pid):
    out = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def child_cb(hwnd, _l):
        t = text_of(hwnd)
        if t:
            out.append(t)
        return True

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def top_cb(hwnd, _l):
        if pid_of(hwnd) == pid:
            user32.EnumChildWindows(hwnd, child_cb, 0)
        return True

    user32.EnumWindows(top_cb, 0)
    return out


def has_status(pid, needle):
    return any(needle in t for t in child_texts(pid))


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


def listening_pid(port):
    out = subprocess.run([NETSTAT, "-ano"], capture_output=True, text=True,
                         encoding="utf-8", errors="replace").stdout
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[0].upper() == "TCP" \
                and parts[1].endswith(":%d" % port) and parts[3].upper() == "LISTENING":
            try:
                return int(parts[4])
            except ValueError:
                pass
    return None


def proc_names():
    """pid -> image name via tasklist csv."""
    out = subprocess.run([r"C:\Windows\System32\tasklist.exe", "/FO", "CSV", "/NH"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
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
    return [pid for pid, name in proc_names().items()
            if name.lower() == "proxybridge.exe"]


def kill_pid(pid):
    return subprocess.run([TASKKILL, "/F", "/PID", str(pid)],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace").returncode


def start_gui(no_proxybridge):
    env = dict(os.environ)
    if no_proxybridge:
        env["BUNNY_NO_PROXYBRIDGE"] = "1"
    else:
        env.pop("BUNNY_NO_PROXYBRIDGE", None)
    env["BUNNY_NO_ELEVATE"] = "1"
    env["BUNNY_TEST_INSTANCE"] = "1"
    env["BUNNY_BRIDGE_PORT"] = str(PORT)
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


def part_a(original):
    print("\n--- Part A: bridge self-heal ---")
    proc = start_gui(True)
    try:
        ok("GUI window appeared", wait_until(lambda: find_window(proc.pid), 90, 1.0),
           "pid %d" % proc.pid)
        ok("bridge answers on %d" % PORT, wait_until(ping_ok, 60, 1.0))
        pid0 = listening_pid(PORT)
        names = proc_names()
        ok("bridge owner is bunny_runner.exe", pid0 and names.get(pid0, "").lower() == "bunny_runner.exe",
           "%s -> %s" % (pid0, names.get(pid0)))

        pos = log_size()
        ok("killed bridge pid", pid0 and kill_pid(pid0) == 0, str(pid0))
        ok("bridge went down", wait_until(lambda: not ping_ok(), 15, 0.5))

        t0 = time.time()
        up = wait_until(ping_ok, 75, 0.5)
        elapsed = time.time() - t0
        ok("bridge came back by itself", up, "after %.1f s" % elapsed)
        ok("recovery faster than 75 s", up and elapsed < 75, "%.1f s" % elapsed)

        pid1 = listening_pid(PORT)
        ok("bridge restarted as a new process", pid1 and pid1 != pid0,
           "%s -> %s" % (pid0, pid1))
        tail = log_tail(pos)
        ok("log: bridge was down", "Мост не отвечает" in tail, "")
        ok("log: restart attempt 1/3", "Перезапуск моста 1/3" in tail, "")
        ok("log: bridge recovered",
           wait_until(lambda: "Мост восстановлен" in log_tail(pos), 15, 0.5),
           [l for l in log_tail(pos).splitlines() if "Мост" in l][-1:] and
           [l for l in log_tail(pos).splitlines() if "Мост" in l][-1])
        ok("status shows Подключено again",
           wait_until(lambda: has_status(proc.pid, "Подключено"), 30, 0.5))
    finally:
        stop_gui(proc)


def part_b(original):
    print("\n--- Part B: ProxyBridge watchdog ---")
    live, test = read_json(LIVE_SETTINGS), read_json(SETTINGS)
    if live.get("apps") != test.get("apps"):
        ok("test apps == live apps (profile safe to rewrite)", False,
           "test=%s live=%s" % (test.get("apps"), live.get("apps")))
        return
    ok("test apps == live apps (profile safe to rewrite)", True, "")

    proc = start_gui(False)
    try:
        ok("GUI window appeared (ProxyBridge on)",
           wait_until(lambda: find_window(proc.pid), 90, 1.0), "pid %d" % proc.pid)
        ok("bridge answers on %d" % PORT, wait_until(ping_ok, 90, 1.0))
        ok("ProxyBridge process running",
           wait_until(lambda: bool(proxybridge_pids()), 60, 1.0),
           str(proxybridge_pids()))

        pos = log_size()
        victims = proxybridge_pids()
        for pid in victims:
            kill_pid(pid)
        ok("killed ProxyBridge", wait_until(lambda: not proxybridge_pids(), 20, 0.5),
           str(victims))

        t0 = time.time()
        back = wait_until(lambda: bool(proxybridge_pids()), 60, 0.5)
        elapsed = time.time() - t0
        ok("ProxyBridge came back by itself", back, "after %.1f s" % elapsed)
        tail = log_tail(pos)
        ok("log: service up but process gone", "служба есть, процесса нет" in tail,
           [l for l in tail.splitlines() if "ProxyBridge" in l][-1:] and
           [l for l in tail.splitlines() if "ProxyBridge" in l][-1])
    finally:
        stop_gui(proc)


def main():
    original = read_json() if os.path.exists(SETTINGS) else None
    only = (sys.argv[1].upper() if len(sys.argv) > 1 else "")
    try:
        if only in ("", "A"):
            part_a(original)
        if only in ("", "B"):
            part_b(original)
    finally:
        if original is not None:
            write_json(original)
        # live bridge must still answer
        try:
            with urllib.request.urlopen(
                    "http://127.0.0.1:8899/bunny-bridge-ping", timeout=5) as r:
                ok("live bridge on 8899 still healthy",
                   "OK BunnySwitch bridge" in r.read().decode("utf-8", "replace"))
        except Exception as e:
            ok("live bridge on 8899 still healthy", False, str(e))
        ok("ProxyBridge process present at the end", bool(proxybridge_pids()),
           str(proxybridge_pids()))

    failed = [r for r in results if not r[1]]
    print("\n%d checks, %d failed" % (len(results), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

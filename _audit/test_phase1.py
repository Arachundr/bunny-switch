# -*- coding: utf-8 -*-
"""Phase 1 test: GUI SaveSettings must not roll back bridge-owned settings.

Runs the isolated test instance (own config/logs in D:\Programs\BunnySwitch_test),
clicks the "autostart" checkbox like a user would and checks that
provider/current_server/autoswitch survive while apps are written.
Also checks the corrupt-JSON path: error in log, file untouched.
"""
import ctypes
import json
import os
import subprocess
import sys
import time
import urllib.request
from ctypes import wintypes

user32 = ctypes.windll.user32
user32.SetProcessDPIAware()

ROOT = r"D:\Programs\BunnySwitch_test"
EXE = os.path.join(ROOT, "BunnySwitch.exe")
SETTINGS = os.path.join(ROOT, "config", "settings.json")
GUI_LOG = os.path.join(ROOT, "logs", "gui.log")
PORT = 8891
CHECKBOX_TEXT = "Запускать при входе"
BM_CLICK = 0x00F5
BM_GETCHECK = 0x00F0
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
MK_LBUTTON = 0x0001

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


def find_child_by_text(pid, wanted):
    """Checkbox lives under the main form; scan every top window of the pid."""
    target = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def child_cb(hwnd, _l):
        if text_of(hwnd).strip() == wanted and not target:
            target.append(hwnd)
        return True

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def top_cb(hwnd, _l):
        if pid_of(hwnd) == pid and not target:
            user32.EnumChildWindows(hwnd, child_cb, 0)
        return True

    user32.EnumWindows(top_cb, 0)
    return target[0] if target else None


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


def bridge_text(path):
    with urllib.request.urlopen(
        "http://127.0.0.1:%d%s" % (PORT, path), timeout=10
    ) as r:
        return r.read().decode("utf-8", "replace")


def wait_value(pred, timeout, step=0.3):
    """Returns the first truthy value produced by pred, or None."""
    end = time.time() + timeout
    while time.time() < end:
        try:
            value = pred()
        except Exception:
            value = None
        if value:
            return value
        time.sleep(step)
    return None


def click(hwnd):
    """Real mouse press/release inside the control without moving the cursor."""
    rect = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    x = max(2, (rect.right - rect.left) // 2)
    y = max(2, (rect.bottom - rect.top) // 2)
    lparam = (y << 16) | x
    user32.PostMessageW(hwnd, WM_LBUTTONDOWN, MK_LBUTTON, lparam)
    time.sleep(0.05)
    user32.PostMessageW(hwnd, WM_LBUTTONUP, 0, lparam)
    time.sleep(0.05)


def check_state(hwnd):
    return user32.SendMessageW(hwnd, BM_GETCHECK, 0, 0)


def start_gui():
    env = dict(os.environ)
    env["BUNNY_NO_PROXYBRIDGE"] = "1"
    env["BUNNY_NO_ELEVATE"] = "1"
    env["BUNNY_TEST_INSTANCE"] = "1"
    env["BUNNY_BRIDGE_PORT"] = str(PORT)
    return subprocess.Popen([EXE, "--show"], cwd=ROOT, env=env)


def stop_gui(proc):
    try:
        subprocess.run(["taskkill", "/F", "/PID", str(proc.pid)],
                       capture_output=True, timeout=30)
    except Exception:
        pass
    try:
        urllib.request.urlopen(
            "http://127.0.0.1:%d/bunny-bridge-stop" % PORT, timeout=5).read()
    except Exception:
        pass


def main():
    original = read_json() if os.path.exists(SETTINGS) else None

    # state as if written by the bridge
    data = dict(original or {})
    data["provider"] = "browsec"
    data["current_server"] = "lv_test_server"
    data["autoswitch"] = False
    data["apps"] = ["Telegram.exe", "python.exe"]
    data["env_apps"] = []
    data["autostart"] = False
    write_json(data)
    before = read_json()

    proc = start_gui()
    try:
        ok("GUI window appeared", wait_until(lambda: find_window(proc.pid), 90, 1.0),
           "pid %d" % proc.pid)
        hwnd_chk = wait_value(
            lambda: find_child_by_text(proc.pid, CHECKBOX_TEXT), 60, 0.5)
        ok("autostart checkbox found", hwnd_chk,
           "handle %s" % (hex(hwnd_chk) if hwnd_chk else "-"))
        if not hwnd_chk:
            return

        ok("test bridge answering on %d" % PORT,
           wait_until(lambda: "OK" in bridge_text("/bunny-bridge-ping"), 60, 1.0))
        time.sleep(2)

        # ---- case 1: bridge-owned fields change while the GUI is running,
        # then the user clicks a checkbox: GUI must not roll them back.
        pre = read_json()
        bridge_state = dict(pre)
        bridge_state["provider"] = "dp"
        bridge_state["current_server"] = "dp_test_node"
        bridge_state["autoswitch"] = True
        write_json(bridge_state)          # written by the bridge (atomic replace)
        start_pos = log_size()
        click(hwnd_chk)
        flipped = wait_until(
            lambda: read_json().get("autostart") != pre["autostart"], 20)
        after = read_json()
        ok("click wrote autostart into settings.json", flipped,
           "before=%s after=%s" % (pre["autostart"], after.get("autostart")))
        ok("autostart toggled", after.get("autostart") == (not pre["autostart"]))
        ok("apps preserved", after.get("apps") == before["apps"], str(after.get("apps")))
        ok("provider not rolled back", after.get("provider") == "dp",
           str(after.get("provider")))
        ok("current_server not rolled back",
           after.get("current_server") == "dp_test_node",
           str(after.get("current_server")))
        ok("autoswitch not rolled back", after.get("autoswitch") is True,
           str(after.get("autoswitch")))
        ok("providers/failover kept",
           isinstance(after.get("providers"), dict)
           and after.get("failover") == before.get("failover"))
        ok("no leftover .tmp", not os.path.exists(SETTINGS + ".tmp"))
        tail = log_tail(start_pos)
        ok("startup toggle logged",
           wait_until(lambda: "Автозапуск" in log_tail(start_pos), 25, 0.5),
           tail.strip().splitlines()[-1] if tail.strip() else "(no log)")

        # ---- case 2: bridge write must keep GUI fields
        resp = json.loads(bridge_text("/bunny-bridge-autoswitch?on=0"))
        ok("bridge autoswitch endpoint ok", resp.get("ok") is True, str(resp))
        time.sleep(0.5)
        after_bridge = read_json()
        ok("bridge kept GUI autostart",
           after_bridge.get("autostart") == after.get("autostart"),
           str(after_bridge.get("autostart")))
        ok("bridge kept GUI apps", after_bridge.get("apps") == after.get("apps"))
        ok("bridge wrote autoswitch", after_bridge.get("autoswitch") is False)

        # ---- case 3: corrupt settings.json
        corrupt = '{ "apps": [ "Telegram.exe",'
        with open(SETTINGS, "w", encoding="utf-8") as f:
            f.write(corrupt)
        log_pos = log_size()
        click(hwnd_chk)
        time.sleep(3)
        with open(SETTINGS, "r", encoding="utf-8") as f:
            still = f.read()
        ok("corrupt file not overwritten", still == corrupt, repr(still[:40]))
        tail = log_tail(log_pos)
        ok("corrupt case logged", "не удалось перечитать" in tail,
           tail.strip().splitlines()[-1] if tail.strip() else "(no log)")
        ok("no temp file after failed save", not os.path.exists(SETTINGS + ".tmp"))
    finally:
        stop_gui(proc)
        if original is not None:
            write_json(original)
        else:
            try:
                os.remove(SETTINGS)
            except OSError:
                pass

    failed = [r for r in results if not r[1]]
    print("\n%d checks, %d failed" % (len(results), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

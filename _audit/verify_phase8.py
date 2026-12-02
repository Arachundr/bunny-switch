# -*- coding: utf-8 -*-
"""Phase 8 test: UI DPI scaling, first run, close-to-tray prompt, dynamic servers.

Runs the isolated test instance (D:\\Programs\\BunnySwitch_test, port 8891).
Checks:
  1) layout scales with DPI (BUNNY_TEST_UI_DPI 96 -> 940x640, 144 -> 1410x960);
  2) first run (no first_run_done) shows the window, next run without --show goes to tray;
  3) X with close_action='' shows the tray/exit prompt; 'tray' hides silently; 'exit' quits;
  4) server list is built from /bunny-bridge-status (no hardcoded Bunny radios in source);
  5) exe.config requests PerMonitorV2 and UI source has tooltips + DpiChanged handler.
"""
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from ctypes import wintypes

user32 = ctypes.windll.user32
user32.SetProcessDPIAware()

ROOT = r"D:\Programs\BunnySwitch_test"
SRC = r"D:\Programs\BunnySwitch\build\BunnySwitch.cs"
EXE = os.path.join(ROOT, "BunnySwitch.exe")
CFG = os.path.join(ROOT, "BunnySwitch.exe.config")
SETTINGS = os.path.join(ROOT, "config", "settings.json")
DIST_CFG = r"D:\Programs\BunnySwitch\dist\BunnySwitch.exe.config"
PORT = 8891

WM_CLOSE = 0x0010
results = []


def ok(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + detail) if detail else ""))


def read_settings():
    with open(SETTINGS, "r", encoding="utf-8") as f:
        return json.load(f)


def write_settings(data):
    tmp = SETTINGS + ".test-tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, SETTINGS)


def stop_bridge():
    try:
        urllib.request.urlopen("http://127.0.0.1:%d/bunny-bridge-stop" % PORT, timeout=3).read()
    except Exception:
        pass


def start(exe_args=(), dpi=None, wait=3.0):
    env = dict(os.environ)
    env["BUNNY_NO_PROXYBRIDGE"] = "1"
    env["BUNNY_NO_ELEVATE"] = "1"
    env["BUNNY_TEST_INSTANCE"] = "1"
    env["BUNNY_BRIDGE_PORT"] = str(PORT)
    if dpi is not None:
        env["BUNNY_TEST_UI_DPI"] = str(dpi)
    p = subprocess.Popen([EXE] + list(exe_args), cwd=ROOT, env=env)
    time.sleep(wait)
    return p


def stop(proc):
    try:
        proc.terminate()
    except Exception:
        pass
    try:
        proc.wait(timeout=5)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
    stop_bridge()


def find_windows(pid):
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        p = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value == pid:
            n = user32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            found.append((hwnd, buf.value, bool(user32.IsWindowVisible(hwnd))))
        return True

    user32.EnumWindows(cb, 0)
    return found


def main_window(pid):
    for hwnd, title, visible in find_windows(pid):
        if visible and title.startswith("BunnySwitch \u2014"):
            return hwnd
    return None


def client_size(hwnd):
    r = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(r))
    return (r.right - r.left, r.bottom - r.top)


def wait_window(pid, timeout=8.0):
    end = time.time() + timeout
    while time.time() < end:
        hwnd = main_window(pid)
        if hwnd:
            return hwnd
        time.sleep(0.25)
    return None


def main():
    if not os.path.exists(EXE):
        print("NO_EXE")
        return 2
    original = read_settings()

    try:
        # ---- 1. DPI scaling -------------------------------------------------
        write_settings(dict(original))
        p = start(["--show"], dpi=96)
        hwnd = wait_window(p.pid)
        ok("100%: window shown", hwnd is not None)
        if hwnd:
            size = client_size(hwnd)
            ok("100%: client 940x640", size == (940, 640), str(size))
            user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
            time.sleep(0.5)
        stop(p)

        write_settings(dict(original))
        p = start(["--show"], dpi=144)
        hwnd = wait_window(p.pid)
        if hwnd:
            size = client_size(hwnd)
            ok("150%: client 1410x960", size == (1410, 960), str(size))
        else:
            ok("150%: window shown", False)
        stop(p)

        # ---- 2. first run shows, later run hides ---------------------------
        cfg = dict(original)
        cfg.pop("first_run_done", None)
        cfg.pop("close_action", None)  # иначе крестик закроется молча, без диалога
        write_settings(cfg)
        p = start(dpi=144)
        hwnd = wait_window(p.pid)
        ok("first run shows window without --show", hwnd is not None)
        if hwnd:
            user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)  # close_action "" -> prompt appears
        # Диалог создаётся не мгновенно: ждём его появления до 6 секунд.
        dialogs = []
        end = time.time() + 6.0
        while time.time() < end:
            dialogs = [t for _, t, v in find_windows(p.pid) if v and t == "BunnySwitch"]
            if dialogs:
                break
            time.sleep(0.25)
        ok("X with no remembered choice shows tray/exit prompt", len(dialogs) >= 1)
        for h, t, v in find_windows(p.pid):
            if v and t == "BunnySwitch":
                user32.PostMessageW(h, WM_CLOSE, 0, 0)  # cancel the prompt
        time.sleep(0.4)
        stop(p)
        ok("first run recorded first_run_done",
           bool(read_settings().get("first_run_done")))

        write_settings(dict(read_settings(), first_run_done=True))
        p = start(dpi=144)
        time.sleep(2.0)
        vis = [t for _, t, v in find_windows(p.pid) if v and t.startswith("BunnySwitch")]
        ok("next run without --show goes to tray", vis == [], str(vis))
        p.terminate()
        stop(p)

        # ---- 3. remembered close behaviour --------------------------------
        for action, expect in (("tray", True), ("exit", False)):
            cfg = dict(original)
            cfg["first_run_done"] = True
            cfg["close_action"] = action
            write_settings(cfg)
            p = start(["--show"], dpi=144)
            hwnd = wait_window(p.pid)
            if not hwnd:
                ok("close_action '%s': window shown" % action, False)
                stop(p)
                continue
            user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
            end = time.time() + 6.0
            while time.time() < end and p.poll() is None:
                time.sleep(0.25)
            alive = p.poll() is None
            ok("close_action '%s': process alive=%s" % (action, alive), alive == expect)
            if action == "tray" and alive:
                still_visible = any(v for _, t, v in find_windows(p.pid)
                                    if t.startswith("BunnySwitch"))
                ok("close_action 'tray': window hidden", not still_visible)
            stop(p)

        # ---- 4. static checks --------------------------------------------
        with open(SRC, "r", encoding="utf-8") as f:
            src = f.read()
        ok("no hardcoded Bunny radios in source",
           not re.search(r"\brbFrankfurt\b|\brbNetherlands\b|\brbVienna\b", src))
        ok("server list built from status", 'data["servers"]' in src or "ApplyServers(" in src)
        ok("switch supports provider:server", 'provider + ":" + key' in src)
        ok("tooltips on apply/launch", "tips.SetToolTip(btnApply" in src and "tips.SetToolTip(btnLaunch" in src)
        ok("DpiChanged handler present", "OnDpiChanged" in src)
        ok("exe.config ships PerMonitorV2",
           os.path.exists(DIST_CFG) and "PerMonitorV2" in open(DIST_CFG, encoding="utf-8").read())
        ok("test instance has exe.config", os.path.exists(CFG))

        # ---- 5. bridge advertises servers/providers -----------------------
        p = start(["--show"], dpi=144)
        time.sleep(2.0)
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/bunny-bridge-status" % PORT, timeout=5) as r:
                status = json.load(r)
            ok("status exposes servers list", isinstance(status.get("servers"), list))
            ok("status exposes providers list", isinstance(status.get("providers"), list))
        except Exception as e:
            ok("status reachable", False, str(e))
        stop(p)
    finally:
        write_settings(original)

    passed = sum(1 for _, c, _ in results if c)
    print("\n%d/%d checks passed" % (passed, len(results)))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())

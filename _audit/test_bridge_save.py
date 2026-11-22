# -*- coding: utf-8 -*-
"""Direct tests for bunny_bridge.save_settings(): merge, corrupt file, read retry."""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import ctypes
from ctypes import wintypes

BRIDGE = r"D:\Programs\BunnySwitch\dist\bridge\bunny_bridge.py"
sys.path.insert(0, os.path.dirname(BRIDGE))
spec = importlib.util.spec_from_file_location("bunny_bridge_under_test", BRIDGE)
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)

results = []


def ok(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + detail) if detail else ""))


LOG = []


def main():
    tmpdir = tempfile.mkdtemp(prefix="bstest-")
    path = os.path.join(tmpdir, "settings.json")
    bridge.CONFIG_DIR = tmpdir
    bridge.SETTINGS = path
    bridge.log = lambda msg: LOG.append(str(msg))

    with bridge._lock:
        bridge._state["provider"] = "browsec"
        bridge._state["server"] = "lv_1"
        bridge._state["autoswitch"] = False

    base = {
        "provider": "bunny",
        "current_server": "vienna_free",
        "autoswitch": True,
        "apps": ["Telegram.exe", "python.exe"],
        "env_apps": [{"name": "Hermes", "path": "C:\\x.py"}],
        "autostart": True,
        "failover": ["bunny", "dp"],
    }

    # 1) normal merge: bridge fields win, GUI fields untouched
    with open(path, "w", encoding="utf-8") as f:
        json.dump(base, f)
    bridge.save_settings()
    data = json.load(open(path, encoding="utf-8"))
    ok("provider written", data.get("provider") == "browsec", data.get("provider"))
    ok("server written", data.get("current_server") == "lv_1", data.get("current_server"))
    ok("autoswitch written", data.get("autoswitch") is False)
    ok("apps kept", data.get("apps") == base["apps"])
    ok("env_apps kept", data.get("env_apps") == base["env_apps"])
    ok("autostart kept", data.get("autostart") is True)
    ok("failover kept", data.get("failover") == base["failover"])
    ok("no temp left", not os.path.exists(path + ".tmp"))

    # 2) corrupt JSON: skip, file untouched, logged
    corrupt = '{"apps": ['
    with open(path, "w", encoding="utf-8") as f:
        f.write(corrupt)
    LOG.clear()
    t0 = time.time()
    bridge.save_settings()
    elapsed = time.time() - t0
    ok("corrupt file untouched", open(path, encoding="utf-8").read() == corrupt)
    ok("corrupt case logged", any("skipped" in m for m in LOG), " | ".join(LOG))
    ok("corrupt case fast (no OSError retry loop)", elapsed < 0.5,
       "%.2fs" % elapsed)

    # 3) transient lock: open() fails with OSError, retry must succeed
    with open(path, "w", encoding="utf-8") as f:
        json.dump(base, f)
    kernel32 = ctypes.windll.kernel32
    GENERIC_READ = 0x80000000
    OPEN_EXISTING = 3
    released = threading.Event()

    def hold_lock():
        h = kernel32.CreateFileW(path, GENERIC_READ, 0, None, OPEN_EXISTING, 0, None)
        time.sleep(0.25)
        kernel32.CloseHandle(h)
        released.set()

    threading.Thread(target=hold_lock, daemon=True).start()
    time.sleep(0.05)
    LOG.clear()
    t0 = time.time()
    bridge.save_settings()
    elapsed = time.time() - t0
    data = json.load(open(path, encoding="utf-8"))
    ok("retry survived transient lock",
       data.get("provider") == "browsec" and data.get("apps") == base["apps"],
       "%.2fs logs=%s" % (elapsed, " | ".join(LOG) or "-"))
    ok("lock was actually hit", elapsed > 0.05, "%.2fs" % elapsed)

    shutil.rmtree(tmpdir, ignore_errors=True)
    failed = [r for r in results if not r[1]]
    print("\n%d checks, %d failed" % (len(results), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

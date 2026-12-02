# -*- coding: utf-8 -*-
"""Falsification for phase 3: the pre-fix exe must fail the same checks.

Runs the phase-1 era exe (BunnySwitch.exe.bak-phase1) with the proxy forced on.
It knows nothing about BUNNY_FORCE_SYSTEM_PROXY / the backup file, so it must
leave ProxyEnable=0 and create no backup -- i.e. the phase 3 test would fail.
Safe: BUNNY_NO_PROXYBRIDGE=1, so ancient ExitApp/Restart logic never touches
ProxyBridge. Restores registry and the test exe afterwards.
"""
import json
import os
import shutil
import subprocess
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_phase3 as t3

ROOT = t3.ROOT
EXE = t3.EXE
OLD = os.path.join(ROOT, "BunnySwitch.exe.bak-phase1")
SAVED = os.path.join(ROOT, "BunnySwitch.exe.bak-phase3")

original_proxy = t3.reg_read()
t3.reset_proxy_state()

if not os.path.exists(OLD):
    print("no old exe, nothing to compare")
    sys.exit(2)
shutil.copy2(EXE, SAVED)
shutil.copy2(OLD, EXE)

env = dict(os.environ)
env["BUNNY_NO_ELEVATE"] = "1"
    env["BUNNY_TEST_INSTANCE"] = "1"
env["BUNNY_BRIDGE_PORT"] = str(t3.PORT)
env["BUNNY_NO_PROXYBRIDGE"] = "1"
env["BUNNY_FORCE_SYSTEM_PROXY"] = "1"
proc = subprocess.Popen([EXE, "--show"], cwd=ROOT, env=env)
try:
    started = t3.wait_until(t3.ping_ok, 90, 0.5)
    time.sleep(5)
    ours = t3.proxy_is_ours()
    backup = os.path.exists(t3.BACKUP)
    print("old exe started:", started)
    print("old exe switched proxy to ours:", ours, "(expected False)")
    print("old exe created backup file:", backup, "(expected False)")
    print("FALSIFIED" if (started and not ours and not backup) else "NOT FALSIFIED")
finally:
    subprocess.run([t3.TASKKILL, "/F", "/PID", str(proc.pid)],
                   capture_output=True, timeout=30)
    try:
        t3.urllib.request.urlopen(
            "http://127.0.0.1:%d/bunny-bridge-stop" % t3.PORT, timeout=5).read()
    except Exception:
        pass
    t3.reg_write(original_proxy)
    t3.broadcast()
    if os.path.exists(t3.BACKUP):
        os.remove(t3.BACKUP)
    shutil.copy2(SAVED, EXE)
    os.remove(SAVED)
    print("test exe restored")

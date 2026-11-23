# -*- coding: utf-8 -*-
"""Phase 7 verification: copied-folder selftest path, Cyrillic launcher, default port."""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = r"D:\Programs\BunnySwitch"
PY = os.path.join(ROOT, "dist", "python", "python.exe")
TMPROOT = r"C:\Users\nelom\AppData\Local\Temp\opencode"
fails = []


def check(name, ok, detail=""):
    print(("  [OK]  " if ok else "  [FAIL]") + " " + name + ((" :: " + detail) if detail else ""))
    if not ok:
        fails.append(name)


# ---------------------------------------------------------------- 1. copied folder
print("1) selftest.py defines config relative to its location")
copy_dir = os.path.join(TMPROOT, "Зайчик_копия")
if os.path.isdir(copy_dir):
    shutil.rmtree(copy_dir)
os.makedirs(os.path.join(copy_dir, "config"))
for name in ("selftest.py", "providers.py", "bunny_api.py", "bunny_bridge.py"):
    shutil.copy2(os.path.join(ROOT, "build", name), os.path.join(copy_dir, name))
# place a marker config in the copy
marker = {"current_server": "MARKER_COPY"}
with open(os.path.join(copy_dir, "config", "settings.json"), "w", encoding="utf-8") as f:
    json.dump(marker, f)

probe = (
    "import sys, os; sys.path.insert(0, r'%s'); import selftest; "
    "print(selftest.config_path())" % copy_dir
)
p = subprocess.run([PY, "-c", probe], capture_output=True, text=True,
                   encoding="utf-8", errors="replace",
                   env={**os.environ, "PYTHONIOENCODING": "utf-8"})
resolved = p.stdout.strip().splitlines()[-1] if p.stdout.strip() else ""
print("   resolved:", resolved)
check("config points at the copy, not D:/Programs",
      os.path.normcase(resolved).startswith(os.path.normcase(copy_dir)),
      resolved)
check("config points at copy/config/settings.json",
      os.path.normcase(resolved) == os.path.normcase(
          os.path.join(copy_dir, "config", "settings.json")))

# also verify repo build/ resolves to dist/config
probe2 = "import sys, os; sys.path.insert(0, r'%s'); import selftest; print(selftest.config_path())" % os.path.join(ROOT, "build")
p2 = subprocess.run([PY, "-c", probe2], capture_output=True, text=True,
                    encoding="utf-8", errors="replace",
                    env={**os.environ, "PYTHONIOENCODING": "utf-8"})
resolved2 = p2.stdout.strip().splitlines()[-1] if p2.stdout.strip() else ""
check("repo build/selftest.py resolves to dist/config",
      os.path.normcase(resolved2) == os.path.normcase(
          os.path.join(ROOT, "dist", "config", "settings.json")), resolved2)

# ---------------------------------------------------------------- 2. Cyrillic launcher
print("\n2) [env] launcher survives a Cyrillic path (UTF-8 no BOM + chcp 65001)")
cyr = os.path.join(TMPROOT, "Русская папка", "подпапка")
os.makedirs(cyr, exist_ok=True)
target = os.path.join(cyr, "цель.cmd")
with open(target, "w", encoding="utf-8") as f:
    f.write("@echo off\r\necho TARGET_RAN\r\n")
launcher = os.path.join(TMPROOT, "Русская папка", "launcher.cmd")
# exactly the layout WriteEnvLauncher now produces (UTF-8 no BOM, chcp first)
body = (
    "@echo off\r\n"
    "%SystemRoot%\\System32\\chcp.com 65001 >nul\r\n"
    "set \"HTTP_PROXY=http://127.0.0.1:8899\"\r\n"
    "cd /d \"" + cyr + "\"\r\n"
    "call \"" + target + "\"\r\n"
    "echo WHERE=%CD%\r\n"
)
with open(launcher, "w", encoding="utf-8", newline="") as f:
    f.write(body)
p3 = subprocess.run(["C:\\Windows\\System32\\cmd.exe", "/c", launcher],
                    capture_output=True)
out = p3.stdout.decode("utf-8", "replace")
check("launcher ran target in Cyrillic path", "TARGET_RAN" in out, out.strip()[:80])
check("cd reached the Cyrillic folder (no '?')", "подпапка" in out and "?" not in out.split("WHERE=")[-1], out.strip()[:120])
check("source uses UTF-8 no BOM writer",
      "new UTF8Encoding(false)" in open(os.path.join(ROOT, "build", "BunnySwitch.cs"),
                                        encoding="utf-8").read())

# ---------------------------------------------------------------- 3. default port 8899
print("\n3) bridge defaults to 8899 (no Hermes 8888 collision)")


def port_free(port):
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


check("port 8899 free before start", port_free(8899))
cfg = os.path.join(TMPROOT, "p7config")
os.makedirs(cfg, exist_ok=True)
with open(os.path.join(cfg, "settings.json"), "w", encoding="utf-8") as f:
    json.dump({"current_server": "frankfurt", "autoswitch": True}, f)
env = dict(os.environ)
env.pop("BUNNY_BRIDGE_PORT", None)
env["BUNNY_CONFIG"] = os.path.join(cfg, "settings.json")
env["PYTHONIOENCODING"] = "utf-8"
proc = subprocess.Popen([PY, "-W", "ignore", os.path.join(ROOT, "dist", "bridge", "bunny_bridge.py")],
                        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    ok = False
    body = ""
    for _ in range(40):
        time.sleep(0.25)
        try:
            with urllib.request.urlopen("http://127.0.0.1:8899/bunny-bridge-ping", timeout=1) as r:
                body = r.read().decode("utf-8", "replace")
                ok = True
                break
        except Exception:
            pass
    check("bridge answers ping on 8899", ok, body[:60])
    check("ping says v3", "v3" in body, body[:60])
    try:
        urllib.request.urlopen("http://127.0.0.1:8899/bunny-bridge-stop", timeout=3).read()
    except Exception:
        pass
finally:
    time.sleep(0.5)
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()

print("\nRESULT:", "ALL OK" if not fails else ("FAILURES: " + ", ".join(fails)))
sys.exit(1 if fails else 0)

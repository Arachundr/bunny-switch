# -*- coding: utf-8 -*-
"""Commit phase 1 with a message taken from a file (avoids shell quoting issues)."""
import os
import subprocess
import sys

REPO = r"D:\Programs\BunnySwitch"
GIT = r"C:\Program Files\Git\cmd\git.exe"
MSG = os.path.join(REPO, "_audit", "commit-msg.txt")

env = dict(os.environ)
env["PATH"] = r"C:\Windows\System32;C:\Windows;C:\Program Files\Git\cmd"

FILES = [
    "_audit/README.md",
    "build/BunnySwitch.cs",
    "build/bunny_bridge.py",
    "dist/bridge/bunny_bridge.py",
    "_audit/test_phase1.py",
    "_audit/test_bridge_save.py",
    "_audit/deploy_test.py",
    "_audit/restore_test_exe.py",
    "_audit/cleanup.py",
    "_audit/gitrun.py",
]


def git(*args):
    p = subprocess.run([GIT, *args], cwd=REPO, env=env, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    sys.stdout.write(p.stdout)
    sys.stderr.write(p.stderr)
    if p.returncode != 0:
        sys.exit(p.returncode)


git("add", *FILES)
git("commit", "-F", MSG)
git("log", "--oneline", "-3")

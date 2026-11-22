# -*- coding: utf-8 -*-
"""Commit the PATH-repair notes and helper scripts."""
import os
import subprocess
import sys

REPO = r"D:\Programs\BunnySwitch"
GIT = r"C:\Program Files\Git\cmd\git.exe"
MSG = os.path.join(REPO, "_audit", "commit-msg2.txt")

env = dict(os.environ)
env["PATH"] = r"C:\Windows\System32;C:\Windows;C:\Program Files\Git\cmd"

FILES = [
    "_audit/README.md",
    "_audit/fix_path.py",
    "_audit/read_env.py",
    "_audit/find_healthy_path.py",
    "_audit/verify_path.py",
    "_audit/path_diag.py",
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

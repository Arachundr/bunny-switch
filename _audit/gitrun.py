# -*- coding: utf-8 -*-
"""git helper: run `git <args...>` in the BunnySwitch repo with a usable PATH."""
import os
import subprocess
import sys

REPO = r"D:\Programs\BunnySwitch"
GIT = r"C:\Program Files\Git\cmd\git.exe"


def run(*args):
    env = dict(os.environ)
    env["PATH"] = r"C:\Windows\System32;C:\Windows;C:\Program Files\Git\cmd"
    p = subprocess.run([GIT, *args], cwd=REPO, env=env,
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    sys.stdout.write(p.stdout)
    sys.stderr.write(p.stderr)
    return p.returncode


if __name__ == "__main__":
    sys.exit(run(*sys.argv[1:]))

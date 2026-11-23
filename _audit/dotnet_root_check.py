# -*- coding: utf-8 -*-
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def run(exe, args):
    env = {k: v for k, v in os.environ.items() if k.upper() != "PATH"}
    env["PATH"] = r"C:\Windows\System32"
    p = subprocess.run([exe] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env)
    print("---", exe, " ".join(args))
    print((p.stdout or p.stderr).strip()[:500])


run(r"C:\Program Files\dotnet\dotnet.exe", ["--list-runtimes"])
run(r"C:\Program Files\dotnet\dotnet.exe", ["--info"])
print("\nD:\\dotnet listing:", os.listdir(r"D:\dotnet")[:6])
print("D:\\dotnet is junction:", os.path.islink(r"D:\dotnet"))

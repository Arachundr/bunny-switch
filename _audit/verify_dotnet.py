# -*- coding: utf-8 -*-
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
env = dict(os.environ)
env["PATH"] = (r"C:\Windows\System32;C:\Program Files\dotnet;"
               r"C:\Program Files\Git\cmd;C:\Program Files\nodejs")
for args in (["dotnet", "--version"], ["dotnet", "--list-runtimes"],
             ["where", "dotnet"]):
    p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=env, shell=False)
    out = (p.stdout or "") + (p.stderr or "")
    print("$", " ".join(args), "->", p.returncode)
    print(out.strip()[:400])

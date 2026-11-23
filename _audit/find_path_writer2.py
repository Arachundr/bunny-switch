# -*- coding: utf-8 -*-
"""Search every script-like file (no mtime limit) for PATH-writing + dotnet."""
import os
import re
import sys
import datetime

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

WRITE = re.compile(r"(setx\s+path|SetEnvironmentVariable|Set-ItemProperty.*Path|%PATH%)", re.I)
DOTNET = re.compile(r"dotnet", re.I)

roots = [r"C:\Users\nelom\.dsh", r"C:\Users\nelom\.config\opencode",
         r"C:\Users\nelom\AppData\Local\hermes", r"C:\Users\nelom\AppData\Local\Goose",
         r"C:\Users\nelom\AppData\Roaming\npm", r"C:\Users\nelom\.dotnet",
         r"D:\Programs", r"C:\Users\nelom\AppData\Local\Temp\opencode"]
exts = (".cmd", ".bat", ".ps1", ".vbs", ".py", ".ts", ".js", ".json")


def interesting(text):
    return bool(WRITE.search(text)) and bool(DOTNET.search(text))


for root in roots:
    if not os.path.isdir(root):
        continue
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in
                       ("node_modules", ".git", "__pycache__", "site-packages",
                        "copies.noindex", "subagent_worktrees")]
        for f in filenames:
            if not f.lower().endswith(exts):
                continue
            p = os.path.join(dirpath, f)
            try:
                if os.path.getsize(p) > 1500000:
                    continue
                text = open(p, "r", encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            if not interesting(text):
                continue
            for line in text.splitlines():
                if WRITE.search(line) and DOTNET.search(line):
                    print("%s :: %s" % (p, line.strip()[:220]))

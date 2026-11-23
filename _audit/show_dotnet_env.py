# -*- coding: utf-8 -*-
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
for k, v in os.environ.items():
    if k.upper().startswith("DOTNET") or k.upper() in ("PATH",):
        print("%s = %s" % (k, v[:200] if k.upper() != "PATH" else v[:80] + " ..."))

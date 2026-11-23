# -*- coding: utf-8 -*-
"""E2E: флаг allow_browser_cache=false в settings.json test-инстанса."""
import json, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
P = r"D:\Programs\BunnySwitch_test\config\settings.json"
value = sys.argv[1].lower() == "true"
with open(P, "r", encoding="utf-8") as f:
    data = json.load(f)
data["allow_browser_cache"] = value
with open(P, "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)
print("allow_browser_cache =", value)

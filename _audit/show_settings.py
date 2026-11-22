# -*- coding: utf-8 -*-
import json
for p in [r"D:\Programs\BunnySwitch\dist\config\settings.json",
          r"D:\Programs\BunnySwitch_test\config\settings.json"]:
    try:
        d = json.load(open(p, encoding="utf-8"))
        print(p)
        print("  apps:", d.get("apps"))
        print("  env_apps:", d.get("env_apps"))
        print("  provider:", d.get("provider"), d.get("current_server"))
    except Exception as e:
        print(p, "ERR", e)

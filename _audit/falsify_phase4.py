# -*- coding: utf-8 -*-
"""Фальсификация: на старом (до правки) коде проверка TLS должна падать."""
import sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, r"D:\Programs\BunnySwitch\_audit\baseline_20261122\bridge")
import bunny_api
old_ok = bunny_api._SSL.verify_mode != 0  # 0 == CERT_NONE
has_param = "allow_browser_cache" in bunny_api.SessionManager.__init__.__code__.co_varnames
print("старый код: сертификат проверяется?", old_ok)
print("старый код: флаг allow_browser_cache есть?", has_param)
print("фальсификация пройдена" if not old_ok and not has_param else "ФАЛЬСИФИКАЦИЯ НЕ ПРОЙДЕНА")
sys.exit(0 if (not old_ok and not has_param) else 1)

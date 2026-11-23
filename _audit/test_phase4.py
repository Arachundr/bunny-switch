# -*- coding: utf-8 -*-
"""Фаза 4: проверка TLS-контекста и флага allow_browser_cache."""
import os
import ssl
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
BRIDGE = r"D:\Programs\BunnySwitch\build"
sys.path.insert(0, BRIDGE)

import bunny_api
import providers

fails = []


def check(name, ok, detail=""):
    print(("  [OK] " if ok else "  [FAIL] ") + name + ((" — " + detail) if detail else ""))
    if not ok:
        fails.append(name)


# 1. TLS: сертификат проверяется, подмена не пройдёт.
check("TLS: verify_mode=CERT_REQUIRED",
      bunny_api._SSL.verify_mode == ssl.CERT_REQUIRED,
      str(bunny_api._SSL.verify_mode))
check("TLS: check_hostname=True", getattr(bunny_api._SSL, "check_hostname", False) is True)

# 2. Флаг: API упал -> при выключенном резерве браузер НЕ читается.
calls = {"browser": 0, "api": 0}


def boom(*a, **k):
    calls["api"] += 1
    raise bunny_api.SessionError("api down (test)")


def fake_browser():
    calls["browser"] += 1
    return [{"scheme": "http", "host": "1.2.3.4", "port": 8080,
             "username": "u", "password": "p",
             "expires_at": 99999999999999, "source": "browser"}]


bunny_api.request_session = boom
bunny_api.read_browser_sessions = fake_browser

m_off = bunny_api.SessionManager("id", allow_browser_cache=False)
raised = False
try:
    m_off.get("frankfurt")
except bunny_api.SessionError:
    raised = True
check("резерв выкл: ошибка вместо подмены", raised)
check("резерв выкл: read_browser_sessions не вызывался", calls["browser"] == 0,
      f"calls={calls['browser']}")

m_on = bunny_api.SessionManager("id", allow_browser_cache=True)
s = m_on.get("frankfurt")
check("резерв вкл: сессия из браузера получена", s["source"] == "browser")
check("резерв вкл: read_browser_sessions вызван", calls["browser"] == 1)

# 3. Флаг из settings.json доходит до провайдера.
settings = {"allow_browser_cache": False,
            "providers": {"bunny": {"type": "bunny", "enabled": True}}}
reg, _norm = providers.build_registry(settings, "id")
check("settings.allow_browser_cache=False -> провайдер выключен",
      reg["bunny"].allow_browser_cache is False)

settings2 = {"allow_browser_cache": True,
             "providers": {"bunny": {"type": "bunny", "enabled": True}}}
reg2, _n2 = providers.build_registry(settings2, "id")
check("settings.allow_browser_cache=True -> провайдер включён",
      reg2["bunny"].allow_browser_cache is True)

settings3 = {"allow_browser_cache": True,
             "providers": {"bunny": {"type": "bunny", "enabled": True,
                                     "allow_browser_cache": False}}}
reg3, _n3 = providers.build_registry(settings3, "id")
check("явный флаг провайдера приоритетнее", reg3["bunny"].allow_browser_cache is False)

# 4. В логах — только host:port, без логина/пароля.
seen = []
m_log = bunny_api.SessionManager("id", log=seen.append, allow_browser_cache=True)
m_log.get("frankfurt")
joined = "\n".join(seen)
check("лог не содержит пароль тестовой сессии", "password" not in joined and "p" != "" and
      ("username" not in joined) and ("1.2.3.4" not in joined),
      joined.replace("\n", " | "))

print("итог:", "OK" if not fails else f"FAIL {len(fails)}: {fails}")
sys.exit(0 if not fails else 1)

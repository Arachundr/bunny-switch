# -*- coding: utf-8 -*-
"""Мини-проверка двух ключевых поведений фазы 5 на произвольной копии bridge.

Ожидаемые результаты:
  BUNNY_EXPECT=old  — порт-политика роняет (нет пропуска провайдера), 429 не паузит
  BUNNY_EXPECT=new  — провайдер с портом 80 подхватывается, пауза 60 с есть
"""
import os
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
BRIDGE = os.environ["BUNNY_TEST_BRIDGE"]
EXPECT = os.environ.get("BUNNY_EXPECT", "new")
sys.path.insert(0, BRIDGE)

import bunny_api
import bunny_bridge as bb
import providers

problems = []

# --- порт-политика: текущий [443], сосед [80]
settings = {"provider": "only443", "autoswitch": True,
            "failover": ["only443", "both"],
            "providers": {
                "only443": {"type": "json_config", "enabled": True,
                            "url": "http://127.0.0.1:1/x", "allow_ports": [443]},
                "both": {"type": "json_config", "enabled": True,
                         "url": "http://127.0.0.1:1/x", "allow_ports": [80, 443]}}}
registry, _n = providers.build_registry(settings, "x")
bb._providers = registry
bb._state.update({"provider": "only443", "server": "auto", "autoswitch": True})
bb.get_session = lambda pk, sk, force=False: {"host": "h", "port": 1, "scheme": "http",
                                              "username": "", "password": "",
                                              "expires_at": 9e15}
sock = object()
bb.dial_upstream = lambda *a, **k: sock
bb.switch_target = lambda *a, **k: None
bb.upstream_timeout = lambda pk: 1.0
try:
    got, _srv = bb.open_tunnel("example.com", 80)
    port_ok = got is sock
except Exception:
    port_ok = False

# --- 429: два запроса подряд
calls = {"n": 0}


def fake_request(server_key, install_id, timeout=15):
    calls["n"] += 1
    raise bunny_api.SessionError("api http 429 too many requests")


bunny_api.request_session = fake_request
manager = bunny_api.SessionManager("x", allow_browser_cache=False)
for _ in range(2):
    try:
        manager.get("frankfurt", force=True)
    except bunny_api.SessionError:
        pass
pause_ok = calls["n"] == 1 and getattr(manager, "paused_for", 0) > 0

print(f"порт-политика: провайдер с портом 80 подхвачен = {port_ok}")
print(f"429: второй запрос не ушёл в API, пауза = {pause_ok} (calls={calls['n']})")

if EXPECT == "new":
    if not (port_ok and pause_ok):
        problems.append("новый код не показывает ожидаемое поведение")
else:
    if port_ok or pause_ok:
        problems.append("старый код ведёт себя как исправленный — тест не ловит баг")

print("итог:", "OK" if not problems else "FAIL " + "; ".join(problems))
sys.exit(0 if not problems else 1)

# -*- coding: utf-8 -*-
"""Фаза 5 (З1, З2): порт-политика, подавление повторов в логе, пауза после 429."""
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import os
BRIDGE = os.environ.get("BUNNY_TEST_BRIDGE") or r"D:\Programs\BunnySwitch\build"
sys.path.insert(0, BRIDGE)

import bunny_api
import bunny_bridge as bb
import providers

fails = []


def check(name, ok, detail=""):
    print(("  [OK] " if ok else "  [FAIL] ") + name + ((" — " + detail) if detail else ""))
    if not ok:
        fails.append(name)


def json_provider(allowed):
    cfg = {"type": "json_config", "enabled": True, "url": "http://127.0.0.1:1/x",
           "key": "auto"}
    if allowed is not None:
        cfg["allow_ports"] = allowed
    return cfg


# ---------------------------------------------------------------- стенд порт-политики
SETTINGS = {
    "provider": "only443",
    "autoswitch": True,
    "failover": ["only443", "both"],
    "providers": {
        "only443": json_provider([443]),
        "both": json_provider([80, 443]),
        "only443b": json_provider([443]),
    },
}

registry, _norm = providers.build_registry(SETTINGS, "test-install")
bb._providers = registry
bb._LOG_THROTTLE.clear()

FAKE = object()
dials = []


def fake_get_session(provider_key, server_key, force=False):
    return {"host": "10.0.0.1", "port": 3128, "scheme": "http",
            "username": "", "password": "", "expires_at": 9e15}


def fake_dial(provider_key, session, target_host, target_port, timeout=None):
    dials.append((provider_key, target_port))
    return FAKE


bb.get_session = fake_get_session
bb.dial_upstream = fake_dial
bb.switch_target = lambda *a, **k: None
bb.upstream_timeout = lambda pk: 1.0

# 1. Текущий провайдер не умеет порт 80 -> берём следующего, кто умеет.
bb._state["provider"] = "only443"
bb._state["server"] = "auto"
bb._state["autoswitch"] = True
dials.clear()
try:
    sock, server = bb.open_tunnel("example.com", 80)
    ok, detail = sock is FAKE, f"server={server} dials={dials}"
except Exception as e:
    ok, detail = False, f"{type(e).__name__}: {e}"
check("порт 80: текущий провайдер [443] не роняет, уходим через another", ok, detail)
check("порт 80: дозвон сделан провайдером, который умеет 80",
      bool(dials) and dials[-1] == ("both", 80), str(dials))

# 2. Все провайдеры не умеют порт 80 -> понятная ошибка.
for name in ("only443", "both", "only443b"):
    bb._providers[name].allow_ports = [443]
bb._state["provider"] = "only443"
bb._state["autoswitch"] = True
try:
    bb.open_tunnel("example.com", 80)
    ok, detail = False, "исключения не было"
except Exception as e:
    text = str(e)
    ok = ("порт 80" in text) and ("нет провайдера" in text)
    detail = text
check("порт 80 у всех запрещён -> внятная ошибка", ok, detail)

# 3. Порт разрешён текущему -> обычный путь, без поиска кандидатов.
bb._providers["both"].allow_ports = [80, 443]
bb._state["provider"] = "both"
dials.clear()
try:
    sock, server = bb.open_tunnel("example.com", 80)
    ok = sock is FAKE and dials == [("both", 80)]
    detail = str(dials)
except Exception as e:
    ok, detail = False, f"{type(e).__name__}: {e}"
check("порт 80 разрешён текущему -> дозвон напрямую", ok, detail)

# 4. Автопереключение выключено: чужого провайдера не трогаем, ошибка ясная.
bb._providers["only443"].allow_ports = [443]
bb._state["provider"] = "only443"
bb._state["autoswitch"] = False
dials.clear()
try:
    bb.open_tunnel("example.com", 80)
    ok, detail = False, "исключения не было"
except Exception as e:
    ok = "порт 80" in str(e) and not dials
    detail = str(e)
check("autoswitch выкл -> без подмены провайдера, ошибка про порт", ok, detail)

# 5. check_port по-прежнему строгий (нужен местам, где отказ обязателен).
raised = False
try:
    bb.check_port("only443", 80)
except RuntimeError as e:
    raised = "порт 80" in str(e)
check("check_port бросает для запрещённого порта", raised)


# ---------------------------------------------------------------- лог без спама
class Collect:
    def __init__(self):
        self.lines = []

    def __call__(self, message):
        self.lines.append(str(message))


col = Collect()
bb.log = col
bb._LOG_THROTTLE.clear()
for _ in range(5):
    bb.port_error("only443", 80)
port_lines = [l for l in col.lines if "port blocked" in l]
check("5 одинаковых отказов -> 1 строка в логе", len(port_lines) == 1,
      f"строк={len(port_lines)}")
check("строка отказа содержит провайдера и порт",
      bool(port_lines) and "only443" in port_lines[0] and "80" in port_lines[0],
      port_lines[0] if port_lines else "")

# Прошло 30 с (эмулируем): снова пишем, но с числом скрытых повторов.
key = ("port", "only443", 80)
ts, skipped = bb._LOG_THROTTLE[key]
bb._LOG_THROTTLE[key] = (ts - bb.LOG_THROTTLE_SEC - 1, skipped)
col.lines.clear()
bb.port_error("only443", 80)
check("после паузы строка пишется с количеством подавленных",
      len(col.lines) == 1 and "повторов подавлено: 4" in col.lines[0],
      col.lines[0] if col.lines else "")

# Ключи разные (провайдер/порт) не глушат друг друга.
bb._providers["both"].allow_ports = [443]
col.lines.clear()
bb._LOG_THROTTLE.clear()
bb.port_error("only443", 80)
bb.port_error("only443", 443)  # 443 разрешён -> строки нет
bb.port_error("both", 80)
check("разные ключи (provider, port) пишутся отдельно",
      len([l for l in col.lines if "port blocked" in l]) == 2, str(len(col.lines)))


# ---------------------------------------------------------------- 429 -> пауза 60 с
api_calls = {"n": 0}
state = {"mode": "429"}


def fake_request_session(server_key, install_id, timeout=15):
    api_calls["n"] += 1
    if state["mode"] == "429":
        raise bunny_api.SessionError("api http 429 too many requests")
    if state["mode"] == "down":
        raise bunny_api.SessionError("api URLError: offline")
    return {"scheme": "http", "host": "5.6.7.8", "port": 8080, "username": "u",
            "password": "p", "expires_at": int(time.time() * 1000) + 1_800_000,
            "server_key": server_key, "source": "api"}


bunny_api.request_session = fake_request_session
logs = []
m = bunny_api.SessionManager("id", log=logs.append, allow_browser_cache=False)
api_calls["n"] = 0
try:
    m.get("frankfurt")
except bunny_api.SessionError:
    pass
check("429: первый запрос к API был", api_calls["n"] == 1, f"calls={api_calls['n']}")
check("429: пауза выставлена (~60 с)", 59 <= m.paused_for <= 60, f"paused_for={m.paused_for}")
check("429: в лог попала пауза", any("429" in l and "пауза" in l for l in logs),
      " | ".join(logs))

api_calls["n"] = 0
for _ in range(3):
    try:
        m.get("frankfurt")
    except bunny_api.SessionError:
        pass
check("429: во время паузы API не дёргается", api_calls["n"] == 0,
      f"calls={api_calls['n']}")

api_calls["n"] = 0
try:
    m.get("frankfurt", force=True)
except bunny_api.SessionError:
    pass
check("429: force=True тоже уважает паузу", api_calls["n"] == 0,
      f"calls={api_calls['n']}")

# Кэш: во время паузы отдаём даже подстаревшую сессию и не ходим в API.
stale = {"scheme": "http", "host": "9.9.9.9", "port": 3128, "username": "u",
         "password": "p", "expires_at": int(time.time() * 1000) - 60_000}
m._cache["frankfurt"] = stale
api_calls["n"] = 0
got = m.get("frankfurt", force=True)
check("429: force=True во время паузы берёт кэш", got is stale and api_calls["n"] == 0,
      f"calls={api_calls['n']}")

# Пауза истекла -> API снова разрешён, успех снимает паузу.
m._paused_until = time.time() - 1
state["mode"] = "ok"
api_calls["n"] = 0
fresh = m.get("frankfurt", force=True)
check("после паузы API снова вызывается", api_calls["n"] == 1 and fresh["source"] == "api",
      f"calls={api_calls['n']}")
check("успех снимает паузу", m.paused_for == 0, f"paused_for={m.paused_for}")

# Не-429 ошибка паузу не включает.
state["mode"] = "down"
m2 = bunny_api.SessionManager("id", allow_browser_cache=False)
try:
    m2.get("frankfurt")
except bunny_api.SessionError:
    pass
check("обычная ошибка (не 429) паузу не включает", m2.paused_for == 0,
      f"paused_for={m2.paused_for}")

# Отказ по порту или 429 не оставляют скрытых поломок в отчёте.
check("paused_for не ломает peek", m2.peek("frankfurt") is None)

print("итог:", "OK" if not fails else f"FAIL {len(fails)}: {fails}")
sys.exit(0 if not fails else 1)

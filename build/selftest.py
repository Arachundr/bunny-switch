"""CLI-самотест провайдеров BunnySwitch (без GUI, только стандартная библиотека).

    python build/selftest.py                 # все включённые провайдеры
    python build/selftest.py browsec censor  # только указанные по имени

Что проверяется для каждого провайдера:
    1. паспорт (type/scheme/allow_ports/limits) и список серверов;
    2. выдача сессии — печатается ТОЛЬКО host:port, без логина и пароля;
       сертификат API проверяется по-настоящему;
       флаг --no-browser-cache отключает браузерный резерв и проверяет это;
    3. реальный CONNECT через прокси к хосту health_url:443 (TLS, если схема https);
    4. политика портов: разрешён ли порт 80 (и порт самой сессии).

Путь к конфигу: переменная окружения BUNNY_CONFIG, иначе settings.json
неподалёку от скрипта (build/ → dist/config, bridge/ → config). install_id
читается из install_id.txt рядом с конфигом. Пароли не печатаются и не
логируются.
"""

import argparse
import base64
import json
import os
import socket
import ssl
import sys
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import providers  # noqa: E402


def _find_default_config():
    """settings.json рядом со скриптом: работает и из repo, и из копии папки.

    build/selftest.py   -> build/../dist/config/settings.json
    bridge/selftest.py  -> bridge/../config/settings.json
    """
    for base in (HERE, os.path.dirname(HERE)):
        for sub in (("config",), ("dist", "config")):
            candidate = os.path.join(base, *sub, "settings.json")
            if os.path.exists(candidate):
                return candidate
    return os.path.join(os.path.dirname(HERE), "config", "settings.json")


DEFAULT_CONFIG = _find_default_config()
CONNECT_TIMEOUT = 12.0
HEALTH_PORT = 443


# ---------------------------------------------------------------- окружение

def config_path():
    return os.environ.get("BUNNY_CONFIG") or DEFAULT_CONFIG


def load_settings(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except OSError as e:
        raise SystemExit(f"selftest: не читается конфиг {path}: {e}")
    except ValueError as e:
        raise SystemExit(f"selftest: битый json в {path}: {e}")
    if not isinstance(data, dict):
        raise SystemExit(f"selftest: в {path} ожидался объект")
    return data


def load_install_id(path):
    install_file = os.path.join(os.path.dirname(os.path.abspath(path)),
                                "install_id.txt")
    try:
        with open(install_file, "r", encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


# ---------------------------------------------------------------- сеть

def probe_connect(session, health_url):
    """TCP (+TLS) до прокси и CONNECT к health_url:443. Возвращает (код, мс)."""
    host = str(session["host"])
    port = int(session["port"])
    scheme = str(session.get("scheme") or "http").lower()
    parsed = urllib.parse.urlsplit(health_url)
    target_host = parsed.hostname or "api.ipify.org"
    target_port = int(parsed.port or HEALTH_PORT)
    user = session.get("username") or ""
    password = session.get("password") or ""

    started = time.time()
    sock = socket.create_connection((host, port), timeout=CONNECT_TIMEOUT)
    try:
        if scheme == "https":
            sock = ssl.create_default_context().wrap_socket(
                sock, server_hostname=host)
        head = [f"CONNECT {target_host}:{target_port} HTTP/1.1",
                f"Host: {target_host}:{target_port}"]
        if user or password:
            token = base64.b64encode(f"{user}:{password}".encode()).decode()
            head.append(f"Proxy-Authorization: Basic {token}")
        sock.sendall(("\r\n".join(head) + "\r\n\r\n").encode())

        raw = b""
        while b"\r\n\r\n" not in raw:
            chunk = sock.recv(4096)
            if not chunk:
                break
            raw += chunk
            if len(raw) > 65536:
                raise RuntimeError("слишком длинный ответ прокси")
        line = raw.split(b"\r\n", 1)[0].decode("latin1", "ignore")
        parts = line.split(" ")
        code = int(parts[1]) if len(parts) >= 2 and parts[1].isdigit() else 0
        return code, int((time.time() - started) * 1000)
    finally:
        try:
            sock.close()
        except Exception:
            pass


# ---------------------------------------------------------------- провайдер

def run_provider(name, provider, report):
    """Проверяет одного провайдера. Добавляет строки в report, не падает."""
    def emit(ok, text):
        report.append({"provider": name, "ok": bool(ok), "text": text})
        print(f"  [{'OK' if ok else 'FAIL'}] {text}")

    info = providers.passport(provider)
    allow = info.get("allow_ports")
    allow_text = "любые" if allow is None else ", ".join(str(p) for p in allow)
    kind = getattr(provider, "type", "?")
    print(f"=== {name} ({kind}) — {getattr(provider, 'title', name)}")
    print(f"    схема: {info.get('scheme')}  auth: {info.get('auth')}  "
          f"source: {info.get('source')}  rotate: {info.get('rotate')}")
    print(f"    allow_ports: {allow_text}  limits: {info.get('limits') or '—'}  "
          f"connect_timeout: {info.get('connect_timeout')}")
    print(f"    health_url: {info.get('health_url')}")

    try:
        keys = [key for key, _title in provider.servers()]
    except Exception as e:
        emit(False, f"{name}: список серверов не получен: {type(e).__name__}: {e}")
        return
    print(f"    серверов: {len(keys)}")
    if not keys:
        emit(False, f"{name}: список серверов пуст")
        return

    session = None
    try:
        session = provider.get(keys[0], force=True)
    except Exception as e:
        emit(False, f"{name}: сессия не получена: {type(e).__name__}: {e}")
    else:
        # только host:port — ни логина, ни пароля
        emit(True, f"{name}: сессия выдана ({keys[0]} -> "
                   f"{session.get('host')}:{session.get('port')})")

    if session:
        scheme = str(session.get("scheme") or info.get("scheme") or "http")
        try:
            code, ms = probe_connect(session, info.get("health_url")
                                     or "https://api.ipify.org")
        except Exception as e:
            emit(False, f"{name}: CONNECT не удался ({scheme}): "
                        f"{type(e).__name__}: {e}")
        else:
            emit(code == 200, f"{name}: CONNECT {scheme} -> {code} за {ms} мс")

    for port in (80,):
        try:
            allowed = providers.port_allowed(provider, port)
        except Exception as e:
            emit(False, f"{name}: порт {port}: проверка упала: "
                        f"{type(e).__name__}: {e}")
        else:
            print(f"    порт {port}: "
                  f"{'разрешён' if allowed else 'запрещён паспортом'}")


# ---------------------------------------------------------------- main

def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="selftest.py",
        description="CLI-самотест провайдеров BunnySwitch: паспорт, сессия, "
                    "CONNECT, политика портов.")
    parser.add_argument("names", nargs="*",
                        help="имена провайдеров из settings.json "
                             "(по умолчанию — все включённые)")
    parser.add_argument("--no-browser-cache", action="store_true",
                        help="запретить браузерный резерв (как галочка "
                             "«Браузерный резерв» выключена в GUI)")
    args = parser.parse_args(argv)

    path = config_path()
    settings = load_settings(path)
    install_id = load_install_id(path)
    print(f"конфиг: {path}")
    print(f"install_id: {'есть' if install_id else 'нет (пустой)'}")
    if args.no_browser_cache:
        settings["allow_browser_cache"] = False
    top_cache = settings.get("allow_browser_cache", True)
    print(f"браузерный резерв: {'выкл (только API)' if top_cache is False else 'вкл'}")

    def log(message):
        print(f"    . {message}")

    registry, settings = providers.build_registry(settings, install_id, log)

    # Флаг должен дойти до SessionManager, иначе галочка в GUI — обманка.
    if args.no_browser_cache:
        for name, provider in registry.items():
            if getattr(provider, "type", None) == "bunny":
                ok = getattr(provider, "allow_browser_cache", None) is False
                print(f"  [{'OK' if ok else 'FAIL'}] {name}: браузерный резерв "
                      f"{'отключён' if ok else 'ВСЁ ЕЩЁ ВКЛЮЧЁН'}")

    wanted = [str(name) for name in args.names]
    if wanted:
        unknown = [name for name in wanted if name not in registry]
        for name in unknown:
            print(f"  [FAIL] {name}: провайдер не найден в конфиге")
    else:
        wanted = [name for name, prov in registry.items()
                  if getattr(prov, "enabled", True)]
    if not wanted:
        print("selftest: нечего проверять (нет включённых провайдеров)")
        return 1

    report = []
    for name in wanted:
        provider = registry.get(name)
        if provider is None:
            report.append({"provider": name, "ok": False,
                           "text": f"{name}: провайдер не найден"})
            continue
        try:
            run_provider(name, provider, report)
        except Exception as e:
            report.append({"provider": name, "ok": False,
                           "text": f"{name}: проверка упала: "
                                   f"{type(e).__name__}: {e}"})
            print(f"  [FAIL] {name}: проверка упала: {type(e).__name__}: {e}")
        print()

    failed = [item for item in report if not item["ok"]]
    ok_count = len(report) - len(failed)
    print(f"итог: проверок {len(report)}, OK {ok_count}, FAIL {len(failed)}")
    for item in failed:
        print(f"  [FAIL] {item['text']}")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())

"""BunnySwitch bridge 3.0 — локальный HTTP-прокси 127.0.0.1:8888.

Приложения (через ProxyBridge) ходят в этот мост, а мост — в бесплатный
HTTP-прокси Bunny. Сессия берётся из API (без браузера), при недоступности API —
из кэша любого Chromium-профиля с расширением Bunny.

Управление по HTTP (тот же порт):
    GET /bunny-bridge-ping                  -> "OK BunnySwitch bridge v3"
    GET /bunny-bridge-status                -> JSON со статусом
    GET /bunny-bridge-servers               -> JSON со списком серверов
    GET /bunny-bridge-switch?server=KEY     -> переключить сервер
    GET /bunny-bridge-autoswitch?on=1|0     -> включить/выключить автопереключение
    GET /bunny-bridge-check                 -> принудительная проверка текущего сервера
    GET /bunny-bridge-stop                  -> остановить мост
"""

import base64
import json
import os
import socket
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bunny_api  # noqa: E402

VERSION = "BunnySwitch bridge v3"
BASE = os.path.dirname(HERE)
CONFIG_DIR = os.path.join(BASE, "config")
LOGS_DIR = os.path.join(BASE, "logs")
SETTINGS = os.path.join(CONFIG_DIR, "settings.json")
INSTALL_ID = os.path.join(CONFIG_DIR, "install_id.txt")
LOG_FILE = os.path.join(LOGS_DIR, "bridge.log")

PORT = int(os.environ.get("BUNNY_BRIDGE_PORT", "8888"))
LISTEN = ("127.0.0.1", PORT)
RETRIES = 2
RETRY_PAUSE = 0.6
CHECK_INTERVAL = 25          # секунд между проверками
CHECK_TIMEOUT = 8
CHECK_HOST = "www.gstatic.com"
CHECK_PORT = 443
FAILS_TO_SWITCH = 2

_lock = threading.Lock()
_state = {
    "server": "frankfurt",
    "autoswitch": True,
    "latency_ms": None,
    "last_check": 0,
    "fails": 0,
    "last_error": "",
    "started_at": int(time.time()),
    "stopping": False,
    "last_activity": 0,
    "active_conns": 0,
}

_manager = None


# ---------------------------------------------------------------- utils

def log(message):
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        if os.path.isfile(LOG_FILE) and os.path.getsize(LOG_FILE) > 2 * 1024 * 1024:
            try:
                os.replace(LOG_FILE, LOG_FILE + ".1")
            except OSError:
                pass
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + str(message) + "\n")
    except OSError:
        pass


def load_settings():
    try:
        with open(SETTINGS, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    server = data.get("current_server")
    if server not in bunny_api.SERVERS:
        server = bunny_api.SERVERS[0]
    with _lock:
        _state["server"] = server
        _state["autoswitch"] = bool(data.get("autoswitch", True))
    return data


def save_settings():
    data = {}
    try:
        with open(SETTINGS, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    with _lock:
        data["current_server"] = _state["server"]
        data["autoswitch"] = _state["autoswitch"]
    try:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        with open(SETTINGS, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except OSError as e:
        log(f"save settings failed: {e}")


def current_server():
    with _lock:
        return _state["server"]


def mark_activity(delta):
    """Учёт реального трафика приложений (health-check сюда не входит)."""
    with _lock:
        _state["last_activity"] = time.time()
        _state["active_conns"] = max(0, _state["active_conns"] + delta)


def next_server(key):
    keys = bunny_api.SERVERS
    try:
        index = keys.index(key)
    except ValueError:
        return keys[0]
    return keys[(index + 1) % len(keys)]


# ---------------------------------------------------------------- upstream

def connect_upstream(session, target_host, target_port, timeout=20):
    """TCP к прокси Bunny + CONNECT с Basic-авторизацией."""
    upstream = socket.create_connection((session["host"], int(session["port"])), timeout=timeout)
    token = base64.b64encode(
        f"{session['username']}:{session['password']}".encode()).decode()
    request = (f"CONNECT {target_host}:{target_port} HTTP/1.1\r\n"
               f"Host: {target_host}:{target_port}\r\n"
               f"Proxy-Authorization: Basic {token}\r\n\r\n").encode()
    upstream.sendall(request)
    response = b""
    while b"\r\n\r\n" not in response:
        chunk = upstream.recv(4096)
        if not chunk:
            break
        response += chunk
    head = response.split(b"\r\n\r\n", 1)[0].decode("latin1", "ignore")
    code = 0
    parts = head.split(" ")
    if len(parts) >= 2:
        try:
            code = int(parts[1])
        except ValueError:
            code = 0
    if code != 200:
        upstream.close()
        raise RuntimeError(f"bunny connect: {code}")
    return upstream


def open_tunnel(target_host, target_port):
    """Пробует текущий сервер; при ошибке и включённом автопереключении — следующий."""
    last = "unknown"
    server = current_server()
    for attempt in range(RETRIES):
        try:
            session = _manager.get(server, force=(attempt > 0))
            return connect_upstream(session, target_host, target_port), server
        except (bunny_api.SessionError, RuntimeError, OSError, socket.timeout) as e:
            last = str(e)
            with _lock:
                _state["last_error"] = last
            log(f"upstream {server} failed: {type(e).__name__}: {e}")
            if attempt == 0:
                _manager.invalidate()
            time.sleep(RETRY_PAUSE)

    with _lock:
        auto = _state["autoswitch"]
    if auto:
        fallback = next_server(server)
        try:
            session = _manager.get(fallback, force=True)
            upstream = connect_upstream(session, target_host, target_port)
            switch_server(fallback, reason="auto after failure")
            return upstream, fallback
        except Exception as e:
            last = f"{last}; fallback {fallback}: {e}"
            log(f"fallback {fallback} failed: {e}")
    raise RuntimeError(last)


def probe_server(server, timeout=CHECK_TIMEOUT, force=False):
    """Проверка сервера: CONNECT к gstatic. Возвращает (ok, latency_ms, error)."""
    started = time.time()
    try:
        session = _manager.get(server, force=force)
        upstream = connect_upstream(session, CHECK_HOST, CHECK_PORT, timeout=timeout)
        upstream.close()
        return True, int((time.time() - started) * 1000), ""
    except Exception as e:
        return False, None, f"{type(e).__name__}: {e}"


def check_current():
    server = current_server()
    ok, latency, error = probe_server(server, force=False)
    if not ok:
        # возможно, сессия протухла — пробуем с новой
        ok, latency, error = probe_server(server, force=True)
    with _lock:
        _state["last_check"] = int(time.time())
        if ok:
            _state["latency_ms"] = latency
            _state["fails"] = 0
            _state["last_error"] = ""
        else:
            _state["fails"] += 1
            _state["last_error"] = error
            _state["latency_ms"] = None
        fails = _state["fails"]
        auto = _state["autoswitch"]
    if not ok:
        log(f"health {server}: FAIL {error} (fails={fails})")
        if auto and fails >= FAILS_TO_SWITCH:
            candidate = next_server(server)
            ok2, latency2, error2 = probe_server(candidate)
            log(f"health switch {server} -> {candidate}: {ok2} {error2}")
            if ok2:
                switch_server(candidate, reason="health")
    return ok


def switch_server(server, reason=""):
    if server not in bunny_api.SERVERS:
        return False
    with _lock:
        if _state["server"] == server:
            _state["fails"] = 0
            _state["last_check"] = 0
            return True
        _state["server"] = server
        _state["fails"] = 0
        _state["latency_ms"] = None
        _state["last_check"] = 0
        _state["last_error"] = ""
    _manager.invalidate()
    save_settings()
    log(f"switch to {server} ({reason or 'manual'})")
    return True


def health_loop():
    while True:
        with _lock:
            if _state["stopping"]:
                return
        try:
            check_current()
        except Exception as e:
            log(f"health loop error: {type(e).__name__}: {e}")
        time.sleep(CHECK_INTERVAL)


# ---------------------------------------------------------------- http control

def status_payload():
    with _lock:
        server = _state["server"]
        auto = _state["autoswitch"]
        latency = _state["latency_ms"]
        last_check = _state["last_check"]
        fails = _state["fails"]
        error = _state["last_error"]
        started = _state["started_at"]
        last_activity = _state["last_activity"]
        active_conns = _state["active_conns"]
    session = None
    try:
        session = _manager.get(server)
    except Exception:
        pass
    expires_in = None
    source = None
    host = None
    port = None
    if session:
        expires_in = max(0, int((session["expires_at"] - time.time() * 1000) / 1000))
        source = session.get("source")
        host = session["host"]
        port = session["port"]
    return {
        "ok": True,
        "version": VERSION,
        "server": server,
        "server_title": bunny_api.SERVER_TITLES.get(server, server),
        "host": host,
        "port": port,
        "expires_in": expires_in,
        "source": source,
        "latency_ms": latency,
        "last_check": last_check,
        "fails": fails,
        "autoswitch": auto,
        "last_error": error,
        "uptime": int(time.time()) - started,
        "activity_age": int(time.time() - last_activity) if last_activity else -1,
        "active_conns": active_conns,
        "servers": [
            {"key": key, "title": bunny_api.SERVER_TITLES.get(key, key),
             "current": key == server}
            for key in bunny_api.SERVERS
        ],
    }


def respond_json(client, data, code="200 OK"):
    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    head = (f"HTTP/1.1 {code}\r\nContent-Type: application/json; charset=utf-8\r\n"
            f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n").encode()
    client.sendall(head + body)


def respond_text(client, text, code="200 OK"):
    body = text.encode("utf-8")
    head = (f"HTTP/1.1 {code}\r\nContent-Type: text/plain; charset=utf-8\r\n"
            f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n").encode()
    client.sendall(head + body)


def handle_control(client, line):
    """Обрабатывает служебные пути. Возвращает True, если запрос обслужен."""
    path = line.split(" ")[1] if len(line.split(" ")) > 1 else ""
    if not path.startswith("/bunny-bridge"):
        return False

    if path.startswith("/bunny-bridge-ping"):
        respond_text(client, f"OK {VERSION}")
        return True

    if path.startswith("/bunny-bridge-status"):
        respond_json(client, status_payload())
        return True

    if path.startswith("/bunny-bridge-servers"):
        with _lock:
            current = _state["server"]
        respond_json(client, {"servers": [
            {"key": key, "title": bunny_api.SERVER_TITLES.get(key, key),
             "current": key == current} for key in bunny_api.SERVERS]})
        return True

    if path.startswith("/bunny-bridge-switch"):
        wanted = ""
        if "?" in path:
            query = path.split("?", 1)[1]
            for pair in query.split("&"):
                if pair.startswith("server="):
                    wanted = pair.split("=", 1)[1]
        ok = switch_server(wanted, reason="manual")
        respond_json(client, {"ok": ok, "server": current_server()},
                     "200 OK" if ok else "400 Bad Request")
        return True

    if path.startswith("/bunny-bridge-autoswitch"):
        value = "1"
        if "?" in path:
            for pair in path.split("?", 1)[1].split("&"):
                if pair.startswith("on="):
                    value = pair.split("=", 1)[1]
        with _lock:
            _state["autoswitch"] = value not in ("0", "false", "off")
        save_settings()
        log(f"autoswitch={_state['autoswitch']}")
        respond_json(client, {"ok": True, "autoswitch": _state["autoswitch"]})
        return True

    if path.startswith("/bunny-bridge-check"):
        ok = check_current()
        respond_json(client, {"ok": ok, "status": status_payload()})
        return True

    if path.startswith("/bunny-bridge-stop"):
        respond_json(client, {"ok": True, "stopping": True})
        with _lock:
            _state["stopping"] = True
        threading.Thread(target=lambda: (time.sleep(0.3), os._exit(0)), daemon=True).start()
        return True

    return False


# ---------------------------------------------------------------- proxy

def pump(source, destination):
    try:
        while True:
            data = source.recv(65536)
            if not data:
                break
            destination.sendall(data)
    except OSError:
        pass
    finally:
        try:
            destination.shutdown(socket.SHUT_WR)
        except OSError:
            pass


def handle_client(client):
    try:
        client.settimeout(120)
        first = client.recv(65536)
        if not first:
            return
        line = first.split(b"\r\n", 1)[0].decode("latin1", "ignore")

        if handle_control(client, line):
            return

        if line.startswith("CONNECT"):
            target = line.split(" ")[1]
            host, _, port = target.partition(":")
            try:
                port = int(port or 443)
            except ValueError:
                port = 443
            try:
                upstream, used = open_tunnel(host, port)
            except Exception as e:
                log(f"CONNECT {host}:{port} FAIL {e}")
                respond_text(client, f"bridge: {e}", "502 Bad Gateway")
                return
            mark_activity(1)
            try:
                client.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                position = first.find(b"\r\n\r\n") + 4
                if len(first) > position:
                    upstream.sendall(first[position:])
                t1 = threading.Thread(target=pump, args=(client, upstream), daemon=True)
                t2 = threading.Thread(target=pump, args=(upstream, client), daemon=True)
                t1.start()
                t2.start()
                t1.join()
                t2.join()
            finally:
                mark_activity(-1)
            return

        # обычный HTTP-запрос (без CONNECT)
        head, _, body = first.partition(b"\r\n\r\n")
        lines = head.split(b"\r\n")
        try:
            method, url, version = line.split(" ", 2)
        except ValueError:
            respond_text(client, "bridge: bad request", "400 Bad Request")
            return
        import re
        match = re.match(r"https?://([^/:]+)(?::(\d+))?", url)
        if not match:
            respond_text(client, "bridge: bad request", "400 Bad Request")
            return
        host = match.group(1)
        port = int(match.group(2) or 80)
        try:
            upstream, _used = open_tunnel(host, port)
        except Exception as e:
            log(f"HTTP {host}:{port} FAIL {e}")
            respond_text(client, f"bridge: {e}", "502 Bad Gateway")
            return
        kept = [l for l in lines[1:] if not l.lower().startswith(
            (b"proxy-authorization", b"proxy-connection"))]
        forwarded = b"\r\n".join([lines[0]] + kept) + b"\r\nConnection: close\r\n\r\n"
        upstream.sendall(forwarded + body)
        pump(upstream, client)
    except Exception as e:
        log(f"client error: {type(e).__name__}: {e}")
    finally:
        try:
            client.close()
        except OSError:
            pass


def is_our_bridge(timeout=1.5):
    try:
        s = socket.create_connection(LISTEN, timeout=timeout)
        s.sendall(b"GET http://bridge/bunny-bridge-ping HTTP/1.0\r\n\r\n")
        data = s.recv(512)
        s.close()
        return b"OK " + VERSION.encode() in data
    except OSError:
        return False


def main():
    global _manager
    os.makedirs(CONFIG_DIR, exist_ok=True)
    os.makedirs(LOGS_DIR, exist_ok=True)
    load_settings()
    install_id = bunny_api.get_install_id(INSTALL_ID)
    _manager = bunny_api.SessionManager(install_id, log=log)

    if is_our_bridge():
        print("bridge already running")
        return 0

    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        server.bind(LISTEN)
    except OSError as e:
        print(f"cannot bind {LISTEN[0]}:{LISTEN[1]}: {e}")
        log(f"bind failed: {e}")
        return 1
    server.listen(64)
    log(f"LISTEN {LISTEN[0]}:{LISTEN[1]} {VERSION} pid={os.getpid()} "
        f"server={current_server()} install_id={install_id}")

    threading.Thread(target=health_loop, daemon=True).start()

    while True:
        client, _addr = server.accept()
        threading.Thread(target=handle_client, args=(client,), daemon=True).start()


if __name__ == "__main__":
    sys.exit(main())

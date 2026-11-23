"""Фаза 6, живой прогон: параллельные CONNECT-туннели через настоящий accept-цикл.

Апстрим подменён локальным эхо-сервером (сеть не нужна), поэтому проверяется
именно поведение моста: лимит соединений, закрытие туннелей, счётчик active_conns.

Запуск: dist\\python\\python.exe -W ignore _audit\\test_live_phase6.py
"""
import os
import socket
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_phase6 import DEFAULT_MODULE_DIR, load_bridge  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))


def fake_open_tunnel(host, port):
    """Эхо вместо Bunny: отвечает HELLO и возвращает всё, что пришлют."""
    server_end, peer_end = socket.socketpair()

    def echo():
        try:
            peer_end.sendall(b"HELLO")
            while True:
                data = peer_end.recv(4096)
                if not data:
                    break
                peer_end.sendall(data)
        except OSError:
            pass
        finally:
            try:
                peer_end.close()
            except OSError:
                pass

    threading.Thread(target=echo, daemon=True).start()
    return server_end, "fake"


def start_server(mod, port):
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", port))
    server.listen(64)

    def loop():
        while True:
            try:
                client, _addr = server.accept()
            except OSError:
                return
            threading.Thread(target=mod.handle_client, args=(client,),
                             daemon=True).start()

    threading.Thread(target=loop, daemon=True).start()
    return server


def read_until(sock, marker, timeout=5.0):
    sock.settimeout(timeout)
    data = b""
    try:
        while marker not in data:
            chunk = sock.recv(4096)
            if not chunk:
                break
            data += chunk
    except OSError:
        pass
    return data


def connect_tunnel(port):
    sock = socket.create_connection(("127.0.0.1", port), timeout=5)
    sock.sendall(b"CONNECT example.com:443 HTTP/1.1\r\nHost: example.com:443\r\n\r\n")
    head = read_until(sock, b"\r\n\r\n")
    return sock, head


def main():
    mod, _path = load_bridge(DEFAULT_MODULE_DIR)
    mod.open_tunnel = fake_open_tunnel
    port = 8890

    # --- 1: 50 параллельных туннелей обслуживаются, потоки не растут бесконечно
    server = start_server(mod, port)
    started = time.monotonic()
    tunnels = []
    errors = []
    for _ in range(50):
        try:
            sock, head = connect_tunnel(port)
            if b"200" not in head:
                errors.append(head[:40])
            tunnels.append(sock)
        except OSError as e:
            errors.append(f"{type(e).__name__}: {e}")
    check("50 параллельных туннелей открыты", not errors and len(tunnels) == 50,
          str(errors[:3]))
    payload_ok = 0
    for sock in tunnels:
        try:
            sock.sendall(b"ping")
            if b"ping" in read_until(sock, b"ping"):
                payload_ok += 1
        except OSError:
            pass
    check("данные ходят через все туннели", payload_ok == 50, f"{payload_ok}/50")
    check("ниже потолка 256 лимит не срабатывает",
          mod._conn_slots._value == mod.MAX_CONNS - len(tunnels),
          f"занято {mod.MAX_CONNS - mod._conn_slots._value} из {mod.MAX_CONNS}")
    for sock in tunnels:
        try:
            sock.close()
        except OSError:
            pass
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and mod._state["active_conns"] != 0:
        time.sleep(0.1)
    check("active_conns вернулся к 0", mod._state["active_conns"] == 0,
          str(mod._state["active_conns"]))
    check("слоты освобождены", mod._conn_slots._value == mod.MAX_CONNS,
          f"свободно {mod._conn_slots._value}")
    print(f"50 туннелей за {time.monotonic() - started:.2f} c")

    # --- 2: лимит 8 -> лишние получают 503, число потоков ограничено
    mod.MAX_CONNS = 8
    mod._conn_slots = threading.BoundedSemaphore(8)
    base_threads = threading.active_count()
    held = []
    over_limit = 0
    for _ in range(20):
        try:
            sock, head = connect_tunnel(port)
            if b"200" in head:
                held.append(sock)
            elif b"503" in head:
                over_limit += 1
            else:
                over_limit += 0
        except OSError:
            pass
    time.sleep(0.5)
    extra = threading.active_count() - base_threads
    check("при лимите 8 открылось ровно 8", len(held) == 8, f"{len(held)}")
    check("лишние получили 503", over_limit >= 10, f"{over_limit}")
    check("потоки не растут сверх лимита", extra <= 8 * 4 + 6, f"прирост {extra}")
    for sock in held:
        try:
            sock.close()
        except OSError:
            pass
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and mod._state["active_conns"] != 0:
        time.sleep(0.1)
    check("после лимита active_conns = 0", mod._state["active_conns"] == 0,
          str(mod._state["active_conns"]))

    try:
        server.close()
    except OSError:
        pass

    passed = sum(1 for _n, ok, _d in RESULTS if ok)
    for name, ok, detail in RESULTS:
        mark = "OK  " if ok else "FAIL"
        suffix = f"  [{detail}]" if (detail and not ok) else ""
        print(f"{mark} {name}{suffix}")
    print(f"\n{passed}/{len(RESULTS)}")
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())

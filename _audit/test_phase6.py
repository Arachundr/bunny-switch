"""Фаза 6 (З8): устойчивость моста.

Проверки без реальной сети:
  * лимит соединений BoundedSemaphore(256): переполнение -> 503 и сокет закрыт,
    слот не теряется;
  * слот возвращается после обычного обслуживания (ping);
  * pump() завершается по простою (таймаут сокета) и по жёсткому потолку жизни;
  * обычный HTTP-путь закрывает апстрим (try/finally);
  * в pump() один shutdown, `import re` на уровне модуля.

Запуск: dist\\python\\python.exe -W ignore _audit\\test_phase6.py
        (--module-dir <dir> — проверять другой каталог bridge, для фальсификации)
"""
import argparse
import ast
import importlib.util
import os
import socket
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)
DEFAULT_MODULE_DIR = os.path.join(BASE, "dist", "bridge")

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))


def load_bridge(module_dir):
    sys.path.insert(0, module_dir)
    path = os.path.join(module_dir, "bunny_bridge.py")
    spec = importlib.util.spec_from_file_location("bridge_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, path


def read_all(sock, timeout=3.0):
    data = b""
    sock.settimeout(timeout)
    try:
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            data += chunk
    except OSError:
        pass
    return data


def wait_thread(thread, timeout=3.0):
    thread.join(timeout)
    return not thread.is_alive()


# ---------------------------------------------------------------- tests

def test_constants(mod, path):
    with open(path, "r", encoding="utf-8") as f:
        src = f.read()
    tree = ast.parse(src)
    top_import = any(
        isinstance(node, ast.Import) and any(alias.name == "re" for alias in node.names)
        for node in tree.body)
    check("import re на уровне модуля", top_import)
    check("в pump() один shutdown(SHUT_WR)", src.count("destination.shutdown") == 1,
          f"найдено {src.count('destination.shutdown')}")
    check("лимит соединений 256", getattr(mod, "MAX_CONNS", None) == 256)
    check("семафор BoundedSemaphore",
          isinstance(getattr(mod, "_conn_slots", None), threading.BoundedSemaphore))
    check("idle 900 с, потолок 3600 с",
          getattr(mod, "TUNNEL_IDLE_SEC", None) == 900
          and getattr(mod, "TUNNEL_MAX_SEC", None) == 3600)


def test_conn_limit(mod):
    old = mod._conn_slots
    mod._conn_slots = threading.BoundedSemaphore(1)
    try:
        mod._conn_slots.acquire()          # занимаем единственный слот
        client, peer = socket.socketpair()
        thread = threading.Thread(target=mod.handle_client, args=(client,), daemon=True)
        thread.start()
        data = read_all(peer, 3.0)
        check("переполнение -> 503", b"503" in data, data[:60])
        check("переполнение закрывает сокет", wait_thread(thread))
        # отказ не должен «съедать» слот: отпускаем свой, снова доступен один
        mod._conn_slots.release()
        got = mod._conn_slots.acquire(blocking=False)
        check("отказ не занимает слот", got)
        if got:
            mod._conn_slots.release()
        peer.close()
    finally:
        try:
            mod._conn_slots.release()
        except ValueError:
            pass
        mod._conn_slots = old


def test_slot_released(mod):
    old = mod._conn_slots
    mod._conn_slots = threading.BoundedSemaphore(1)
    try:
        client, peer = socket.socketpair()
        peer.sendall(b"GET /bunny-bridge-ping HTTP/1.1\r\nHost: bridge\r\n\r\n")
        thread = threading.Thread(target=mod.handle_client, args=(client,), daemon=True)
        thread.start()
        data = read_all(peer, 3.0)
        check("ping отвечает 200 OK", b"OK " in data, data[:60])
        check("слот вернулся после обслуживания",
              wait_thread(thread) and mod._conn_slots.acquire(blocking=False))
        mod._conn_slots.release()
        peer.close()
    finally:
        try:
            mod._conn_slots.release()
        except ValueError:
            pass
        mod._conn_slots = old


def test_pump_idle(mod):
    source, destination = socket.socketpair()
    source.settimeout(0.3)             # как TUNNEL_IDLE_SEC, только короткий
    thread = threading.Thread(target=mod.pump, args=(source, destination), daemon=True)
    started = time.monotonic()
    thread.start()
    check("pump завершается по простою",
          wait_thread(thread, 2.0) and time.monotonic() - started < 2.0)


def test_pump_deadline(mod):
    source, destination = socket.socketpair()
    source.settimeout(5.0)
    started = time.monotonic()
    mod.pump(source, destination, started - 1)   # потолок жизни уже истёк
    check("pump завершается по потолку жизни", time.monotonic() - started < 1.0)


def test_pump_drip_keeps_alive(mod):
    """Стрим с паузами короче idle живёт долго: таймаут отсчитывает тишину."""
    source, destination = socket.socketpair()
    received = bytearray()

    def reader():
        destination.settimeout(6.0)
        try:
            while len(received) < 6:
                chunk = destination.recv(4096)
                if not chunk:
                    break
                received.extend(chunk)
        except OSError:
            pass

    def drip():
        try:
            for _ in range(6):
                time.sleep(0.3)         # пауза меньше idle (1 с) — туннель жив
                source.sendall(b"x")
            source.shutdown(socket.SHUT_WR)
        except OSError:
            pass

    reader_thread = threading.Thread(target=reader, daemon=True)
    reader_thread.start()
    source.settimeout(1.0)
    threading.Thread(target=drip, daemon=True).start()
    threaded = threading.Thread(target=mod.pump, args=(source, destination),
                                daemon=True)
    threaded.start()
    ok = wait_thread(threaded, 6.0)
    reader_thread.join(2.0)
    check("паузы короче idle не рвут стрим", ok and len(received) == 6,
          f"получено {len(received)}")


def test_http_closes_upstream(mod):
    upstream_server, upstream_peer = socket.socketpair()
    original = mod.open_tunnel
    mod.open_tunnel = lambda host, port: (upstream_server, "test-server")
    client, peer = socket.socketpair()
    try:
        peer.sendall(b"GET http://example.com/ HTTP/1.1\r\nHost: example.com\r\n\r\n")
        thread = threading.Thread(target=mod.handle_client, args=(client,), daemon=True)
        thread.start()
        upstream_peer.settimeout(2.0)
        forwarded = upstream_peer.recv(4096)
        check("запрос доходит до апстрима", b"GET http://example.com/" in forwarded,
              forwarded[:60])
        upstream_peer.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n"
                              b"Connection: close\r\n\r\nhi")
        upstream_peer.shutdown(socket.SHUT_WR)
        data = read_all(peer, 3.0)
        check("ответ доходит до клиента", b"hi" in data, data[:60])
        check("обработчик завершился", wait_thread(thread))
        upstream_peer.settimeout(2.0)
        try:
            tail = upstream_peer.recv(4096)
        except OSError:
            tail = b""
        check("мост закрыл апстрим (try/finally)", tail == b"", repr(tail))
        peer.close()
    finally:
        mod.open_tunnel = original
        for sock in (upstream_server, upstream_peer):
            try:
                sock.close()
            except OSError:
                pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--module-dir", default=DEFAULT_MODULE_DIR)
    args = parser.parse_args()

    mod, path = load_bridge(os.path.abspath(args.module_dir))
    for label, fn in (("константы", lambda: test_constants(mod, path)),
                      ("лимит соединений", lambda: test_conn_limit(mod)),
                      ("освобождение слота", lambda: test_slot_released(mod)),
                      ("pump по простою", lambda: test_pump_idle(mod)),
                      ("pump по потолку", lambda: test_pump_deadline(mod)),
                      ("pump и паузы", lambda: test_pump_drip_keeps_alive(mod)),
                      ("закрытие апстрима", lambda: test_http_closes_upstream(mod))):
        try:
            fn()
        except Exception as e:      # старый код без нужных функций — это провал
            RESULTS.append((f"{label}: исключение", False,
                            f"{type(e).__name__}: {e}"))

    passed = sum(1 for _n, ok, _d in RESULTS if ok)
    for name, ok, detail in RESULTS:
        mark = "OK  " if ok else "FAIL"
        suffix = f"  [{detail}]" if (detail and not ok) else ""
        print(f"{mark} {name}{suffix}")
    print(f"\n{passed}/{len(RESULTS)}")
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())

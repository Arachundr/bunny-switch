# -*- coding: utf-8 -*-
"""Провайдер Censor Tracker: разбор списка релеев, кэш, паспорт.

Сеть не используется: ответ API подменяется. Проверяется то, на чём
в прошлый раз спотыкались — массив вместо объекта, фильтр active/weight,
пустой список и битый JSON.
"""

import json
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _helpers  # noqa: E402

import providers  # noqa: E402


def _node(name, host, port, active=True, weight=10):
    return {"name": name, "server": host, "port": port, "pingHost": host,
            "pingPort": 39263, "weight": weight, "active": active}


GOOD_LIST = [
    _node("ct-relay-ru-14", "82.147.75.254", 45678),
    _node("ct-relay-ru-13", "82.147.75.106", 45678),
    _node("ct-relay-ru-12", "82.147.75.95", 45678, active=False),
    _node("ct-relay-ru-09", "82.147.75.124", "45678", weight=0),
]


class _FakeResponse(object):
    def __init__(self, payload):
        self._body = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class CensorParseTest(unittest.TestCase):
    def test_array_is_accepted(self):
        # Главное отличие от json_config: ответ — массив, а не объект.
        pool = providers.CensorProvider._parse_pool(GOOD_LIST)
        self.assertEqual(set(pool), {"ct-relay-ru-14", "ct-relay-ru-13"})
        self.assertEqual(pool["ct-relay-ru-14"], ("82.147.75.254", 45678))

    def test_active_and_weight_filter(self):
        pool = providers.CensorProvider._parse_pool([
            _node("off", "1.1.1.1", 443, active=False),
            _node("zero", "2.2.2.2", 443, weight=0),
            _node("on", "3.3.3.3", 443),
        ])
        self.assertEqual(set(pool), {"on"})

    def test_bad_entries_are_skipped(self):
        pool = providers.CensorProvider._parse_pool([
            "not-a-dict",
            {"name": "no-port", "server": "h", "active": True, "weight": 1},
            {"name": "bad-port", "server": "h", "port": "x", "active": True},
            {"name": "no-host", "port": 443, "active": True, "weight": 1},
            _node("ok", "h", 443),
        ])
        self.assertEqual(set(pool), {"ok"})

    def test_empty_and_wrong_shape(self):
        self.assertEqual(providers.CensorProvider._parse_pool([]), {})
        self.assertEqual(providers.CensorProvider._parse_pool({}), {})
        self.assertEqual(providers.CensorProvider._parse_pool(None), {})


class CensorProviderTest(unittest.TestCase):
    def _provider(self, payload=GOOD_LIST, log=None):
        provider = providers.CensorProvider(
            "censor", {"type": "censor"}, log=log or (lambda m: None))
        provider._pool = provider._parse_pool(payload)
        provider._pool_ts = time.time()
        return provider

    def test_servers_lists_working_relays(self):
        provider = self._provider()
        keys = [key for key, _title in provider.servers()]
        self.assertEqual(keys, ["ct-relay-ru-14", "ct-relay-ru-13"])
        self.assertIn("CT", dict(provider.servers())["ct-relay-ru-14"])

    def test_get_returns_tls_session_without_auth(self):
        provider = self._provider()
        session = provider.get("ct-relay-ru-13", force=True)
        self.assertEqual(session["host"], "82.147.75.106")
        self.assertEqual(session["port"], 45678)
        self.assertEqual(session["scheme"], "https")
        self.assertEqual(session["username"], "")
        self.assertEqual(session["password"], "")
        self.assertTrue(session["expires_at"] > time.time() * 1000)
        self.assertEqual(session["source"], "censor:ct-relay-ru-13")

    def test_unknown_key_falls_back_to_first(self):
        provider = self._provider()
        session = provider.get("no-such-relay", force=True)
        self.assertEqual(session["source"], "censor:ct-relay-ru-14")

    def test_cache_is_per_relay(self):
        provider = self._provider()
        first = provider.get("ct-relay-ru-14", force=True)
        cached = provider.get("ct-relay-ru-14")
        self.assertEqual(cached["host"], first["host"])
        other = provider.get("ct-relay-ru-13", force=True)
        self.assertNotEqual(other["host"], first["host"])

    def test_peek_without_network(self):
        provider = self._provider()
        self.assertIsNone(provider.peek("ct-relay-ru-14"))
        provider.get("ct-relay-ru-14", force=True)
        self.assertIsNotNone(provider.peek("ct-relay-ru-14"))

    def test_invalidate_clears_cache(self):
        provider = self._provider()
        provider.get("ct-relay-ru-14", force=True)
        provider.invalidate("ct-relay-ru-14")
        self.assertIsNone(provider.peek("ct-relay-ru-14"))

    def test_empty_pool_raises(self):
        provider = providers.CensorProvider(
            "censor", {"type": "censor"}, log=lambda m: None)
        provider._pool = {}
        provider._pool_ts = time.time()
        provider._pool_error = (time.time() + 60, "censor: empty")
        with self.assertRaises(providers.ProviderError):
            provider.get("ct-relay-ru-14")

    def test_passport_has_no_secrets(self):
        passport = providers.passport(self._provider())
        self.assertEqual(passport["scheme"], "https")
        self.assertEqual(passport["auth"], "none")
        self.assertEqual(passport["source"], "remote_json")
        self.assertEqual(passport["rotate"], "per_session")
        for secret in ("password", "username", "host", "port"):
            self.assertNotIn(secret, passport)

    def test_default_config_allows_only_443(self):
        # Релеи Censor отвечают 403 на CONNECT к любому порту, кроме 443.
        cfg = providers.DEFAULT_PROVIDERS["censor"]
        provider = providers.CensorProvider("censor", cfg, log=lambda m: None)
        self.assertEqual(provider.allow_ports, [443])
        self.assertTrue(providers.port_allowed(provider, 443))
        self.assertFalse(providers.port_allowed(provider, 6443))
        self.assertFalse(providers.port_allowed(provider, 80))


class CensorRegistryTest(unittest.TestCase):
    def test_registry_builds_censor(self):
        registry, normalized = providers.build_registry({
            "provider": "censor",
            "failover": ["bunny", "censor"],
            "providers": {
                "bunny": {"type": "bunny", "enabled": True},
                "censor": {"type": "censor", "title": "Censor Tracker",
                           "enabled": True},
            },
        }, "id")
        self.assertIn("censor", registry)
        self.assertEqual(registry["censor"].title, "Censor Tracker")
        self.assertIn("censor", normalized["failover"])

    def test_censor_in_default_failover(self):
        self.assertIn("censor", providers.DEFAULT_FAILOVER)
        self.assertIn("censor", providers.DEFAULT_PROVIDERS)

    def test_disabled_censor_skipped_in_order(self):
        registry, normalized = providers.build_registry({
            "provider": "bunny",
            "failover": ["bunny", "censor"],
            "providers": {
                "bunny": {"type": "bunny", "enabled": True},
                "censor": {"type": "censor", "enabled": False},
            },
        }, "id")
        order = providers.enabled_order(registry, normalized)
        self.assertNotIn("censor", order)


if __name__ == "__main__":
    unittest.main()
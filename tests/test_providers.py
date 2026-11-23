# -*- coding: utf-8 -*-
"""Разбор login:pass@host:port, port_allowed, passport (Фаза 9)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _helpers  # noqa: E402

import providers  # noqa: E402


class ParseUriTest(unittest.TestCase):
    def test_login_password_host_port(self):
        parsed = providers._parse_uri("user:secret@1.2.3.4:8080")
        self.assertEqual(parsed, {
            "host": "1.2.3.4", "port": 8080,
            "username": "user", "password": "secret"})

    def test_host_port_without_auth(self):
        parsed = providers._parse_uri("proxy.example.com:3128")
        self.assertEqual(parsed["host"], "proxy.example.com")
        self.assertEqual(parsed["port"], 3128)
        self.assertEqual(parsed["username"], "")
        self.assertEqual(parsed["password"], "")

    def test_strips_surrounding_spaces(self):
        parsed = providers._parse_uri("  u:p@h:1  ")
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["host"], "h")

    def test_login_without_password_is_rejected(self):
        # 'login@host:port' бесполезен: пароль пустой.
        self.assertIsNone(providers._parse_uri("user@host:80"))

    def test_scheme_prefix_is_rejected(self):
        self.assertIsNone(providers._parse_uri("http://host:80"))

    def test_non_numeric_port_is_rejected(self):
        self.assertIsNone(providers._parse_uri("host:abc"))

    def test_empty_and_none(self):
        self.assertIsNone(providers._parse_uri(""))
        self.assertIsNone(providers._parse_uri(None))
        self.assertIsNone(providers._parse_uri("no-port-here"))


class PortAllowedTest(unittest.TestCase):
    def _provider(self, allow_ports):
        provider = providers.JsonConfigProvider(
            "p", {"type": "json_config", "url": "http://example.invalid"})
        provider.allow_ports = allow_ports
        return provider

    def test_none_means_any_port(self):
        provider = self._provider(None)
        self.assertTrue(providers.port_allowed(provider, 80))
        self.assertTrue(providers.port_allowed(provider, 443))
        self.assertTrue(providers.port_allowed(provider, "abc"))

    def test_list_restricts(self):
        provider = self._provider([443])
        self.assertTrue(providers.port_allowed(provider, 443))
        self.assertFalse(providers.port_allowed(provider, 80))

    def test_int_and_string_accept(self):
        self.assertTrue(providers.port_allowed(self._provider(443), 443))
        self.assertTrue(providers.port_allowed(self._provider(["443"]), 443))

    def test_empty_list_blocks_everything(self):
        self.assertFalse(providers.port_allowed(self._provider([]), 443))

    def test_bad_target_port(self):
        self.assertFalse(providers.port_allowed(self._provider([443]), "abc"))


class PassportTest(unittest.TestCase):
    def _provider(self, **cfg):
        config = {"type": "json_config", "url": "http://example.invalid"}
        config.update(cfg)
        return providers.JsonConfigProvider("p", config)

    def test_passport_reports_capabilities_without_secrets(self):
        provider = self._provider(allow_ports=[443], scheme="https",
                                  connect_timeout=5, limits="10 Мбит/с")
        passport = providers.passport(provider)
        self.assertEqual(passport["scheme"], "https")
        self.assertEqual(passport["allow_ports"], [443])
        self.assertEqual(passport["connect_timeout"], 5.0)
        self.assertEqual(passport["limits"], "10 Мбит/с")
        for secret in ("password", "username", "host", "port"):
            self.assertNotIn(secret, passport)

    def test_apply_passport_overrides_defaults(self):
        provider = self._provider()
        provider.apply_passport({"allow_ports": [80, 443], "scheme": "HTTPS",
                                 "connect_timeout": "3.5", "session_ttl": 60})
        self.assertEqual(provider.allow_ports, [80, 443])
        self.assertEqual(provider.scheme, "https")
        self.assertEqual(provider.connect_timeout, 3.5)
        self.assertEqual(provider.session_ttl, 60)

    def test_bad_passport_values_keep_defaults_and_warn(self):
        warnings = []
        provider = providers.JsonConfigProvider(
            "p", {"type": "json_config", "url": "http://example.invalid"},
            log=warnings.append)
        provider.apply_passport({"allow_ports": ["x"], "connect_timeout": -1,
                                 "session_ttl": 0})
        self.assertIsNone(provider.allow_ports)
        self.assertEqual(provider.connect_timeout, 8.0)
        self.assertGreaterEqual(len(warnings), 3)


class RegistryTest(unittest.TestCase):
    def test_defaults_are_added_when_providers_missing(self):
        registry, normalized = providers.build_registry({}, "install-id")
        self.assertIn("bunny", registry)
        self.assertIn("providers", normalized)
        self.assertTrue(normalized["failover"])

    def test_top_level_browser_cache_moves_into_bunny(self):
        registry, _ = providers.build_registry({"allow_browser_cache": False}, "id")
        self.assertFalse(registry["bunny"].allow_browser_cache)

    def test_disabled_provider_skipped_in_order(self):
        registry, normalized = providers.build_registry({
            "provider": "bunny",
            "failover": ["bunny", "dp"],
            "providers": {
                "bunny": {"type": "bunny", "enabled": True},
                "dp": {"type": "json_config", "url": "http://x", "enabled": False},
            },
        }, "id")
        order = providers.enabled_order(registry, normalized)
        self.assertEqual(order[0], "bunny")
        self.assertNotIn("dp", order)


if __name__ == "__main__":
    unittest.main()

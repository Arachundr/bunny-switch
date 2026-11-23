# -*- coding: utf-8 -*-
"""Слияние настроек и атомарная запись моста (Фаза 9).

Мост владеет только provider/current_server/autoswitch. Поля GUI
(apps/env_apps/autostart) обязаны переживать сохранение моста.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _helpers  # noqa: E402

import bunny_bridge  # noqa: E402


def _base_settings():
    return {
        "provider": "bunny",
        "current_server": "frankfurt",
        "autoswitch": True,
        "apps": ["C:\\Program Files\\App\\app.exe"],
        "env_apps": [{"name": "Скрипт", "target": "C:\\tmp\\script.py"}],
        "autostart": True,
        "close_action": "tray",
        "providers": {"bunny": {"type": "bunny"}},
        "failover": ["bunny"],
    }


class SettingsMergeTest(unittest.TestCase):
    def setUp(self):
        self.base, self.settings_path, self.logs = _helpers.make_temp_app()
        self._saved = (bunny_bridge.SETTINGS, bunny_bridge.CONFIG_DIR,
                       bunny_bridge.LOGS_DIR, bunny_bridge.LOG_FILE)
        _helpers.point_bridge_at(bunny_bridge, self.settings_path, self.logs)
        _helpers.write_settings(self.settings_path, _base_settings())

    def tearDown(self):
        bunny_bridge.SETTINGS, bunny_bridge.CONFIG_DIR, \
            bunny_bridge.LOGS_DIR, bunny_bridge.LOG_FILE = self._saved
        _helpers.remove_tree(self.base)

    def _set_state(self, provider, server, autoswitch):
        with bunny_bridge._lock:
            bunny_bridge._state["provider"] = provider
            bunny_bridge._state["server"] = server
            bunny_bridge._state["autoswitch"] = autoswitch

    def _bridge_log(self):
        path = os.path.join(self.logs, "bridge.log")
        if not os.path.exists(path):
            return ""
        with open(path, "r", encoding="utf-8") as f:
            return f.read()

    def test_merge_keeps_gui_fields_and_updates_own(self):
        self._set_state("bunny", "vienna_free", False)
        bunny_bridge.save_settings()

        data = _helpers.read_settings(self.settings_path)
        # Поля моста обновлены.
        self.assertEqual(data["provider"], "bunny")
        self.assertEqual(data["current_server"], "vienna_free")
        self.assertFalse(data["autoswitch"])
        # Поля GUI сохранены.
        self.assertEqual(data["apps"], ["C:\\Program Files\\App\\app.exe"])
        self.assertEqual(data["env_apps"][0]["name"], "Скрипт")
        self.assertIs(data["autostart"], True)
        self.assertEqual(data["close_action"], "tray")
        self.assertIn("providers", data)

    def test_write_is_atomic_no_tmp_left(self):
        self._set_state("bunny", "netherlands_free", True)
        bunny_bridge.save_settings()
        self.assertFalse(os.path.exists(self.settings_path + ".tmp"))
        # Файл читается как обычный JSON (не полузаписан).
        data = _helpers.read_settings(self.settings_path)
        self.assertEqual(data["current_server"], "netherlands_free")

    def test_broken_json_is_not_overwritten(self):
        broken = "{ это не json"
        with open(self.settings_path, "w", encoding="utf-8") as f:
            f.write(broken)
        self._set_state("bunny", "vienna_free", True)
        bunny_bridge.save_settings()

        with open(self.settings_path, "r", encoding="utf-8") as f:
            self.assertEqual(f.read(), broken)
        self.assertFalse(os.path.exists(self.settings_path + ".tmp"))
        self.assertIn("save settings skipped: unreadable", self._bridge_log())

    def test_missing_file_is_not_recreated(self):
        # Нет файла — нечего сливать; мост не создаёт settings.json сам
        # (это делает GUI при первом запуске), чтобы не плодить огрызок.
        os.remove(self.settings_path)
        self._set_state("bunny", "vienna_free", False)
        bunny_bridge.save_settings()
        self.assertFalse(os.path.exists(self.settings_path))
        self.assertIn("save settings skipped: unreadable", self._bridge_log())


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""Общие помощники для тестов BunnySwitch (Фаза 9).

Все тесты работают во временных папках и НЕ читают настоящий
``config\\settings.json`` — реальные учётные данные не используются.
"""

import json
import os
import shutil
import sys
import tempfile

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS_DIR)
BUILD = os.path.join(ROOT, "build")

# Тесты живут рядом с исходниками моста (build/), а не с копией dist/,
# поэтому импортируют именно build\*.py — единый источник кода.
if BUILD not in sys.path:
    sys.path.insert(0, BUILD)


def make_temp_app():
    """Временная структура «app»: config/ + logs/ + settings.json."""
    base = tempfile.mkdtemp(prefix="bunny-test-")
    config = os.path.join(base, "config")
    logs = os.path.join(base, "logs")
    os.makedirs(config, exist_ok=True)
    os.makedirs(logs, exist_ok=True)
    return base, os.path.join(config, "settings.json"), logs


def write_settings(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def read_settings(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def point_bridge_at(bridge, settings_path, logs_dir):
    """Перенаправляет глобальные пути bunny_bridge во временную папку."""
    bridge.SETTINGS = settings_path
    bridge.CONFIG_DIR = os.path.dirname(settings_path)
    bridge.LOGS_DIR = logs_dir
    bridge.LOG_FILE = os.path.join(logs_dir, "bridge.log")


def remove_tree(path):
    shutil.rmtree(path, ignore_errors=True)

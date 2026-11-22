# BunnySwitch — аудит и переработка

## Фаза 0 — подготовка (выполнено 2026-11-22)

| Что | Где |
|---|---|
| Полная копия «до аудита» | `D:\Programs\BunnySwitch_backup_20261122` (112 файлов, 82,3 МБ, сверено по количеству и размеру) |
| Git-репозиторий | `D:\Programs\BunnySwitch` (ветка `main`, коммит `baseline: BunnySwitch before audit`) — только локально, без remote |
| `.gitignore` | `dist/python/`, `dist/ProxyBridge/`, `__pycache__/`, `*.bak*`, `_tmp/`, `logs/`, `*.exe`, `_audit/test-dist/` |
| Эталон (снимок + SHA256) | `_audit\baseline_20261122\` — `bridge\*.py`, `build\BunnySwitch.cs`, `config\settings.json`, `MANIFEST-SHA256.txt` |
| Тестовый экземпляр | `D:\Programs\BunnySwitch_test` (копия `dist`, свои `config\` и `logs\`) |
| Запуск теста | `D:\Programs\BunnySwitch_test\RUN-TEST.cmd` → `BUNNY_NO_PROXYBRIDGE=1`, `BUNNY_NO_ELEVATE=1`, `BUNNY_BRIDGE_PORT=8891` |

Важно: `settings.json` содержит секреты (Browsec `cid`, ключ провайдера) — репозиторий локальный, в публику не отдавать.

## Правила работы с тестовым экземпляром

1. Живая установка сейчас запущена (`D:\Programs\BunnySwitch\dist\BunnySwitch.exe`, мост на 8899). Её не трогаем.
2. **Не закрывать тестовый экземпляр через меню «Выход»**: `ExitApp()` в `BunnySwitch.cs:1909` безусловно вызывает `DisableSystemProxy()` и убивает **все** процессы `ProxyBridge` — то есть гасит живую установку.
   Безопасно: `taskkill /F /IM BunnySwitch.exe` только для процесса из `BunnySwitch_test`, затем `http://127.0.0.1:8891/bunny-bridge-stop`.
3. `BUNNY_NO_ELEVATE=1` не отменяет повышение прав (в логе `elevated=True, IL=High`) — ограничение будет разобрано в следующих фазах.

## Замечено при подготовке (для следующих фаз)

- `dist\logs` живого экземпляра весит ~3,4 МБ (3 файла) — в копию теста логи намеренно не переносились.
- `settings.json → autostart` читается/пишется в UI, но нигде не применяется (автозапуск не создаётся).
- `BUNNY_NO_ELEVATE` проверяется только в `Main` (перезапуск с правами), сам `.exe` всё равно стартует с IL=High.

## Smoke-тест тестового стенда (2026-11-22, пройден)

- старт `BunnySwitch_test\BunnySwitch.exe` с тремя переменными → мост поднялся на `127.0.0.1:8891` (pid 17524);
- логи пишутся только в `BunnySwitch_test\logs` (`gui.log`, `bridge.log`);
- системный прокси остался выключен (`ProxyEnable=0`), живые `BunnySwitch` pid 11244 / `ProxyBridge` 15200 / `ProxyBridgeSvc` 3360 и мост 8899 не затронуты;
- после проверки тестовый мост остановлен, порт 8891 свободен.

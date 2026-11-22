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

## Фаза 1 — один владелец settings.json (К1), выполнено 2026-11-22

Проблема: GUI писал весь старый снимок настроек и затирал `provider` / `current_server` /
`autoswitch`, которые успевал поменять мост.

Что сделано:

| Файл | Изменение |
|---|---|
| `build\BunnySwitch.cs` → `SaveSettings()` | перед записью перечитывает `settings.json`; переносит туда только свои поля (`apps`, `env_apps`, `autostart`); запись атомарная (`.tmp` + `File.Replace`, фолбэк — `Move`); при битом/занятом файле пишет ошибку в `gui.log` и **не** перезаписывает файл |
| `dist\bridge\bunny_bridge.py` → `save_settings()` | то же слияние (только `provider`/`current_server`/`autoswitch`), атомарность сохранена, чтение с повтором при `OSError` (гонка с GUI), битый JSON → `save settings skipped: unreadable (...)` в `bridge.log` |
| попутно | убран дублирующийся `destination.shutdown()` в `pump()` |

`build\bunny_bridge.py` синхронизирован с `dist\bridge\bunny_bridge.py` (в build лежала
старая версия без правок таймаутов из прошлой сессии; теперь оба файла одинаковы).

Сборка exe (как в PORTABLE-README): `csc /target:winexe /out:..\dist\BunnySwitch.new.exe ...`
Готовый exe лежит как `dist\BunnySwitch.new.exe` — живой `dist\BunnySwitch.exe` занят
запущенным процессом, замена произойдёт при следующем перезапуске GUI.

### Тесты фазы 1 (все зелёные)

| Скрипт | Что проверяет | Результат |
|---|---|---|
| `_audit\test_phase1.py` | реальный GUI в тестовом стенде: клик по чекбоксу «Запускать при входе» после того, как «мост» поменял `provider`/`current_server`/`autoswitch`; сохранение `apps`; ответ моста на `/bunny-bridge-autoswitch` не затирает поля GUI; битый JSON не перезаписывается и пишется в лог | 19/19 |
| `_audit\test_bridge_save.py` | `save_settings()` моста: слияние полей, битый JSON (быстро, без повторов, файл цел), повтор чтения при временной блокировке файла (CreateFile с share=0 на 250 мс) | 13/13 |

Проверка на «старом» exe (до фазы 1) тем же `test_phase1.py`: 5 проверок падают
(`provider`, `current_server`, `autoswitch` откатываются, битый JSON затирается) —
то есть тест действительно ловит исходную проблему.

Запуск: `dist\python\python.exe -W ignore _audit\test_phase1.py` (стенд поднимается и
гасится сам; `config\settings.json` теста восстанавливается в конце).

## Побочная находка 2026-11-22: испорченный PATH в реестре (исправлено)

Пока шли тесты, перестали находиться `powershell`, `git`, `findstr`. Причина не в проекте,
а в системе: и в `HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Environment\Path`,
и в `HKCU\Environment\Path` лежал текст `%PATH%;D:\dotnet` (вместо реального списка),
т.е. какой-то установщик записал нераскрытую переменную.

Восстановление (`_audit\fix_path.py`):
- старые значения сохранены в `_audit\path-backup-<дата>.txt`;
- прежний список вытащен из живых процессов (`_audit\read_env.py` читает блок окружения
  процесса через PEB, `_audit\find_healthy_path.py` ищет процесс с целым PATH);
- `HKLM\...\Path` = системные каталоги, `HKCU\Environment\Path` = всё остальное
  (dotnet, git, nodejs, ProxyBridge, hermes, npm). Несуществующие каталоги выброшены;
- разослано `WM_SETTINGCHANGE` — Explorer сразу подхватил, новые программы видят команды
  (проверено `_audit\verify_path.py`: powershell, git, nodejs, findstr находятся).

## Smoke-тест тестового стенда (2026-11-22, пройден)

- старт `BunnySwitch_test\BunnySwitch.exe` с тремя переменными → мост поднялся на `127.0.0.1:8891` (pid 17524);
- логи пишутся только в `BunnySwitch_test\logs` (`gui.log`, `bridge.log`);
- системный прокси остался выключен (`ProxyEnable=0`), живые `BunnySwitch` pid 11244 / `ProxyBridge` 15200 / `ProxyBridgeSvc` 3360 и мост 8899 не затронуты;
- после проверки тестовый мост остановлен, порт 8891 свободен.

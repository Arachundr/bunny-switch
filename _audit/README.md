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
2. **Тестовый экземпляр теперь можно закрывать «Выходом»**: с фазы 3 `ExitApp()` завершает только свой `ProxyBridge` и возвращает системный прокси. (До фазы 3 выход убивал все процессы `ProxyBridge` — пункт оставлен как история.)
   Безопасно и по-прежнему: `taskkill /F /IM BunnySwitch.exe` только для процесса из `BunnySwitch_test`, затем `http://127.0.0.1:8891/bunny-bridge-stop`.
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

## Фаза 2 — самоподъём моста и ProxyBridge (К3), выполнено 2026-11-23

Проблема: упавший мост GUI только показывал («Мост не отвечает»), но не поднимал.

Что сделано (`build\BunnySwitch.cs`):

| Место | Изменение |
|---|---|
| `UpdateStatus()` | при успешном опросе сбрасываются счётчики восстановления и вызывается `ProxyWatchdog()`; при исключении считается `bridgeFailCount`, со 2-й неудачи подряд — `BridgeRecover(e)` |
| `BridgeRecover()` | «Перезапуск моста (N/3)…», при необходимости гасит прежний `bridgeProcess`, `StartBridge()` + `WaitBridge(30)`; в лог `Мост восстановлен (попытка N/3)`; не чаще 1 раза в 30 с; после 3 попыток статус `Нужен ручной перезапуск` + одна запись в лог |
| `ProxyWatchdog()` | проверка не чаще раза в 10 с: служба не запущена → `StartService()`; служба есть, процесса `ProxyBridge.exe` нет → `StartProxyBridge()`; лечим не чаще раза в 30 с и не более 3 раз, дальше одна запись в лог (без спама) |
| попутно | `ProxyWatchdog` не работает при `BUNNY_NO_PROXYBRIDGE=1` и пока `proxyDir == null` |

Сборка: `dist\python\python.exe _audit\build_exe.py` → `dist\BunnySwitch.new.exe`;
тестовый стенд обновляется `_audit\deploy_phase2.py` (старый exe стенда — `BunnySwitch.exe.bak-phase1`).

### Тесты фазы 2

| Скрипт | Что проверяет | Результат |
|---|---|---|
| `_audit\test_phase2.py A` | стенд на 8891: убит `bunny_runner.exe`, который слушал порт → мост поднялся сам за **9,1 с** (новый pid), в `gui.log` `Мост не отвечает` / `Перезапуск моста 1/3` / `Мост восстановлен (попытка 1/3)`, статус снова «Подключено» | 13/13 |
| `_audit\test_phase2.py B` | стенд с включённым ProxyBridge: убит `ProxyBridge.exe` (служба RUNNING) → через **12 с** процесс снова жил, в логе `ProxyBridge: служба есть, процесса нет — восстановление 1/3` | 9/9 |

Запуск: `dist\python\python.exe -W ignore _audit\test_phase2.py` (или `... A` / `... B`).
Часть B трогает живой ProxyBridge (профиль тот же — `apps` стенда совпадают с живыми) и
перезапускает процесс; мост 8899 при этом не затрагивается.

Замечание: `ProxyBridge.exe`, запущенный GUI через `runas`, может умереть вместе с GUI
через несколько секунд после его закрытия — самоподъём работает, пока GUI жив (это и
есть штатный сценарий: GUI висит в трее). После теста живой процесс восстановлен вручную
(`_audit\restore_proxybridge.py`).

## Фаза 3 — безопасный выход и системный прокси (К2), выполнено 2026-11-23

Проблема: выход убивал **все** процессы `ProxyBridge` (включая чужой
`D:\Programs\agenty\ProxyBridge`) и не всегда возвращал прежний системный прокси —
после «Выхода» могло пропасть всё соединение.

Что сделано (`build\BunnySwitch.cs`):

| Место | Изменение |
|---|---|
| поля формы | `proxyProcess` / `proxyPid` — только **наш** `ProxyBridge`, запущенный этой копией GUI |
| `StartProxyBridge()` | запоминает pid запущенного процесса; если живой `ProxyBridge` уже есть (служба/другой экземпляр) — второй не запускает |
| `StopOwnProxyBridge()` | завершает только процесс с нашим pid; чужие не трогает |
| `RestartProxyBridge()` | вместо убийства всех `ProxyBridge` останавливает только наш; чужой — пишет в лог и не трогает |
| `ExitApp()` | `DisableSystemProxy()` → остановить свой `ProxyBridge` и `bridgeProcess`; служба `ProxyBridgeSvc` не останавливается |
| `SaveProxyBackup()` | перед включением системного прокси сохраняет `ProxyEnable`, `ProxyServer`, `ProxyOverride` в `config\system_proxy_backup.json` (пишется один раз — только исходные значения) |
| `DisableSystemProxy()` / `TryRestoreProxyBackup()` | восстанавливает все три значения из файла, обновляет настройки WinINet, удаляет резерв |
| `InitializeAll()` | если резерв остался после падения — восстанавливает прокси при старте |
| `Program.Main()` | best-effort `Application.ThreadException`, `AppDomain.UnhandledException`, `ProcessExit` → `RestoreProxyOnCrash()` |
| попутно | `HideProxyBridgeWindow()` сворачивает окно только нашего процесса |

Тестовые крючки (включаются только переменными окружения, для `_audit\test_phase3.py`):
`BUNNY_FORCE_SYSTEM_PROXY=1` — включить системный прокси в тестовом стенде,
`BUNNY_TEST_EXIT_MS=<мс>` — вызвать штатный `ExitApp()` через N мс.

Сборка: `dist\python\python.exe _audit\build_exe.py` → `dist\BunnySwitch.new.exe`;
стенд: `dist\python\python.exe _audit\deploy_phase2.py` (копирует new.exe в тестовый стенд).

### Тесты фазы 3

| Скрипт | Что проверяет | Результат |
|---|---|---|
| `_audit\test_phase3.py A` | штатный выход: прокси включён → выход → `ProxyEnable`/`ProxyServer`/`ProxyOverride` вернулись к исходным, резерв удалён, чужой `ProxyBridge` (pid 14828) жив | 15/15 |
| `_audit\test_phase3.py B` | падение: прокси включён → GUI убит `taskkill /F` (резерв и `ProxyEnable=1` остались) → следующий старт восстанавливает прокси из резерва, резерв удалён, чужой `ProxyBridge` жив | 12/12 |
| `_audit\falsify_phase3.py` | старый exe (`BunnySwitch.exe.bak-phase1`) с теми же флагами: системный прокси не включает и резерв не создаёт → тест фазы 3 на нём падает (`FALSIFIED`) | подтверждено |

Перед тестами реальные значения прокси сохраняются и возвращаются в конце;
фактическое состояние после прогона: `ProxyEnable=0`, `ProxyServer`/`ProxyOverride` отсутствуют.

Запуск: `dist\python\python.exe -W ignore _audit\test_phase3.py` (или `... A` / `... B`).

Ограничение: если `ProxyBridge.exe` после перезапуска GUI остался от прошлого
процесса (pid потерян), GUI считает его чужим и не завершает при выходе — это
сознательный выбор в пользу безопасности (лучше оставить живой `ProxyBridge`,
чем убить чужой). Живой GUI при этом всё равно поднимает свой при необходимости.

## Фаза 5 — порт-политика, логи, пауза после 429 (З1, З2), выполнено 2026-11-23

Проблема 1 (З1): `open_tunnel()` сразу падал в `check_port()`: если текущий провайдер
не умеет порт (Browsec — только 443), страница на порту 80 получала ошибку, хотя
рядом есть провайдер, который этот порт умеет. Плюс каждый такой отказ писал строку
в лог — в `bridge.log` накопилось 5 934 строки про порт 80.

Проблема 2 (З2): при ответе API 429 мост продолжал долбить API на каждой странице
(и с `force=True` тоже), получая те же 429.

Что сделано:

| Файл | Изменение |
|---|---|
| `dist\bridge\bunny_bridge.py` | `port_error()` — отказ по порту как текст (None = порт разрешён); `check_port()` оставлен строгим для мест, где отказ обязателен; `_next_usable_candidate()` перебирает кандидатов, пропуская тех, кому порт запрещён |
| `open_tunnel()` | текущий провайдер не умеет порт → при включённом автопереключении ищем того, кто умеет; ошибка `нет провайдера, разрешающего порт N: …` только если запрещено у всех. При выключенном автопереключении провайдер не подменяется, ошибка называет провайдера и порт |
| `log_throttled()` | одна строка на ключ не чаще раза в 30 с, при следующей записи — `(повторов подавлено: N)`; ключи `(provider, port)` для отказов порта и `(connect-fail/http-fail, port, текст)` для отказов дозвона. Таблица чистится от записей старше часа |
| `dist\bridge\bunny_api.py` | `SessionManager`: при `api http 429` — пауза `RATE_LIMIT_PAUSE_SEC = 60` с; во время паузы API не вызывается, отдаётся закэшированная сессия (даже подстаревшая), `force=True` паузу не обходит; успешный ответ паузу снимает. `paused_for` — сколько секунд осталось |
| `dist\bridge\providers.py` | `BunnyProvider.invalidate()` во время паузы после 429 не выбрасывает кэш (иначе пауза остаётся без резерва) |
| `build\*` | те же три файла синхронизированы |

### Тесты фазы 5

| Скрипт | Что проверяет | Результат |
|---|---|---|
| `_audit\test_phase5.py` | порт-политика без сети (текущий [443] + сосед [80] → уходим через соседа; все [443] → внятная ошибка; autoswitch выкл → без подмены; `check_port` по-прежнему строгий); лог: 5 отказов → 1 строка, после 30 с — с числом подавленных; 429 → пауза 60 с, API не дёргается (в т.ч. `force=True`), кэш отдаётся, после паузы API снова работает, обычная ошибка паузу не включает | 20/20 |
| `_audit\test_phase5_live.py` | тестовый стенд, порт 8892, провайдер `browsec` (allow_ports=[443]): 5 запросов `http://example.com/` → все `200 OK` через `bunny:frankfurt`, в логе одна строка `port blocked: provider=browsec port=80`, пачки `FAIL` нет | 6/6 |
| `_audit\falsify_phase5.py` | тот же мини-пробник (`falsify_phase5_probe.py`) на коде из HEAD (фаза 4): порт 80 падает, 429 не паузит (2 запроса к API) → тест ловит исходный баг | `FALSIFIED` |

Запуск: `dist\python\python.exe -W ignore _audit\test_phase5.py`;
живой прогон — `... _audit\test_phase5_live.py` (стенд сам поднимает и гасит мост,
`settings.json` стенда восстанавливается в конце); фальсификация — `... _audit\falsify_phase5.py`.

Откат: вернуть `check_port(provider, target_port)` в начало `open_tunnel()` и убрать
`log_throttled` / паузу в `SessionManager` (файлы берутся из коммита фазы 4).

Живой мост 8899 продолжает работать на старом коде в памяти — правки подхватятся
при следующем запуске GUI (или `http://127.0.0.1:8899/bunny-bridge-stop` и повторный старт).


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

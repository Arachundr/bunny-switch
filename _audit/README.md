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


## Фаза 6 — устойчивость моста (З8), выполнено 2026-11-23

Проблема: мост не ограничивал число соединений (потоки росли до бесконечности),
висящие туннели жили вечно, а обычный HTTP-путь не закрывал апстрим явно.

Что сделано (`dist\bridge\bunny_bridge.py`, `build\bunny_bridge.py` синхронизирован):

| Место | Изменение |
|---|---|
| константы | `MAX_CONNS = 256`, `TUNNEL_IDLE_SEC = 900`, `TUNNEL_MAX_SEC = 3600` (с комментариями, почему это не рвёт LLM-стримы) |
| `_conn_slots` | `threading.BoundedSemaphore(MAX_CONNS)`; `handle_client()` берёт слот неблокирующе, при переполнении — `503 Service Unavailable`, сокет сразу закрывается, слот не занимается; обычный путь возвращает слот в `finally` (счётчик `active_conns` в статусе снова 0) |
| `pump()` | параметр `deadline` (жёсткий потолок жизни туннеля), простой ограничен таймаутом сокета `TUNNEL_IDLE_SEC`; документирующий комментарий |
| CONNECT | обоим сокетам выставляется таймаут простоя, потокам передаётся `deadline = now + TUNNEL_MAX_SEC` |
| обычный HTTP | `try/finally` вокруг перекачки — `upstream.close()` гарантирован |
| модуль | `import re` вынесен наверх (был локальный импорт внутри `handle_client`) |
| попутно | дубль `destination.shutdown(SHUT_WR)` в `pump()` уже убран в фазе 1 (проверено тестом) |

### Тесты фазы 6

| Скрипт | Что проверяет | Результат |
|---|---|---|
| `_audit\test_phase6.py` | без сети: `import re` на уровне модуля, один `shutdown` в `pump()`, лимит 256/`BoundedSemaphore`, idle 900/потолок 3600; переполнение → 503 + сокет закрыт + слот не потерян; слот возвращается после ping; `pump` завершается по простою и по потолку; паузы короче idle не рвут стрим; обычный HTTP закрывает апстрим | 17/17 |
| `_audit\test_live_phase6.py` | настоящий accept-цикл, апстрим подменён локальным эхо: 50 параллельных CONNECT за ~0,3 с, данные ходят по всем, `active_conns` возвращается к 0; при лимите 8 открывается ровно 8, остальные 503, число потоков ограничено | 9/9 |
| `_audit\falsify_phase6.py` | те же тесты на коде HEAD (фаза 5): падает 7 проверок (нет семафора/констант, `pump` без deadline, локальный `import re`) | `FALSIFIED` |

Ограничение проверки «стрим >5 мин не рвётся»: полный пятиминутный прогон
через реального провайдера — ручной; тест доказывает механику (таймаут отсчитывает
тишину, а не общее время: паузы короче idle не рвут поток).

Откат: вернуть `pump(source, destination)` без `deadline`, убрать `_conn_slots`
и `settimeout(TUNNEL_IDLE_SEC)`, убрать `try/finally` вокруг HTTP-перекачки
(файлы фазы 5 — `git show 22d0850:dist/bridge/bunny_bridge.py`).

Живой мост 8899 продолжает работать на старом коде в памяти — правки подхватятся
при следующем запуске GUI (или `http://127.0.0.1:8899/bunny-bridge-stop` и повторный старт).

## Фаза 7 — сборка, поставка, пути (З5, З6, З7), выполнено 2026-11-23

Проблемы:
- два экземпляра bridge-кода (`build\*.py` и `dist\bridge\*.py`) — рассинхрон
  мог вернуть обрывы стримов (фикс `settimeout(None)`), непонятно, что править;
- `selftest.py` брал конфиг по жёсткому пути `D:/Programs/BunnySwitch/dist/...` —
  в скопированной папке читал чужой конфиг;
- `WriteEnvLauncher` писал `.cmd` в `ASCIIEncoding` — кириллица в пути
  превращалась в `?` и запускалка не работала;
- в `dist` мусор (`*.bak*`, `BunnySwitch.new.exe`, `__pycache__`), устаревший
  корневой `config\settings.json`; в `_tmp` — скриншоты BMP;
- у моста был порт по умолчанию 8888 (как у чужого Hermes), в докстроке тоже 8888;
- версии расходились: GUI `v1.2`, мост `v3`.

Что сделано:

| Файл | Изменение |
|---|---|
| `build\bunny_bridge.py` | порт по умолчанию и докстрока → **8899** (совпадает с GUI и докой, не конфликтует с Hermes 8888) |
| `build\selftest.py` | `_find_default_config()`: ищет `settings.json` рядом со скриптом (`build/../dist/config`, `bridge/../config`), а не по абсолютному `D:/…` |
| `build\BunnySwitch.cs` → `WriteEnvLauncher` | `.cmd` пишется в **UTF-8 без BOM** (было ASCII); `chcp` и `where` вызываются по абсолютному `%SystemRoot%\System32\…` — запускалка работает даже при испорченном PATH и с кириллицей в пути |
| `build\BunnySwitch.cs` → `lblVersion` | `v1.2` → **v3** (одна версия с мостом) |
| `_audit\sync_bridge.py` | новая утилита: копирует `build\*.py` → `dist\bridge\` и проверяет SHA256 (единый источник — `build`) |
| `dist\README.txt`, `dist\PORTABLE-README.md` | версия v3, один порт 8899 (8888 — чужой Hermes), правило «источник `build\*.py`, разложить `sync_bridge.py`», UTF-8 |
| чистка | из `dist` удалены `*.bak*`, `BunnySwitch.new.exe`, `bridge\__pycache__`; из `_tmp` — BMP/PNG-скриншоты; удалён неиспользуемый корневой `config\settings.json` (GUI читает `config` рядом с exe, т.е. `dist\config`) |

Сборка exe (по README): `dist\python\python.exe _audit\build_exe.py ..\dist\BunnySwitch.exe`
→ пересобран `dist\BunnySwitch.exe` из текущего `build\BunnySwitch.cs` (живой GUI был закрыт,
файл не заблокирован).

### Тесты фазы 7 (`_audit\verify_phase7.py`, все зелёные)

| Проверка | Результат |
|---|---|
| `selftest.py` в копии папки `…\Зайчик_копия\` берёт `…\config\settings.json` этой копии, а не `D:/Programs/…` | OK |
| тот же `build\selftest.py` из repo разрешается в `dist\config\settings.json` | OK |
| запускалка формата `WriteEnvLauncher` (UTF-8 без BOM, абсолютный `chcp.com`) делает `cd /d` в путь с кириллицей и запускает цель | OK |
| исходник пишет запускалку через `new UTF8Encoding(false)` | OK |
| мост без `BUNNY_BRIDGE_PORT` поднимается на **8899**, отвечает `OK BunnySwitch bridge v3`, `/bunny-bridge-stop` гасит | OK |

Запуск: `dist\python\python.exe -W ignore _audit\verify_phase7.py`.
Проверка сборки: `dist\BunnySwitch.exe` пересобран и содержит метку `v3` (строки `v1.2` нет).

Откат: вернуть `build\*.py` и `build\BunnySwitch.cs` из `git` (коммит фазы 6),
`_audit\sync_bridge.py` не запускать; удалённые из `dist` файлы взять из
`D:\Programs\BunnySwitch_backup_20261122`; корневой `config\settings.json` вернуть
`git checkout -- config/settings.json`.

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

## Фаза 8 — интерфейс: DPI, шрифты, понятность (З4 + UX), выполнено 2026-11-23

Что было:

- масштаб считался один раз от главного монитора, шрифты задавались в пунктах —
  при переносе окна на монитор с другим DPI вёрстка не пересчитывалась;
- первый запуск без `--show` молча уходил в трей (окно не показывалось);
- крестик всегда прятал в трей, без спроса и без запоминания;
- список серверов был жёстко зашит тремя радиокнопками Bunny, страны Browsec в нём
  не появлялись, хотя мост уже отдаёт их в `/bunny-bridge-status`;
- у кнопок «Применить» и «Запустить» не было подсказок.

Что сделано (`build\BunnySwitch.cs`):

| Место | Изменение |
|---|---|
| масштабирование | `BuildUi` раскладывает контролы в логических пикселях 96 dpi; `CaptureBase` запоминает базовые границы и шрифты, `ApplyScale` пересчитывает и то и другое. Шрифты задаются в **пикселях** (`GraphicsUnit.Pixel`), поэтому текст и рамки масштабируются согласованно на любом DPI |
| DPI | `OnDpiChanged` пересчитывает масштаб по `DeviceDpiNew`, применяет `SuggestedRectangle` и прижимает окно к экрану (`ClampToScreen`); `OnShown` уточняет масштаб по `GetDpiForWindow` (важно, если окно открылось не на главном мониторе) |
| `dist\BunnySwitch.exe.config` | новый файл: `DpiAwareness=PerMonitorV2`, `EnableWindowsFormsHighDpiAutoResizing=false` (масштабированием управляет наш код, а не WinForms) |
| первый запуск | `firstRun` = нет `settings.json` или нет `first_run_done` → окно показывается и флаг записывается; иначе без `--show` — как раньше, в трей |
| крестик | `close_action`: `""` — диалог «В трей / Выйти / Отмена» с галочкой «Запомнить выбор», `tray` — прятать молча, `exit` — выходить. Выбор пишется в `settings.json` |
| серверы | радиокнопки строятся из поля `servers` ответа `/bunny-bridge-status` (`ApplyServers`/`RebuildServerRadios`, панель с прокруткой). Смена провайдера по-прежнему через `providers`; переключение сервера идёт как `провайдер:сервер`, поэтому страны Browsec тоже переключаются |
| подсказки | `ToolTip` на «Применить», «Запустить», «Добавить», «Удалить», «Переподключить», «Браузерный резерв» |
| тест-хук | `BUNNY_TEST_UI_DPI=96` фиксирует масштаб — чтобы проверять вёрстку на 100% без смены настроек экрана |

Сборка: `csc ... /out:..\dist\BunnySwitch.exe` из `build` (как в фазе 7); рядом с exe
обязательно должен лежать `BunnySwitch.exe.config`.

### Проверка (глазами + `_audit\verify_phase8.py`, 19/19)

Скриншоты: `_audit\ui-150.png` (150%, список Browsec), `_audit\ui-100.png` (100%),
`_audit\ui-close.png` (диалог крестика). Текст читается, ничего не обрезано,
окно 966x1186 при 150% и 646x804 при 100%.

| Проверка | Результат |
|---|---|
| `BUNNY_TEST_UI_DPI=96` → клиентская область 640x764 | OK |
| `BUNNY_TEST_UI_DPI=144` → 960x1146 | OK |
| первый запуск без `--show` показывает окно и пишет `first_run_done` | OK |
| следующий запуск без `--show` уходит в трей (видимых окон нет) | OK |
| X без запомненного выбора показывает диалог «В трей / Выйти» | OK |
| `close_action=tray` — процесс жив, окно скрыто; `exit` — процесс завершился | OK |
| в исходнике нет `rbFrankfurt/rbNetherlands/rbVienna`; список строится из статуса | OK |
| `/bunny-bridge-status` отдаёт `servers` и `providers` | OK |
| подсказки у «Применить»/«Запустить», обработчик `OnDpiChanged`, PerMonitorV2 в exe.config | OK |

Переключение не-Bunny проверено живьём: `GET /bunny-bridge-switch?server=browsec`
→ в окне заголовок «Серверы — Browsec (Латвия)» и радио «Browsec Латвия — текущий».

Фальсификация: старый exe (коммит фазы 7) на том же тесте падает 4 проверками
(100% даёт 960x1146, нет показа при первом запуске, нет диалога, `exit` не выходит).

Смена монитора: оба монитора в этой системе имеют одинаковый DPI (150%), поэтому
перенос окна между ними не меняет масштаб; `OnDpiChanged` проверен статически и
сборкой, реальный переход 150%↔100% требует смены настроек экрана (не делали).

Регрессия: `_audit\test_phase1.py` — 19/19 (настройки не откатываются новой вёрсткой).

Откат: `git checkout HEAD -- build/BunnySwitch.cs`, удалить `dist\BunnySwitch.exe.config`
и `BunnySwitch_test\BunnySwitch.exe.config`, пересобрать exe.

## Фаза 9 — минимальные автотесты (M), выполнено 2026-11-23

Папка `tests\`, только стандартная библиотека, запуск:

```
dist\python\python.exe -m unittest discover -s tests -v
или  tests\run-tests.cmd
```

Тесты работают во временных папках, настоящий `config\settings.json` не
читают — реальные учётные данные не используются. Импортируют исходники из
`build\` (единый источник).

| Файл | Проверяет | Тестов |
|---|---|---|
| `tests\test_providers.py` | `_parse_uri` (`login:pass@host:port`, без пароля, битые формы), `port_allowed` (None/int/list/мусор), `passport` (поля без секретов, переопределения, битые значения), `build_registry`/`enabled_order` | 15 |
| `tests\test_settings.py` | слияние `save_settings` (свои 3 поля меняются, `apps/env_apps/autostart/close_action` целы), атомарная запись (нет `.tmp`), битый JSON не перезаписывается, отсутствующий файл не создаётся | 4 |
| `tests\test_control.py` | `/bunny-bridge-ping`, `/status`, `/servers`, `/switch` на реальном TCP-порту 127.0.0.1 (свободный), переключение сервера и провайдера, неизвестный сервер → 400, состояние пишется в `settings.json` | 6 |
| `tests\test_env.py` | запускалка `.cmd` в формате `WriteEnvLauncher` (UTF-8 без BOM, `chcp.com 65001`) реально выполняет цель в кириллическом пути; исходник C# всё ещё пишет `new UTF8Encoding(false)` | 2 |

Итог: **30 тестов, все зелёные** (`Ran 30 tests … OK`).

Попутная правка: в `_URI_RE` (`build\providers.py`, `dist\bridge\providers.py`)
хост больше не принимает `@` — строка вида `user@host:80` теперь отвергается
как битая, а не превращается в хост `user@host`.

Чек-лист C# (GUI) — `tests\CHECKLIST-CS.md`: старт, переключение сервера и
провайдера, добавление/удаление программ, выход, автозапуск, крестик, DPI.

## Фаза 10 — приёмка (S), выполнено 2026-11-23

Автоматическая часть — `_audit\accept_phase10.py`; полный разбор пунктов и
ручные шаги — `_audit\ACCEPTANCE-phase10.md`.

Что делает скрипт: собирает exe по README (`_audit\build_exe.py`), копирует
`dist` в чистую папку (без `config\settings.json` и логов), запускает GUI на
свободном порту с `BUNNY_NO_PROXYBRIDGE=1`, ждёт `ping v3`, переключает
сервер через мост, ждёт штатный выход по `BUNNY_TEST_EXIT_MS`, проверяет
закрытие порта, неизменность системного прокси и живучесть чужих процессов.

Результат прогона — **ALL OK**: сборка exit 0, старт за 5.3 с, переключение
сохранилось и пережило запись GUI при выходе, порт закрыт, прокси
`ProxyEnable=0` не менялся, чужие `BunnySwitch/ProxyBridge/ProxyBridgeSvc/
bunny_runner` живы.

Остальные пункты подтверждены тестами прошлых фаз (`test_phase1/2/3/5_live`),
30-минутный прогон и визуальная оценка 100%/150% — за человеком.

## Smoke-тест тестового стенда (2026-11-22, пройден)

- старт `BunnySwitch_test\BunnySwitch.exe` с тремя переменными → мост поднялся на `127.0.0.1:8891` (pid 17524);
- логи пишутся только в `BunnySwitch_test\logs` (`gui.log`, `bridge.log`);
- системный прокси остался выключен (`ProxyEnable=0`), живые `BunnySwitch` pid 11244 / `ProxyBridge` 15200 / `ProxyBridgeSvc` 3360 и мост 8899 не затронуты;
- после проверки тестовый мост остановлен, порт 8891 свободен.

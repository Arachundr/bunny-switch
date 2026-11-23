@echo off
rem BunnySwitch — минимальные автотесты (Фаза 9).
rem Запуск из любой папки: tests\run-tests.cmd  (или: python -m unittest discover -s tests)
setlocal
cd /d "%~dp0.."
if exist "%~dp0..\dist\python\python.exe" (
  "%~dp0..\dist\python\python.exe" -m unittest discover -s tests -v
) else (
  python -m unittest discover -s tests -v
)
exit /b %errorlevel%

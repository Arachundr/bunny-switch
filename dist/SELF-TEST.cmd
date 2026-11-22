@echo off
chcp 65001 >nul
setlocal
set "R=%~dp0"
if "%BUNNY_BRIDGE_PORT%"=="" (set "PORT=8899") else (set "PORT=%BUNNY_BRIDGE_PORT%")
set FAILS=0
echo ============================================
echo  BunnySwitch SELF-TEST  (port %PORT%)
echo ============================================

call :check_ping
call :check_service
call :check_profile
call :check_ip
call :check_openrouter

echo.
if "%FAILS%"=="0" (echo РЕЗУЛЬТАТ: всё работает) else (echo РЕЗУЛЬТАТ: сбоев %FAILS%, см. dist\logs\gui.log)
echo.
pause
exit /b %FAILS%

:check_ping
echo.
echo [1/5] Мост отвечает...
"%SystemRoot%\System32\curl.exe" -s -m 5 "http://127.0.0.1:%PORT%/bunny-bridge-ping" > "%TEMP%\bs_ping.txt" 2>nul
findstr /c:"OK BunnySwitch bridge" "%TEMP%\bs_ping.txt" >nul
if errorlevel 1 (echo   [FAIL] мост не отвечает на 127.0.0.1:%PORT% & set /a FAILS+=1) else (echo   [OK] & type "%TEMP%\bs_ping.txt")
exit /b 0

:check_service
echo.
echo [2/5] Служба ProxyBridge...
sc query ProxyBridgeSvc | findstr RUNNING >nul
if errorlevel 1 (echo   [FAIL] ProxyBridgeSvc не RUNNING & set /a FAILS+=1) else (echo   [OK] RUNNING)
exit /b 0

:check_profile
echo.
echo [3/5] Профиль ProxyBridge без процессов моста...
if not exist "%APPDATA%\ProxyBridge\profiles\BunnySwitch.pbprofile" (
  echo   [FAIL] профиль не найден & set /a FAILS+=1 & exit /b 0
)
findstr /i /c:"\"ProcessName\":\"python" /c:"\"ProcessName\":\"py.exe" "%APPDATA%\ProxyBridge\profiles\BunnySwitch.pbprofile" >nul
if errorlevel 1 (echo   [OK] python/py в перехвате нет) else (echo   [FAIL] в правилах есть python — будет петля & set /a FAILS+=1)
exit /b 0

:check_ip
echo.
echo [4/5] Внешний IP через мост...
"%SystemRoot%\System32\curl.exe" -s -m 25 -x "http://127.0.0.1:%PORT%" https://api.ipify.org > "%TEMP%\bs_ip.txt" 2>nul
set /p IP=<"%TEMP%\bs_ip.txt"
if "%IP%"=="" (echo   [FAIL] нет ответа через прокси & set /a FAILS+=1) else (echo   [OK] IP: %IP%)
exit /b 0

:check_openrouter
echo.
echo [5/5] OpenRouter через мост...
"%SystemRoot%\System32\curl.exe" -s -o nul -w "  http_code=%%{http_code}\n" -m 25 -x "http://127.0.0.1:%PORT%" https://openrouter.ai/api/v1/models
exit /b 0

@echo off
set BUNNY_NO_PROXYBRIDGE=1
set BUNNY_NO_ELEVATE=1
set BUNNY_BRIDGE_PORT=8891
set BUNNY_TEST_UI_DPI=96
cd /d D:\Programs\BunnySwitch_test
start "" /D D:\Programs\BunnySwitch_test D:\Programs\BunnySwitch_test\BunnySwitch.exe --show

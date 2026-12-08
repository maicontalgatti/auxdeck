@echo off
rem Remove o ESP32 Desktop Companion deste usuario (configuracoes ficam guardadas).
powershell -NoProfile -ExecutionPolicy Bypass -File "%LOCALAPPDATA%\Programs\ESP32DesktopCompanion\uninstall.ps1"
pause

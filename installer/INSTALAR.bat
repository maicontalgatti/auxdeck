@echo off
rem Instala o ESP32 Desktop Companion para este usuario (sem administrador).
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" -Autostart
if errorlevel 1 (
  echo.
  echo Falhou. Veja a mensagem acima.
  pause
  exit /b 1
)
echo.
echo Pronto! Abrindo o programa...
start "" "%LOCALAPPDATA%\Programs\ESP32DesktopCompanion\ESP32DesktopCompanion.exe"
timeout /t 3 >nul

# Instala o ESP32 Desktop Companion para o usuário atual (sem administrador).
#   - copia o programa para %LOCALAPPDATA%\Programs\ESP32DesktopCompanion
#   - cria atalho no Menu Iniciar
#   - opcional: -Autostart  (inicia com o Windows, minimizado)
# Uso: powershell -ExecutionPolicy Bypass -File install.ps1 [-Autostart]
param([switch]$Autostart)
$ErrorActionPreference = 'Stop'

$src = Join-Path $PSScriptRoot 'ESP32DesktopCompanion'
if (-not (Test-Path (Join-Path $src 'ESP32DesktopCompanion.exe'))) {
    throw "Pasta 'ESP32DesktopCompanion' com o executável não encontrada ao lado deste script."
}
$dst = Join-Path $env:LOCALAPPDATA 'Programs\ESP32DesktopCompanion'

Get-Process ESP32DesktopCompanion -ErrorAction SilentlyContinue | Stop-Process -Force
if (Test-Path $dst) { Remove-Item $dst -Recurse -Force }
New-Item -ItemType Directory -Force $dst | Out-Null
Copy-Item (Join-Path $src '*') $dst -Recurse -Force
Copy-Item (Join-Path $PSScriptRoot 'uninstall.ps1') $dst -Force

$exe = Join-Path $dst 'ESP32DesktopCompanion.exe'
$menu = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'
$sh = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $menu 'ESP32 Desktop Companion.lnk'))
$sh.TargetPath = $exe
$sh.WorkingDirectory = $dst
$sh.Save()

if ($Autostart) {
    Set-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' 'ESP32DesktopCompanion' "`"$exe`" --minimized"
}
Write-Host "Instalado em $dst"
Write-Host "Atalho criado no Menu Iniciar: ESP32 Desktop Companion"

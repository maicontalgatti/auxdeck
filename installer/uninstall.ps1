# Remove o ESP32 Desktop Companion do usuário atual.
# Mantém configurações e layouts em %APPDATA%\ESP32DesktopCompanion (use -Purge para apagar).
param([switch]$Purge)
$ErrorActionPreference = 'Continue'
Get-Process ESP32DesktopCompanion -ErrorAction SilentlyContinue | Stop-Process -Force
Remove-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' 'ESP32DesktopCompanion' -ErrorAction SilentlyContinue
Remove-Item (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\ESP32 Desktop Companion.lnk') -ErrorAction SilentlyContinue
Remove-Item (Join-Path ([Environment]::GetFolderPath('Desktop')) 'ESP32 Desktop Companion.lnk') -ErrorAction SilentlyContinue
Remove-Item 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\ESP32DesktopCompanion' -Recurse -ErrorAction SilentlyContinue
$dst = Join-Path $env:LOCALAPPDATA 'Programs\ESP32DesktopCompanion'
if ($Purge) {
    Remove-Item (Join-Path $env:APPDATA 'ESP32DesktopCompanion') -Recurse -Force -ErrorAction SilentlyContinue
    Remove-Item (Join-Path $env:LOCALAPPDATA 'ESP32DesktopCompanion') -Recurse -Force -ErrorAction SilentlyContinue
}
Set-Location $env:TEMP
Remove-Item $dst -Recurse -Force -ErrorAction SilentlyContinue
Write-Host "Desinstalado."

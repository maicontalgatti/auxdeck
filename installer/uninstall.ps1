# Remove o AuxDeck do usuário atual.
# Mantém configurações e layouts em %APPDATA%\AuxDeck (use -Purge para apagar).
param([switch]$Purge)
$ErrorActionPreference = 'Continue'
Get-Process AuxDeck -ErrorAction SilentlyContinue | Stop-Process -Force
Remove-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' 'AuxDeck' -ErrorAction SilentlyContinue
Remove-Item (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\AuxDeck.lnk') -ErrorAction SilentlyContinue
Remove-Item (Join-Path ([Environment]::GetFolderPath('Desktop')) 'AuxDeck.lnk') -ErrorAction SilentlyContinue
Remove-Item 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\AuxDeck' -Recurse -ErrorAction SilentlyContinue
$dst = Join-Path $env:LOCALAPPDATA 'Programs\AuxDeck'
if ($Purge) {
    Remove-Item (Join-Path $env:APPDATA 'AuxDeck') -Recurse -Force -ErrorAction SilentlyContinue
    Remove-Item (Join-Path $env:LOCALAPPDATA 'AuxDeck') -Recurse -Force -ErrorAction SilentlyContinue
}
Set-Location $env:TEMP
Remove-Item $dst -Recurse -Force -ErrorAction SilentlyContinue
Write-Host "Desinstalado."

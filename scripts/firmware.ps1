# Compilação, backup e gravação do firmware.
#
#   scripts\firmware.ps1 build                      # compila (companion e display_test)
#   scripts\firmware.ps1 backup  -Port COM5         # lê a flash inteira (4 MB) -> backups\
#   scripts\firmware.ps1 flash   -Port COM5         # grava o companion (exige backup prévio)
#   scripts\firmware.ps1 flash   -Port COM5 -Env display_test
#   scripts\firmware.ps1 restore -Port COM5 -File backups\xxx.bin   # volta ao firmware anterior
#   scripts\firmware.ps1 monitor -Port COM5         # só para o display_test (o companion usa protocolo binário)
#
# A gravação apaga o firmware atual do ESP32. Por isso 'flash' só prossegue
# se existir um backup desta placa (mesmo MAC) em backups\, a menos que -SkipBackup.
param(
    [Parameter(Mandatory = $true, Position = 0)][ValidateSet('build', 'backup', 'flash', 'restore', 'monitor')][string]$Action,
    [string]$Port,
    [ValidateSet('companion', 'display_test')][string]$Env = 'companion',
    [string]$File,
    [switch]$SkipBackup
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$py = Join-Path $root '.venv\Scripts\python.exe'
$pio = Join-Path $root '.venv\Scripts\pio.exe'
$esptool = Join-Path $env:USERPROFILE '.platformio\packages\tool-esptoolpy\esptool.py'
$backups = Join-Path $root 'backups'
New-Item -ItemType Directory -Force $backups | Out-Null

function Need-Port { if (-not $Port) { throw "Informe a porta USB do ESP32: -Port COMx" } }
function Get-Mac {
    $out = & $py $esptool --port $Port --baud 115200 read_mac 2>&1 | Out-String
    if ($out -match 'MAC:\s*([0-9a-f:]{17})') { return $Matches[1].Replace(':', '') }
    throw "Não foi possível ler o MAC do ESP32 em $Port.`n$out"
}

switch ($Action) {
    'build' {
        Push-Location (Join-Path $root 'firmware')
        & $py (Join-Path $root 'tools\gen_layouts.py')
        & $pio run -e companion -e display_test
        $code = $LASTEXITCODE
        Pop-Location
        exit $code
    }
    'backup' {
        Need-Port
        $mac = Get-Mac
        $f = Join-Path $backups ("esp32_{0}_{1:yyyyMMdd_HHmmss}.bin" -f $mac, (Get-Date))
        # 115200 baud: lento (~6 min), mas confiável nesta placa (o projeto anterior falhou em velocidades maiores)
        & $py $esptool --port $Port --baud 115200 read_flash 0x0 0x400000 $f
        if ($LASTEXITCODE -ne 0) { throw "Backup falhou" }
        $hash = (Get-FileHash $f -Algorithm SHA256).Hash
        "$hash  $(Split-Path $f -Leaf)" | Add-Content (Join-Path $backups 'SHA256SUMS.txt')
        Write-Host "Backup salvo: $f (SHA-256 $hash)"
    }
    'flash' {
        Need-Port
        if (-not $SkipBackup) {
            $mac = Get-Mac
            $existing = Get-ChildItem $backups -Filter "esp32_${mac}_*.bin" -ErrorAction SilentlyContinue |
                Where-Object { $_.Length -eq 4MB }
            if (-not $existing) {
                throw "Nenhum backup completo desta placa ($mac) em backups\. Rode primeiro: scripts\firmware.ps1 backup -Port $Port"
            }
            Write-Host "Backup encontrado: $($existing[-1].Name)"
        }
        Push-Location (Join-Path $root 'firmware')
        & $pio run -e $Env -t upload --upload-port $Port
        $code = $LASTEXITCODE
        Pop-Location
        exit $code
    }
    'restore' {
        Need-Port
        if (-not $File -or -not (Test-Path $File)) { throw "Informe -File com o .bin do backup" }
        & $py $esptool --port $Port --baud 115200 write_flash 0x0 $File
    }
    'monitor' {
        Need-Port
        & $pio device monitor -p $Port -b 115200
    }
}

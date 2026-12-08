# Gera o instalador de arquivo único: dist\ESP32DesktopCompanion-<versão>-Setup.exe
#   1. testes  2. firmware (PlatformIO) + imagem única para o app gravar  3. programa (PyInstaller, pasta)
#   4. payload.zip  5. instalador onefile com o payload dentro
# Uso (na raiz do projeto): powershell -ExecutionPolicy Bypass -File scripts\build_app.ps1 [-SkipTests]
param([switch]$SkipTests)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root
$py = Join-Path $root '.venv\Scripts\python.exe'
$pio = Join-Path $root '.venv\Scripts\pio.exe'
if (-not (Test-Path $py)) { throw "Crie o ambiente: python -m venv .venv; .venv\Scripts\pip install -r requirements-dev.txt" }
$version = ([regex]'#define\s+FW_VERSION\s+"([^"]+)"').Match((Get-Content firmware\include\config.h -Raw)).Groups[1].Value

if (-not $SkipTests) {
    & $py -m pytest -q
    if ($LASTEXITCODE -ne 0) { throw "Testes falharam: build abortado" }
}

Push-Location firmware
& $pio run -e companion
$rc = $LASTEXITCODE
Pop-Location
if ($rc -ne 0) { throw "Compilação do firmware falhou" }
& $py tools\merge_firmware.py
if ($LASTEXITCODE -ne 0) { throw "merge_firmware falhou" }

& $py -m PyInstaller installer\companion.spec --noconfirm --distpath dist --workpath build\pyinstaller
if ($LASTEXITCODE -ne 0) { throw "PyInstaller (programa) falhou" }

$payload = Join-Path $root 'dist\payload.zip'
if (Test-Path $payload) { Remove-Item $payload }
Copy-Item installer\uninstall.ps1 dist\ESP32DesktopCompanion -Force
Compress-Archive -Path dist\ESP32DesktopCompanion\* -DestinationPath $payload -CompressionLevel Optimal

New-Item -ItemType Directory -Force build\setup | Out-Null
$src = [IO.File]::ReadAllText((Join-Path $root 'installer\setup_main.py'))
[IO.File]::WriteAllText((Join-Path $root 'build\setup\setup_main.py'), $src.Replace('VERSION = "0.0.0"', "VERSION = `"$version`""))
& $py -m PyInstaller installer\setup.spec --noconfirm --distpath dist --workpath build\pyinstaller-setup
if ($LASTEXITCODE -ne 0) { throw "PyInstaller (instalador) falhou" }
$setup = Join-Path $root "dist\ESP32DesktopCompanion-$version-Setup.exe"
if (Test-Path $setup) { Remove-Item $setup }
Move-Item dist\ESP32DesktopCompanion-Setup.exe $setup
Remove-Item $payload
Write-Host ("Instalador: {0} ({1:N0} MB)" -f $setup, ((Get-Item $setup).Length / 1MB))

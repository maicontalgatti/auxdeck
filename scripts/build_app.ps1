# Gera o executável (PyInstaller) e o pacote de instalação por usuário (.zip).
# Uso (na raiz do projeto): powershell -ExecutionPolicy Bypass -File scripts\build_app.ps1
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root
$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { throw "Crie o ambiente: python -m venv .venv; .venv\Scripts\pip install -r requirements-dev.txt" }

& $py -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Testes falharam: build abortado" }

& $py -m PyInstaller installer\companion.spec --noconfirm --distpath dist --workpath build\pyinstaller
if ($LASTEXITCODE -ne 0) { throw "PyInstaller falhou" }

$pkg = Join-Path $root 'dist\pacote'
if (Test-Path $pkg) { Remove-Item $pkg -Recurse -Force }
New-Item -ItemType Directory $pkg | Out-Null
Copy-Item dist\ESP32DesktopCompanion $pkg -Recurse
Copy-Item installer\install.ps1, installer\uninstall.ps1, installer\INSTALAR.bat, installer\DESINSTALAR.bat, installer\LEIA-ME.txt $pkg
$zip = Join-Path $root 'dist\ESP32DesktopCompanion-0.5.0-win64.zip'
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path (Join-Path $pkg '*') -DestinationPath $zip
Write-Host "Pacote: $zip"

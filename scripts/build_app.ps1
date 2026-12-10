# Gera o instalador: dist\AuxDeck-<versão>-Setup.exe
#   1. testes  2. firmware (PlatformIO) + imagem única para o app gravar  3. programa (PyInstaller, pasta)
#   4. instalador (Inno Setup 6: installer\auxdeck.iss)
# Uso (na raiz do projeto): powershell -ExecutionPolicy Bypass -File scripts\build_app.ps1 [-SkipTests]
# Requer o Inno Setup 6: winget install JRSoftware.InnoSetup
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

$parts = @($version.Split('.') | ForEach-Object { [int]$_ }) + @(0, 0, 0, 0)
$tuple = '({0}, {1}, {2}, 0)' -f $parts[0], $parts[1], $parts[2]
New-Item -ItemType Directory -Force build | Out-Null
$vi = [IO.File]::ReadAllText((Join-Path $root 'installer\version_info.txt'))
[IO.File]::WriteAllText((Join-Path $root 'build\version_info.txt'), $vi.Replace('{VERSION_TUPLE}', $tuple).Replace('{VERSION}', $version))

& $py -m PyInstaller installer\companion.spec --noconfirm --distpath dist --workpath build\pyinstaller
if ($LASTEXITCODE -ne 0) { throw "PyInstaller (programa) falhou" }

$iscc = @((Get-Command ISCC.exe -ErrorAction SilentlyContinue).Source,
          (Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe'),
          (Join-Path $env:ProgramFiles 'Inno Setup 6\ISCC.exe'),
          (Join-Path $env:LOCALAPPDATA 'Programs\Inno Setup 6\ISCC.exe')) | Where-Object { $_ -and (Test-Path $_) } |
        Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 não encontrado: winget install JRSoftware.InnoSetup" }
$setup = Join-Path $root "dist\AuxDeck-$version-Setup.exe"
if (Test-Path $setup) { Remove-Item $setup }
& $iscc /Q "/DAppVersion=$version" installer\auxdeck.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup falhou" }
Write-Host ("Instalador: {0} ({1:N0} MB)" -f $setup, ((Get-Item $setup).Length / 1MB))

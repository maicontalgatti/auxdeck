# Instala o driver da ponte USB-serial do painel (roda como administrador, aberto pelo app após o UAC).
#   1. Windows Update (driver oficial publicado pela Microsoft para o chip)
#   2. Só CP210x: pacote oficial da Silicon Labs, aceito apenas com catálogo assinado e válido
# Códigos de saída: 0 ok | 3010 ok, reiniciar | 2 nenhum driver encontrado | 5 bloqueado por política | 1 erro
param([Parameter(Mandatory)][string]$InstanceId)
$ErrorActionPreference = 'Stop'
$log = Join-Path $env:TEMP 'esp32companion-driver.log'
function Log($m) { Add-Content $log ("{0:s} {1}" -f (Get-Date), $m) }
Log "início: $InstanceId"

$hw = ($InstanceId -split '\\')[0..1] -join '\'          # USB\VID_10C4&PID_EA60
$vidpid = ($InstanceId -split '\\')[1]                   # VID_10C4&PID_EA60

function Test-Ok {
    $d = Get-PnpDevice -InstanceId $InstanceId -ErrorAction SilentlyContinue
    return ($d -and $d.Status -eq 'OK')
}

try {
    # 1. Windows Update
    try {
        $session = New-Object -ComObject Microsoft.Update.Session
        $searcher = $session.CreateUpdateSearcher()
        $searcher.ServerSelection = 2   # Windows Update
        Log "procurando no Windows Update…"
        $res = $searcher.Search("IsInstalled=0 and Type='Driver'")
        $hits = New-Object -ComObject Microsoft.Update.UpdateColl
        foreach ($u in $res.Updates) {
            if ($u.DriverHardwareID -and $u.DriverHardwareID.ToUpper().Contains($vidpid.ToUpper())) {
                Log "encontrado: $($u.Title)"
                if (-not $u.EulaAccepted) { $u.AcceptEula() }
                [void]$hits.Add($u)
            }
        }
        if ($hits.Count -gt 0) {
            $dl = $session.CreateUpdateDownloader(); $dl.Updates = $hits; [void]$dl.Download()
            $inst = $session.CreateUpdateInstaller(); $inst.Updates = $hits
            $r = $inst.Install()
            Log "Windows Update: resultado $($r.ResultCode) reboot=$($r.RebootRequired)"
            if ($r.ResultCode -eq 2) {
                & pnputil /scan-devices | Out-Null
                if ($r.RebootRequired) { exit 3010 } else { exit 0 }
            }
        } else { Log "nada no Windows Update para $vidpid" }
    } catch { Log "Windows Update falhou: $_" }

    # 2. CP210x: pacote oficial da Silicon Labs
    if ($vidpid -like 'VID_10C4*') {
        $work = Join-Path $env:TEMP ('esp32companion-cp210x-' + [guid]::NewGuid().ToString('N'))
        New-Item -ItemType Directory $work | Out-Null
        $zip = Join-Path $work 'cp210x.zip'
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        $url = 'https://www.silabs.com/documents/public/software/CP210x_Universal_Windows_Driver.zip'
        Log "baixando $url"
        Invoke-WebRequest $url -OutFile $zip -UseBasicParsing
        Expand-Archive $zip $work -Force
        $inf = Get-ChildItem $work -Recurse -Filter silabser.inf | Select-Object -First 1
        $cat = Get-ChildItem $work -Recurse -Filter silabser.cat | Select-Object -First 1
        if (-not $inf -or -not $cat) { Log "pacote sem silabser.inf/.cat"; exit 1 }
        $sig = Get-AuthenticodeSignature $cat.FullName
        Log "assinatura do catálogo: $($sig.Status) $($sig.SignerCertificate.Subject)"
        if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'Microsoft|Silicon Lab') {
            Log "assinatura recusada"; exit 1
        }
        $out = & pnputil /add-driver $inf.FullName /install 2>&1
        Log ($out -join ' | ')
        $code = $LASTEXITCODE
        & pnputil /scan-devices | Out-Null
        Remove-Item $work -Recurse -Force -ErrorAction SilentlyContinue
        if ($code -eq 3010) { exit 3010 }
        if ($code -eq 0 -or (Test-Ok)) { exit 0 }
        if ("$out" -match 'policy|pol[ií]tica') { exit 5 }
        exit 1
    }
    exit 2
} catch {
    Log "erro: $_"
    if ("$_" -match 'policy|pol[ií]tica') { exit 5 }
    exit 1
}

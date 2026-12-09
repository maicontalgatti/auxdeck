"""Verificação do PC: tudo o que o painel precisa, com o estado de cada item e a ação que resolve.

Aberta automaticamente depois do Setup (--check) e no primeiro uso; também em Painel → "Verificar este PC".
A sondagem do Windows (Bluetooth, chip USB do painel, Spotify da Store) é uma chamada só de PowerShell,
somente leitura. Instalar driver é a única ação que pede administrador (UAC) e sempre parte de um clique.
"""

from __future__ import annotations

import json
import logging
import os
import platform
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from ..layout_editor.model import assets_dir

log = logging.getLogger(__name__)
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

OK, WARN, FAIL, INFO = "ok", "warn", "fail", "info"

# pontes USB-serial usadas nos DevKits ESP32 (nó USB no Gerenciador de Dispositivos)
_USB_RE = r"USB\\VID_(10C4&PID_EA60|1A86&PID_(7523|55D4))"

_PROBE = r"""
$o = [ordered]@{}
$o.build = [Environment]::OSVersion.Version.Build
$o.bt = @(Get-PnpDevice -Class Bluetooth -PresentOnly -ErrorAction SilentlyContinue | Where-Object { $_.Status -eq 'OK' }).Count
$o.usb = @(Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | Where-Object { $_.InstanceId -match '%s' } |
  ForEach-Object { [ordered]@{ id = $_.InstanceId; st = "$($_.Status)"; name = "$($_.FriendlyName)" } })
$o.spotify_appx = @(Get-AppxPackage -Name '*Spotify*' -ErrorAction SilentlyContinue).Count
$o | ConvertTo-Json -Compress -Depth 4
""" % _USB_RE


@dataclass
class Probe:
    build: int = 0
    bt_radios: int = 0
    usb: list[dict] = field(default_factory=list)  # [{id, st, name}]
    spotify_appx: bool = False
    spotify_desktop: bool = False
    driver_policy: bool = False  # política da empresa restringe instalação de dispositivos
    games: list = field(default_factory=list)  # [InstalledGame] (bibliotecas Steam)
    scs_plugin: dict = field(default_factory=dict)  # id do jogo SCS -> "ok" | "other" | "missing"


@dataclass
class Check:
    key: str
    title: str
    status: str
    detail: str
    action: str = ""          # rótulo do botão
    action_id: str = ""       # driver | flash | update | autostart | spotify | bt_settings | scs_plugin
    arg: str = ""


def chip_name(instance_id: str) -> str:
    return "CP210x (Silicon Labs)" if "VID_10C4" in instance_id.upper() else "CH340/CH9102 (WCH)"


def _driver_policy() -> bool:
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"SOFTWARE\Policies\Microsoft\Windows\DeviceInstall\Restrictions") as k:
            for name in ("DenyUnspecified", "DenyDeviceIDs", "DenyDeviceClasses", "AllowDeviceIDs"):
                try:
                    if winreg.QueryValueEx(k, name)[0]:
                        return True
                except OSError:
                    pass
    except OSError:
        return False
    return False


def probe() -> Probe:
    p = Probe()
    try:
        m = re.search(r"\d+\.\d+\.(\d+)", platform.version())
        p.build = int(m.group(1)) if m else 0
    except (ValueError, AttributeError):
        pass
    p.spotify_desktop = (Path(os.environ.get("APPDATA", "")) / "Spotify" / "Spotify.exe").exists()
    p.driver_policy = _driver_policy()
    if sys.platform != "win32":
        return p
    probe_games(p)
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _PROBE], capture_output=True,
                           text=True, timeout=25, creationflags=NOWIN)
        data = json.loads((r.stdout or "").strip() or "{}")
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        log.warning("sondagem do Windows falhou: %s", exc)
        return p
    p.build = int(data.get("build") or p.build)
    p.bt_radios = int(data.get("bt") or 0)
    usb = data.get("usb") or []
    p.usb = [usb] if isinstance(usb, dict) else list(usb)
    p.spotify_appx = bool(data.get("spotify_appx"))
    return p


def probe_games(p: Probe) -> None:
    from ..games import installed
    try:
        p.games = installed.find_installed()
        p.scs_plugin = {g.game.id: installed.scs_plugin_state(g.path) for g in p.games
                        if g.game.id in installed.SCS_GAMES}
    except Exception:  # nunca derruba a verificação por causa dos jogos
        log.warning("detecção de jogos falhou", exc_info=True)


def game_checks(pr: Probe) -> list[Check]:
    from ..games.installed import SCS_GAMES
    out = []
    for g in pr.games:
        gd = g.game
        title = f"Jogo: {gd.name}"
        if gd.id in SCS_GAMES:
            st = pr.scs_plugin.get(gd.id, "missing")
            if st == "ok":
                out.append(Check(f"game_{gd.id}", title, OK, "Plugin de telemetria instalado. Ao abrir o jogo o "
                                 "painel de corrida aparece sozinho."))
            elif st == "other":
                out.append(Check(f"game_{gd.id}", title, INFO, "Já existe um scs-telemetry.dll de outra versão na "
                                 "pasta de plugins do jogo. Se o painel não mostrar dados, substitua pelo que acompanha "
                                 "o AuxDeck (com o jogo fechado).", "Substituir plugin", "scs_plugin", str(g.path)))
            else:
                out.append(Check(f"game_{gd.id}", title, WARN, "Falta o plugin de telemetria (o jogo só fornece "
                                 "dados por plugin). O botão copia o plugin open source que acompanha o AuxDeck para "
                                 "a pasta do jogo; feche o jogo antes.", "Instalar plugin", "scs_plugin",
                                 str(g.path)))
        elif gd.setup:
            out.append(Check(f"game_{gd.id}", title, INFO, gd.setup + " Depois disso o painel de corrida aparece "
                             "sozinho com o jogo aberto."))
        else:
            out.append(Check(f"game_{gd.id}", title, OK, "Nada a configurar: o painel de corrida aparece sozinho "
                             "com o jogo aberto."))
    return out


def evaluate(pr: Probe, *, connected: bool, transport: str | None, port: str | None, device_fw: str | None,
             bundled_fw: str | None, media_error: str | None, autostart_on: bool,
             esp_ports: list[str], waited_s: float = 999.0) -> list[Check]:
    """Transforma a sondagem + estado do app na lista de itens (sem efeitos colaterais: testável)."""
    out: list[Check] = []
    if pr.build >= 17763:
        out.append(Check("windows", "Windows", OK, f"Windows compatível (build {pr.build})."))
    elif pr.build:
        out.append(Check("windows", "Windows", FAIL, f"Build {pr.build}: é preciso Windows 10 1809 ou mais novo."))

    if media_error:
        out.append(Check("media", "Leitura de música do Windows", FAIL,
                         f"Indisponível: {media_error}. Atualize o Windows e reinicie o programa."))
    else:
        out.append(Check("media", "Leitura de música do Windows", OK, "Ativa (Spotify e outros players)."))

    if pr.spotify_desktop or pr.spotify_appx:
        out.append(Check("spotify", "Spotify", OK, "Instalado. A música aparece no painel enquanto toca."))
    else:
        out.append(Check("spotify", "Spotify", WARN, "Não encontrado neste PC. Instale pelo site ou pela Microsoft "
                         "Store (o resto do painel funciona sem ele).", "Abrir Microsoft Store", "spotify"))

    # painel / USB
    broken = [d for d in pr.usb if d.get("st", "").upper() != "OK"]
    if connected:
        via = "USB" if transport == "usb" else "Bluetooth"
        out.append(Check("panel", "Painel", OK, f"Conectado por {via} ({port})."))
    elif broken:
        chip = chip_name(broken[0].get("id", ""))
        if pr.driver_policy:
            out.append(Check("panel", "Painel — driver USB", FAIL,
                             f"O chip {chip} está plugado sem driver, e uma política da empresa restringe a "
                             "instalação de dispositivos neste PC. O programa não contorna isso: peça ao TI ou use o "
                             "Bluetooth."))
        else:
            out.append(Check("panel", "Painel — driver USB", FAIL,
                             f"O chip {chip} está plugado, mas falta o driver. Com internet o Windows Update costuma "
                             "instalar sozinho em 1–2 min; o botão instala agora (pede administrador uma vez).",
                             "Instalar driver", "driver", broken[0].get("id", "")))
    elif esp_ports and waited_s < 20:  # o app ainda está tentando: não sugerir gravar (apagaria o ESP32)
        out.append(Check("panel", "Painel", INFO, f"Porta {esp_ports[0]} encontrada, conectando…"))
    elif esp_ports:
        out.append(Check("panel", "Painel", WARN,
                         f"Porta {esp_ports[0]} encontrada, mas o painel não respondeu. Se ele é novo ou tem outro "
                         "firmware, grave o firmware (apaga o que estiver no ESP32).", "Gravar firmware…", "flash",
                         esp_ports[0]))
    else:
        out.append(Check("panel", "Painel", WARN, "Nenhum painel encontrado. Plugue no USB com cabo de DADOS, direto "
                         "no PC (sem hub). Esta lista atualiza sozinha."))

    if connected and device_fw and bundled_fw:
        from .flasher import update_available
        if update_available(device_fw):
            out.append(Check("firmware", "Firmware do painel", WARN,
                             f"Painel com {device_fw}; este programa traz {bundled_fw}. Atualizar mantém telas e "
                             "pareamentos.", "Atualizar", "update"))
        else:
            out.append(Check("firmware", "Firmware do painel", OK, f"Em dia ({device_fw})."))

    if pr.bt_radios:
        out.append(Check("bluetooth", "Bluetooth (opcional)", OK, "Adaptador ativo: dá para usar sem fio "
                         "(parear em Configurações → Bluetooth, confirmando com o botão BOOT)."))
    else:
        out.append(Check("bluetooth", "Bluetooth (opcional)", INFO, "Sem adaptador Bluetooth ativo: use o USB."))

    out += game_checks(pr)

    out.append(Check("autostart", "Iniciar com o Windows", OK if autostart_on else INFO,
                     "Ligado (fica perto do relógio)." if autostart_on else "Desligado.",
                     "" if autostart_on else "Ligar", "" if autostart_on else "autostart"))
    return out


def summary(checks: list[Check]) -> tuple[str, str]:
    bad = [c for c in checks if c.status == FAIL]
    warn = [c for c in checks if c.status == WARN]
    if bad:
        return FAIL, f"{len(bad)} item(ns) impedem o uso — veja abaixo."
    if warn:
        return WARN, f"Quase lá: {len(warn)} item(ns) pedem atenção."
    panel = next((c for c in checks if c.key == "panel"), None)
    if panel and panel.status != OK:
        return INFO, "Tudo certo no PC — aguardando o painel conectar…"
    return OK, "Tudo pronto neste PC. ✅"


# --- instalar driver (administrador) ------------------------------------------------------------
def driver_script() -> Path:
    return assets_dir() / "scripts" / "install_driver.ps1"


def install_driver(instance_id: str) -> tuple[bool, str]:
    """Abre o UAC e roda install_driver.ps1 (Windows Update; para CP210x, pacote oficial assinado)."""
    script = driver_script()
    if not script.exists():
        return False, "script de instalação do driver ausente neste pacote"
    inner = f"-NoProfile -ExecutionPolicy Bypass -File \"{script}\" -InstanceId \"{instance_id}\""
    cmd = (f"try {{ $p = Start-Process powershell -Verb RunAs -PassThru -Wait -WindowStyle Hidden "
           f"-ArgumentList '{inner}'; exit $p.ExitCode }} catch {{ exit 1223 }}")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True,
                           text=True, timeout=900, creationflags=NOWIN)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, str(exc)
    code = r.returncode
    log.info("instalação de driver terminou com código %s", code)
    return {0: (True, "Driver instalado. Desplugue e plugue o painel."),
            3010: (True, "Driver instalado. Reinicie o PC se o painel não aparecer."),
            1223: (False, "Cancelado (o Windows pediu permissão de administrador e ela não foi dada)."),
            2: (False, "Nenhum driver encontrado no Windows Update para este chip. Use o botão de download do "
                       "fabricante ou o Bluetooth."),
            5: (False, "Bloqueado por política do Windows/empresa — o programa não contorna isso.")}.get(
        code, (False, f"A instalação falhou (código {code}). Veja %TEMP%\\auxdeck-driver.log."))

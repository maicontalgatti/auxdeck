"""Jogos suportados instalados neste PC (bibliotecas Steam) e o que cada um precisa para mandar telemetria.

Só lê arquivos (registro do Steam, libraryfolders.vdf, appmanifest_*.acf). A única escrita é
`install_scs_plugin`, que copia a DLL do plugin de telemetria para a pasta do ETS2/ATS, sempre a partir
de um clique do usuário.
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


@dataclass(frozen=True)
class GameDef:
    id: str
    name: str
    steam_appid: int
    setup: str           # o que o usuário faz no jogo (vazio = nada)


GAMES = [
    GameDef("ac", "Assetto Corsa", 244210, ""),
    GameDef("ams2", "Automobilista 2", 1066890,
            "No jogo: Opções → Sistema → Memória compartilhada = 'Project CARS 2' (uma vez)."),
    GameDef("lmu", "Le Mans Ultimate", 2399420,
            "No jogo: Configurações → Jogabilidade → 'Enable Plugins' = ON (uma vez)."),
    GameDef("ets2", "Euro Truck Simulator 2", 227300, ""),
    GameDef("ats", "American Truck Simulator", 270880, ""),
]
SCS_GAMES = {"ets2", "ats"}

# plugin de telemetria SCS (RenCloud/scs-sdk-plugin V.1.12.1, MIT) que acompanha o AuxDeck
SCS_DLL = "scs-telemetry.dll"
SCS_DLL_SHA256 = "1d03dbc7a975e72203c60a7b9998021ceb8800b836bf28a131279979ad386cd4"


@dataclass
class InstalledGame:
    game: GameDef
    path: Path


# --- Steam ------------------------------------------------------------------------------------
def steam_root() -> Path | None:
    if sys.platform != "win32":
        return None
    import winreg

    for hive, key, value in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                             (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
                             (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath")):
        try:
            with winreg.OpenKey(hive, key) as k:
                p = Path(winreg.QueryValueEx(k, value)[0])
            if p.is_dir():
                return p
        except OSError:
            continue
    return None


def _vdf_values(text: str, key: str) -> list[str]:
    """Valores de `"key"  "valor"` num arquivo VDF/ACF do Steam (com as barras escapadas desfeitas)."""
    return [m.replace("\\\\", "\\") for m in re.findall(r'"%s"\s+"((?:[^"\\]|\\.)*)"' % re.escape(key), text,
                                                         flags=re.IGNORECASE)]


def steam_libraries(root: Path | None = None) -> list[Path]:
    root = root or steam_root()
    if root is None:
        return []
    libs = [root]
    vdf = root / "steamapps" / "libraryfolders.vdf"
    try:
        libs += [Path(p) for p in _vdf_values(vdf.read_text(encoding="utf-8", errors="replace"), "path")]
    except OSError:
        pass
    out, seen = [], set()
    for p in libs:
        k = os.path.normcase(str(p))
        if k not in seen and (p / "steamapps").is_dir():
            seen.add(k)
            out.append(p)
    return out


def find_installed(libraries: list[Path] | None = None) -> list[InstalledGame]:
    libs = steam_libraries() if libraries is None else libraries
    found = []
    for g in GAMES:
        for lib in libs:
            acf = lib / "steamapps" / f"appmanifest_{g.steam_appid}.acf"
            try:
                names = _vdf_values(acf.read_text(encoding="utf-8", errors="replace"), "installdir")
            except OSError:
                continue
            if names and (lib / "steamapps" / "common" / names[0]).is_dir():
                found.append(InstalledGame(g, lib / "steamapps" / "common" / names[0]))
                break
    return found


# --- plugin SCS (ETS2 / ATS) ------------------------------------------------------------------
def bundled_scs_dll() -> Path:
    from ..layout_editor.model import assets_dir
    return assets_dir() / "plugins" / "scs-telemetry" / SCS_DLL


def scs_plugin_path(game_dir: Path) -> Path:
    return game_dir / "bin" / "win_x64" / "plugins" / SCS_DLL


def _sha256(p: Path) -> str | None:
    try:
        return hashlib.sha256(p.read_bytes()).hexdigest()
    except OSError:
        return None


def scs_plugin_state(game_dir: Path) -> str:
    """"ok" (a nossa versão), "other" (outra versão do mesmo plugin) ou "missing"."""
    p = scs_plugin_path(game_dir)
    if not p.exists():
        return "missing"
    return "ok" if _sha256(p) == SCS_DLL_SHA256 else "other"


def install_scs_plugin(game_dir: Path) -> tuple[bool, str]:
    """Copia a DLL que acompanha o AuxDeck para <jogo>\\bin\\win_x64\\plugins (pede administrador só se a pasta
    do jogo não aceitar escrita do usuário). O jogo precisa ser reiniciado."""
    src = bundled_scs_dll()
    if _sha256(src) != SCS_DLL_SHA256:
        return False, "O plugin que acompanha o programa está ausente ou alterado; reinstale o AuxDeck."
    if not (game_dir / "bin" / "win_x64").is_dir():
        return False, f"Pasta do jogo não reconhecida: {game_dir}"
    dst = scs_plugin_path(game_dir)
    try:
        dst.parent.mkdir(exist_ok=True)
        shutil.copyfile(src, dst)
    except PermissionError:
        ok = _copy_elevated(src, dst)
        if not ok:
            return False, "Cancelado: a pasta do jogo exige permissão de administrador e ela não foi dada."
    except OSError as exc:
        if getattr(exc, "winerror", None) == 32:  # arquivo em uso
            return False, "Feche o jogo e tente de novo (o plugin está em uso)."
        return False, f"Não foi possível copiar o plugin: {exc}"
    if scs_plugin_state(game_dir) != "ok":
        return False, "A cópia do plugin não confere; tente de novo com o jogo fechado."
    log.info("plugin SCS instalado em %s", dst)
    return True, ("Plugin instalado. Abra (ou reinicie) o jogo; na primeira vez ele avisa que o SDK de telemetria "
                  "está ativo: clique OK.")


def _copy_elevated(src: Path, dst: Path) -> bool:
    import base64

    def q(p: Path) -> str:  # literal PowerShell entre aspas simples
        return "'" + str(p).replace("'", "''") + "'"

    inner = (f"$ErrorActionPreference='Stop'; New-Item -ItemType Directory -Force -Path {q(dst.parent)} | Out-Null; "
             f"Copy-Item -Force -LiteralPath {q(src)} -Destination {q(dst)}")
    enc = base64.b64encode(inner.encode("utf-16-le")).decode("ascii")
    cmd = ("try { $p = Start-Process powershell -Verb RunAs -PassThru -Wait -WindowStyle Hidden "
           f"-ArgumentList '-NoProfile -EncodedCommand {enc}'; exit $p.ExitCode }} catch {{ exit 1223 }}")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True,
                           text=True, timeout=120, creationflags=NOWIN)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0 and dst.exists()

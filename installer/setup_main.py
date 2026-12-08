"""Instalador de arquivo único (AuxDeck-<versão>-Setup.exe).

Só biblioteca padrão: o programa completo vai dentro (payload.zip) e é extraído para
%LOCALAPPDATA%\\Programs\\AuxDeck — por usuário, sem administrador. Também serve para atualizar
(configurações e layouts em %APPDATA% são mantidos). Aparece em Configurações > Aplicativos para desinstalar.

Opções: /S (silencioso, sem perguntas)  /NOAUTOSTART (não iniciar com o Windows)
"""

from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import time
import winreg
import zipfile
from pathlib import Path

APP = "AuxDeck"
EXE = "AuxDeck.exe"
KEY = "AuxDeck"
VERSION = "0.0.0"  # substituído pelo build (scripts/build_app.ps1)
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

MB_OK, MB_YESNO, MB_ICONINFO, MB_ICONERR, MB_ICONQ, IDYES = 0x0, 0x4, 0x40, 0x10, 0x20, 6


def box(text: str, flags: int = MB_OK | MB_ICONINFO) -> int:
    return ctypes.windll.user32.MessageBoxW(None, text, f"{APP} {VERSION}", flags | 0x00010000)  # MB_SETFOREGROUND


def payload() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
    return base / "payload.zip"


def shortcut(lnk: Path, target: Path) -> None:
    ps = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{lnk}');$s.TargetPath='{target}';"
          f"$s.WorkingDirectory='{target.parent}';$s.IconLocation='{target},0';$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], creationflags=NOWIN,
                   capture_output=True, timeout=60)


LEGACY_KEY, LEGACY_APP = "ESP32DesktopCompanion", "ESP32 Desktop Companion"  # nome até a 0.7.x
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def remove_legacy() -> None:
    """Remove a instalação com o nome antigo (programa, atalhos, registro). Configurações ficam: o app migra."""
    subprocess.run(["taskkill", "/F", "/IM", LEGACY_KEY + ".exe"], creationflags=NOWIN, capture_output=True)
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, LEGACY_KEY)
    except OSError:
        pass
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall" + "\\" +
                         LEGACY_KEY)
    except OSError:
        pass
    for lnk in (Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / f"{LEGACY_APP}.lnk",
                Path(os.environ.get("USERPROFILE", "")) / "Desktop" / f"{LEGACY_APP}.lnk"):
        try:
            lnk.unlink()
        except OSError:
            pass
    time.sleep(0.5)
    shutil.rmtree(Path(os.environ["LOCALAPPDATA"]) / "Programs" / LEGACY_KEY, ignore_errors=True)


def install(silent: bool, autostart: bool) -> Path:
    dst = Path(os.environ["LOCALAPPDATA"]) / "Programs" / KEY
    remove_legacy()
    subprocess.run(["taskkill", "/F", "/IM", EXE], creationflags=NOWIN, capture_output=True)
    time.sleep(1.0)
    for _ in range(10):  # o Windows pode demorar a soltar os arquivos do programa que acabou de fechar
        try:
            if dst.exists():
                shutil.rmtree(dst)
            break
        except OSError:
            time.sleep(0.5)
    dst.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(payload()) as z:
        z.extractall(dst)
    exe = dst / EXE
    if not exe.exists():
        raise RuntimeError("pacote incompleto (executável não encontrado)")

    menu = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    shortcut(menu / f"{APP}.lnk", exe)
    desktop = Path(os.environ.get("USERPROFILE", "")) / "Desktop"
    if desktop.exists():
        shortcut(desktop / f"{APP}.lnk", exe)

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as k:
        if autostart:
            winreg.SetValueEx(k, KEY, 0, winreg.REG_SZ, f'"{exe}" --minimized')
    size_kb = sum(f.stat().st_size for f in dst.rglob("*") if f.is_file()) // 1024
    uninstall = (f'powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File '
                 f'"{dst / "uninstall.ps1"}"')
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                          rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{KEY}") as k:
        for name, val in (("DisplayName", APP), ("DisplayVersion", VERSION), ("Publisher", APP),
                          ("InstallLocation", str(dst)), ("DisplayIcon", str(exe)), ("UninstallString", uninstall)):
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, val)
        for name, val in (("NoModify", 1), ("NoRepair", 1), ("EstimatedSize", size_kb)):
            winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, val)
    return exe


def main() -> int:
    args = {a.upper() for a in sys.argv[1:]}
    silent = "/S" in args
    autostart = "/NOAUTOSTART" not in args
    if not silent and box(
            f"Instalar o {APP} {VERSION} neste computador?\n\n"
            "• Só para este usuário, sem administrador.\n"
            "• Atalhos no Menu Iniciar e na Área de Trabalho.\n"
            "• Inicia junto com o Windows (dá para desligar no programa).\n"
            "• Se já estiver instalado, atualiza mantendo suas configurações e telas.\n\n"
            "Depois é só ligar o painel no USB.", MB_YESNO | MB_ICONQ) != IDYES:
        return 1
    try:
        exe = install(silent, autostart)
    except Exception as exc:  # noqa: BLE001
        if not silent:
            box(f"Não foi possível instalar:\n\n{exc}", MB_OK | MB_ICONERR)
        return 2
    if not silent:
        box("Instalado!\n\nAgora o programa abre a tela \"Verificar este PC\": ligue o painel no USB (cabo de "
            "dados, direto no PC) e acompanhe. Cada item com problema tem o botão que resolve.")
    subprocess.Popen([str(exe)] + ([] if silent else ["--check"]), cwd=str(exe.parent), close_fds=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Pastas do usuário (sem privilégios administrativos)."""

from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "AuxDeck"


def config_dir() -> Path:
    base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    p = base / APP_NAME
    p.mkdir(parents=True, exist_ok=True)
    return p


def log_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    p = base / APP_NAME / "logs"
    p.mkdir(parents=True, exist_ok=True)
    return p


def layouts_dir() -> Path:
    p = config_dir() / "layouts"
    p.mkdir(parents=True, exist_ok=True)
    return p


LEGACY_NAME = "ESP32DesktopCompanion"  # nome até a 0.7.x
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def migrate_legacy() -> bool:
    """Traz configurações, telas e modelos da pasta antiga (ESP32DesktopCompanion) e troca o autostart antigo.

    Só copia se a pasta nova ainda não tem settings.json; a antiga é mantida (dá para voltar de versão).
    """
    import shutil

    base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    old, new = base / LEGACY_NAME, base / APP_NAME
    moved = False
    if old.is_dir() and not (new / "settings.json").exists():
        shutil.copytree(old, new, dirs_exist_ok=True, ignore=shutil.ignore_patterns("app.lock"))
        moved = True
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
            winreg.QueryValueEx(k, LEGACY_NAME)
            winreg.DeleteValue(k, LEGACY_NAME)
        from . import autostart

        autostart.set_enabled(True)
    except (OSError, ImportError):
        pass
    return moved

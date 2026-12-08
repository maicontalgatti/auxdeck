"""Pastas do usuário (sem privilégios administrativos)."""

from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "ESP32DesktopCompanion"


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

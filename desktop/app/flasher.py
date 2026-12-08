"""Gravar/atualizar o firmware do painel pelo próprio app (sem Python, PlatformIO ou drivers extras).

O pacote leva uma imagem única (`assets/firmware/companion.bin`, gerada por tools/merge_firmware.py:
bootloader + tabela de partições + boot_app0 + aplicativo, a partir de 0x1000) e o esptool.

- Atualização (o painel já roda o companion): grava só a imagem; layouts e pareamentos são mantidos.
- Instalação nova (outro firmware ou ESP32 vazio): apaga a flash inteira antes — o firmware anterior se perde.
"""

from __future__ import annotations

import io
import json
import logging
import re
import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Callable

from ..layout_editor.model import assets_dir

log = logging.getLogger(__name__)

IMAGE_OFFSET = 0x1000
BAUD = 460800
DRIVER_URL = "https://www.silabs.com/developer-tools/usb-to-uart-bridge-vcp-drivers"
CH340_URL = "https://www.wch-ic.com/downloads/CH341SER_EXE.html"


def firmware_dir() -> Path:
    return assets_dir() / "firmware"


def bundled_firmware() -> tuple[Path, str] | None:
    """(imagem, versão) do firmware que acompanha o app, ou None."""
    d = firmware_dir()
    img, meta = d / "companion.bin", d / "firmware.json"
    if not img.exists() or not meta.exists():
        return None
    try:
        return img, str(json.loads(meta.read_text(encoding="utf-8"))["fw"])
    except (OSError, ValueError, KeyError):
        return None


def version_tuple(v: str | None) -> tuple[int, ...]:
    nums = re.findall(r"\d+", v or "")
    return tuple(int(n) for n in nums[:3]) if nums else (0,)


def update_available(device_fw: str | None) -> bool:
    b = bundled_firmware()
    return bool(b and device_fw and device_fw != "emu" and version_tuple(device_fw) < version_tuple(b[1]))


class _Progress(io.TextIOBase):
    """Recebe a saída do esptool e repassa linhas e porcentagens."""

    def __init__(self, on_line: Callable[[str], None], on_pct: Callable[[int], None]):
        self._buf = ""
        self._busy = False
        self._on_line, self._on_pct = on_line, on_pct

    def write(self, s: str) -> int:
        if self._busy:  # um callback que imprime não pode voltar para cá
            return len(s)
        self._busy = True
        try:
            self._feed(s)
        finally:
            self._busy = False
        return len(s)

    def _feed(self, s: str) -> None:
        self._buf += s
        while True:
            parts = re.split(r"[\r\n]", self._buf, maxsplit=1)
            if len(parts) < 2:
                break
            line, self._buf = parts
            line = line.strip()
            if not line:
                continue
            m = re.search(r"\((\d+) ?%\)", line)
            if m:
                self._on_pct(int(m.group(1)))
            else:
                self._on_line(line)

    def flush(self) -> None:
        pass


def _esptool(args: list[str], on_line, on_pct) -> None:
    import esptool

    out = _Progress(on_line, on_pct)
    log.info("esptool %s", " ".join(args))
    with redirect_stdout(out), redirect_stderr(out):
        try:
            esptool.main(args)
        except SystemExit as exc:  # esptool encerra com sys.exit em alguns erros
            if exc.code not in (0, None):
                raise RuntimeError(f"esptool terminou com código {exc.code}") from None


def flash(port: str, full_install: bool, on_line: Callable[[str], None] = lambda s: None,
          on_pct: Callable[[int], None] = lambda p: None) -> str:
    """Grava o firmware embutido em `port`. Retorna a versão gravada. Levanta RuntimeError em falha."""
    b = bundled_firmware()
    if not b:
        raise RuntimeError("este pacote não contém o firmware")
    img, version = b
    base = ["--chip", "esp32", "--port", port, "--baud", str(BAUD), "--before", "default_reset"]
    try:
        if full_install:
            on_line("Apagando a flash do ESP32…")
            _esptool(base + ["--after", "no_reset", "erase_flash"], on_line, on_pct)
        on_line(f"Gravando firmware {version}…")
        _esptool(base + ["--after", "hard_reset", "write_flash", "-z", hex(IMAGE_OFFSET), str(img)], on_line, on_pct)
    except Exception as exc:  # noqa: BLE001 — esptool levanta vários tipos (FatalError, SerialException…)
        msg = str(exc) or exc.__class__.__name__
        if "could not open port" in msg.lower() or "access is denied" in msg.lower() or "acesso negado" in msg.lower():
            msg = f"a porta {port} está ocupada (feche outros programas que usam o ESP32)"
        elif "failed to connect" in msg.lower():
            msg = ("o ESP32 não respondeu. Segure o botão BOOT, clique em Gravar de novo e solte o BOOT quando "
                   "aparecer 'Conectando…'")
        raise RuntimeError(msg) from None
    on_pct(100)
    return version


def usb_driver_problem() -> str | None:
    """Ponte USB-serial do ESP32 plugada mas sem driver (⚠ no Gerenciador de Dispositivos)? Retorna o chip."""
    if sys.platform != "win32":
        return None
    cmd = ("Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -match 'VID_10C4&PID_EA60|VID_1A86' -and "
           "$_.Status -ne 'OK' } | Select-Object -First 1 -ExpandProperty InstanceId")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True,
                           text=True, timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return None
    iid = (r.stdout or "").strip().upper()
    if not iid:
        return None
    return "CP210x" if "VID_10C4" in iid else "CH340/CH9102"

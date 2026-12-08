"""Junta bootloader + partições + boot_app0 + firmware numa imagem única para o app gravar.

Uso (depois de `scripts\\firmware.ps1 build`):  python tools/merge_firmware.py
Saída: assets/firmware/companion.bin (gravar em 0x1000) e assets/firmware/firmware.json ({"fw": "x.y.z"}).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "firmware" / ".pio" / "build" / "companion"
BOOT_APP0 = Path.home() / ".platformio" / "packages" / "framework-arduinoespressif32" / "tools" / "partitions" / \
    "boot_app0.bin"
OUT = ROOT / "assets" / "firmware"


def main() -> int:
    import esptool

    parts = [("0x1000", BUILD / "bootloader.bin"), ("0x8000", BUILD / "partitions.bin"), ("0xe000", BOOT_APP0),
             ("0x10000", BUILD / "firmware.bin")]
    missing = [str(p) for _o, p in parts if not p.exists()]
    if missing:
        print("faltando (compile o firmware antes):", *missing, sep="\n  ")
        return 1
    m = re.search(r'#define\s+FW_VERSION\s+"([^"]+)"', (ROOT / "firmware" / "include" / "config.h").read_text())
    version = m.group(1)
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / "companion.bin"
    args = ["--chip", "esp32", "merge_bin", "-o", str(out), "--flash_mode", "dio", "--flash_freq", "40m",
            "--flash_size", "4MB", "--target-offset", "0x1000"]
    for off, p in parts:
        args += [off, str(p)]
    esptool.main(args)
    (OUT / "firmware.json").write_text(json.dumps({"fw": version}) + "\n", encoding="utf-8")
    print(f"{out} ({out.stat().st_size / 1024:.0f} KB) — firmware {version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

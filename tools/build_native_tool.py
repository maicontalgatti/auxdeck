"""Compila firmware/test/native/native_tool.cpp para o PC (zig c++).

Uso: python tools/build_native_tool.py  -> build/native_tool(.exe)
Requer: pip install ziglang ; ArduinoJson baixado pelo PlatformIO (pio pkg install).
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FW = ROOT / "firmware"
OUT = ROOT / "build" / ("native_tool.exe" if sys.platform == "win32" else "native_tool")


def arduinojson_include() -> Path | None:
    for env in ("companion", "display_test"):
        p = FW / ".pio" / "libdeps" / env / "ArduinoJson" / "src"
        if p.exists():
            return p
    return None


def build() -> Path:
    inc = arduinojson_include()
    if inc is None:
        raise RuntimeError("ArduinoJson não encontrado: rode 'pio pkg install -e companion' em firmware/")
    OUT.parent.mkdir(exist_ok=True)
    srcs = [FW / "test" / "native" / "native_tool.cpp", FW / "src" / "protocol" / "codec.cpp",
            FW / "src" / "screens" / "datastore.cpp", FW / "src" / "screens" / "layout_model.cpp"]
    cmd = [sys.executable, "-m", "ziglang", "c++", "-std=c++17", "-O1", "-Wall",
           f"-I{FW / 'include'}", f"-I{FW / 'src'}", f"-I{inc}", "-o", str(OUT)] + [str(s) for s in srcs]
    subprocess.run(cmd, check=True)
    return OUT


if __name__ == "__main__":
    print(build())

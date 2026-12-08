"""Embute os layouts padrão (assets/layouts/*.json) no firmware.

Uso:  python tools/gen_layouts.py   (valida com a mesma regra do ESP32)
Saída: firmware/src/screens/default_layouts.h
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from desktop.layout_editor.model import SCREENS, load_default_layouts, minify  # noqa: E402

OUT = ROOT / "firmware" / "src" / "screens" / "default_layouts.h"


def render() -> str:
    layouts = load_default_layouts()
    lines = ["// Gerado por tools/gen_layouts.py a partir de assets/layouts — não editar.",
             "#pragma once", "", "static const char* const kDefaultLayouts[] = {"]
    for name in SCREENS:
        js = minify(layouts[name])
        lines.append(f'  /* {name} */ R"LAYOUT({js})LAYOUT",')
    lines.append("};")
    return "\n".join(lines) + "\n"


def main() -> int:
    text = render()
    if "--check" in sys.argv:
        ok = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print("default_layouts.h em dia" if ok else "default_layouts.h DESATUALIZADO")
        return 0 if ok else 1
    OUT.write_text(text, encoding="utf-8")
    print(f"gerado {OUT.relative_to(ROOT)} ({len(SCREENS)} telas)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

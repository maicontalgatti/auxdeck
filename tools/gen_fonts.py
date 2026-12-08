"""Gera as fontes suavizadas (formato VLW) do firmware a partir de assets/fonts.

Uso:  python tools/gen_fonts.py
Saída: firmware/src/display/fonts_data.cpp (arrays na flash) e fonts_data.h

Formato VLW (o mesmo do Processing / TFT_eSPI / LovyanGFX), big-endian:
  cabeçalho: gCount, versão(11), yAdvance, 0, ascent, descent       (6 x int32)
  por glifo: unicode, altura, largura, xAdvance, dY, dX, 0             (7 x int32)
  bitmaps:   largura*altura bytes de alfa (0..255) por glifo, na mesma ordem
Os glifos ficam ordenados por código (o LovyanGFX faz busca binária).
"""

from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

from PIL import ImageFont

ROOT = Path(__file__).resolve().parents[1]
FONT_DIR = ROOT / "assets" / "fonts"
OUT_DIR = ROOT / "firmware" / "src" / "display"


def load_spec() -> dict:
    return json.loads((FONT_DIR / "fonts.json").read_text(encoding="utf-8"))


def charset(spec: dict, name: str) -> list[int]:
    if name == "text":
        codes = list(range(0x20, 0x7F)) + list(range(0xA0, 0x100))
        codes += [ord(c) for c in spec["extras"]]
    else:
        codes = [ord(c) for c in spec["charsets"][name]]
    return sorted(set(codes))


def make_font(spec: dict, idx: str) -> ImageFont.FreeTypeFont:
    f = spec["fonts"][idx]
    font = ImageFont.truetype(str(FONT_DIR / spec["file"]), f["size"])
    try:
        font.set_variation_by_axes([f["weight"]])
    except OSError:
        pass  # fonte estática: ignora o peso
    return font


def build_vlw(font: ImageFont.FreeTypeFont, codes: list[int]) -> bytes:
    ascent, descent = font.getmetrics()
    headers = bytearray()
    bitmaps = bytearray()
    count = 0
    for cp in codes:
        ch = chr(cp)
        if cp != 0x20 and font.getmask(ch).getbbox() is None and cp != 0xA0:
            continue  # glifo inexistente na fonte
        mask, (ox, oy) = font.getmask2(ch, mode="L")
        w, h = mask.size
        adv = int(round(font.getlength(ch)))
        if w > 255 or adv > 255:
            raise ValueError(f"glifo U+{cp:04X} largo demais para VLW ({w}px)")
        if w == 0 or h == 0:
            w = h = 0
            data = b""
        else:
            data = bytes(mask)
        dy = ascent - oy          # topo do glifo acima da linha de base
        headers += struct.pack(">7i", cp, h, w, adv, dy, ox, 0)
        bitmaps += data
        count += 1
    head = struct.pack(">6i", count, 11, ascent + descent, 0, ascent, descent)
    return head + bytes(headers) + bytes(bitmaps)


def main() -> int:
    spec = load_spec()
    parts_h = ["// Gerado por tools/gen_fonts.py — não editar.", "#pragma once", "#include <stdint.h>",
               "#include <stddef.h>", ""]
    parts_c = ["// Gerado por tools/gen_fonts.py — não editar.",
               f"// Fonte: {spec['file']} (SIL Open Font License 1.1, ver assets/fonts/OFL-Figtree.txt)",
               '#include "fonts_data.h"', ""]
    total = 0
    for idx in sorted(spec["fonts"], key=int):
        f = spec["fonts"][idx]
        font = make_font(spec, idx)
        data = build_vlw(font, charset(spec, f["charset"]))
        total += len(data)
        name = f"kFontVlw{idx}"
        parts_h.append(f"extern const uint8_t {name}[];  // {f['size']}px peso {f['weight']} ({f['name']})")
        parts_h.append(f"constexpr size_t {name}Len = {len(data)};")
        # 64 bytes por linha (nunca parte um número ao meio)
        lines = [",".join(str(b) for b in data[i:i + 64]) for i in range(0, len(data), 64)]
        parts_c.append(f"const uint8_t {name}[] = {{")
        parts_c.append(",\n".join(lines))
        parts_c.append("};")
        print(f"fonte {idx}: {f['size']}px w{f['weight']} -> {len(data)/1024:.1f} KB")
    (OUT_DIR / "fonts_data.h").write_text("\n".join(parts_h) + "\n", encoding="utf-8")
    (OUT_DIR / "fonts_data.cpp").write_text("\n".join(parts_c) + "\n", encoding="utf-8")
    print(f"total: {total/1024:.1f} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())

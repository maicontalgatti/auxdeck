"""Gera prévias PNG (2x) das telas padrão com dados de exemplo -> docs/img/screens.

Uso: python tools/render_previews.py [--art caminho.jpg]
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from desktop.layout_editor.model import load_default_layouts  # noqa: E402
from desktop.layout_editor.presets import sample_art, sample_values  # noqa: E402
from desktop.layout_editor.render import PreviewRenderer, SimValues  # noqa: E402

OUT = ROOT / "docs" / "img" / "screens"


def demo_art(seed: int = 3, size: int = 300) -> Image.Image:
    return sample_art(seed, size)


def demo_values(link="bt") -> SimValues:
    return sample_values(link)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--art")
    args = ap.parse_args()
    art = Image.open(args.art) if args.art else demo_art()
    OUT.mkdir(parents=True, exist_ok=True)
    r = PreviewRenderer()
    now = time.monotonic()
    for name, lay in load_default_layouts().items():
        img = r.render(lay, demo_values(), art, now=now + 0.9)
        img.resize((640, 480), Image.Resampling.NEAREST).save(OUT / f"{name}.png")
        print(OUT / f"{name}.png")
    from desktop.layout_editor.render import draw_volume_toast
    img = r.render(load_default_layouts()["spotify"], demo_values(), art, now=now + 0.9)
    draw_volume_toast(img, 64, False)
    img.resize((640, 480), Image.Resampling.NEAREST).save(OUT / "volume.png")
    off = demo_values(link="off")
    off.bonded = 0
    img = r.render(load_default_layouts()["clock"], off, None, now=now)
    img.resize((640, 480), Image.Resampling.NEAREST).save(OUT / "clock_offline.png")
    presets_sheet(r, art, now)
    return 0


def presets_sheet(r, art, now) -> None:
    """Galeria de modelos prontos -> docs/img/presets.png."""
    from PIL import ImageDraw

    from desktop.layout_editor.presets import builtin_presets
    from desktop.layout_editor.render import font
    ps = builtin_presets()
    cols = 4
    rows = (len(ps) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * 330 + 10, rows * 270 + 10), (30, 30, 30))
    d = ImageDraw.Draw(sheet)
    for i, p in enumerate(ps):
        x, y = 10 + (i % cols) * 330, 10 + (i // cols) * 270
        d.text((x, y), p.name, font=font(2), fill=(230, 230, 230))
        sheet.paste(r.render(p.layout, demo_values(), art, now=now + 0.9), (x, y + 22))
    sheet.save(OUT.parent / "presets.png")
    print(OUT.parent / "presets.png")


if __name__ == "__main__":
    sys.exit(main())

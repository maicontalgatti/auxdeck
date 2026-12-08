"""Gera prévias PNG (2x) das telas padrão com dados de exemplo -> docs/img/screens.

Uso: python tools/render_previews.py [--art caminho.jpg]
"""

from __future__ import annotations

import argparse
import colorsys
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from desktop.layout_editor.model import load_default_layouts  # noqa: E402
from desktop.layout_editor.render import PreviewRenderer, SimValues  # noqa: E402

OUT = ROOT / "docs" / "img" / "screens"


def demo_art(seed: int = 3, size: int = 300) -> Image.Image:
    """Capa abstrata gerada (sem direitos de terceiros)."""
    img = Image.new("RGB", (size, size))
    d = ImageDraw.Draw(img)
    for i in range(size):
        h = (seed * 0.13 + i / size * 0.25) % 1
        r, g, b = colorsys.hsv_to_rgb(h, 0.65, 0.35 + 0.5 * i / size)
        d.line([(0, i), (size, i)], fill=(int(r * 255), int(g * 255), int(b * 255)))
    for k in range(6):
        x, y, r = (seed * 53 + k * 71) % size, (seed * 31 + k * 97) % size, 30 + (k * 17) % 60
        d.ellipse((x - r, y - r, x + r, y + r), outline=(255, 255, 255), width=3)
    return img.filter(ImageFilter.GaussianBlur(1.2))


def demo_values(link="bt") -> SimValues:
    v = SimValues(link=link)
    v.set_media({"type": "media", "title": "Próxima Estación: Esperanza (Remasterizada)",
                 "artist": "Manu Chao", "album": "Próxima Estación: Esperanza", "source": "Spotify",
                 "playing": True, "position_ms": 78_000, "duration_ms": 237_000})
    v.set_prefixed("hw.", {"cpu": 37, "cpu_temp": None, "ram": 78, "ram_used": 24.8, "ram_total": 31.8,
                           "gpu": 12, "gpu_temp": 50, "disk": 39, "disk_free": 568,
                           "net_down": "1,2 MB/s", "net_up": "84 KB/s", "battery": 100, "power": "na tomada"})
    v.set_prefixed("tel.", {"rpm": 6840, "rpm_pct": 93, "gear": "4", "speed": 187, "water_temp": 92,
                            "oil_temp": 104, "pos": "P3/20", "fuel": "38,6", "lap_str": "7/20",
                            "lap_time": "1:12.384", "best_lap": "1:41.902", "delta": "-0.218",
                            "game": "Assetto Corsa", "car": "Ferrari 488 GT3", "track": "Interlagos"})
    return v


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
    return 0


if __name__ == "__main__":
    sys.exit(main())

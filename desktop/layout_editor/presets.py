"""Galeria de modelos: embutidos (assets/presets) + "Meus modelos" (%APPDATA%/.../presets)."""

from __future__ import annotations

import colorsys
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from .model import LayoutError, assets_dir, clone, validate_layout
from .render import SimValues


@dataclass
class Preset:
    id: str
    name: str
    description: str
    layout: dict
    tags: list[str] = field(default_factory=list)
    builtin: bool = True
    path: Path | None = None

    @property
    def screen(self) -> str:
        return self.layout["screen"]


def user_presets_dir() -> Path:
    base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    p = base / "ESP32DesktopCompanion" / "presets"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _load(path: Path, builtin: bool) -> Preset | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if "layout" not in data:  # arquivo de layout "puro" também vale como modelo
            data = {"id": path.stem, "name": path.stem, "description": "", "layout": data}
        validate_layout(data["layout"])
    except (OSError, ValueError, KeyError, TypeError, LayoutError):
        return None
    return Preset(id=str(data.get("id") or path.stem), name=str(data.get("name") or path.stem),
                  description=str(data.get("description", "")), layout=data["layout"],
                  tags=list(data.get("tags", [])), builtin=builtin, path=path)


def builtin_presets() -> list[Preset]:
    d = assets_dir() / "presets"
    return [p for f in sorted(d.glob("*.json")) if (p := _load(f, True))]


def user_presets(directory: Path | None = None) -> list[Preset]:
    d = directory or user_presets_dir()
    return [p for f in sorted(d.glob("*.json")) if (p := _load(f, False))]


def all_presets(directory: Path | None = None) -> list[Preset]:
    return builtin_presets() + user_presets(directory)


def _slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return s[:40] or "modelo"


def save_user_preset(name: str, layout: dict, description: str = "", directory: Path | None = None) -> Preset:
    validate_layout(layout)
    d = directory or user_presets_dir()
    base = _slug(name)
    path, n = d / f"{base}.json", 2
    while path.exists():
        path, n = d / f"{base}_{n}.json", n + 1
    data = {"id": path.stem, "name": name, "description": description, "tags": ["meus"], "layout": clone(layout)}
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return Preset(id=path.stem, name=name, description=description, layout=data["layout"], tags=["meus"],
                  builtin=False, path=path)


def delete_user_preset(p: Preset) -> None:
    if p.builtin or p.path is None:
        raise ValueError("modelos embutidos não podem ser apagados")
    p.path.unlink(missing_ok=True)


# --- dados de exemplo (miniaturas, prévia sem PC/jogo) ---------------------------------
def sample_values(link: str = "bt") -> SimValues:
    v = SimValues(link=link)
    v.set_media({"type": "media", "title": "Próxima Estación: Esperanza (Remasterizada)",
                 "artist": "Manu Chao", "album": "Próxima Estación: Esperanza", "source": "Spotify",
                 "playing": True, "position_ms": 78_000, "duration_ms": 237_000})
    v.set_prefixed("hw.", {"cpu": 37, "cpu_temp": None, "ram": 78, "ram_used": 24.8, "ram_total": 31.8,
                           "gpu": 12, "gpu_temp": 50, "disk": 39, "disk_free": 568,
                           "net_down": "1,2 MB/s", "net_up": "84 KB/s", "battery": 100, "power": "na tomada"})
    v.set_prefixed("tel.", {"rpm": 6840, "rpm_pct": 88, "rpm_max": 7800, "gear": "4", "speed": 187,
                            "water_temp": 92, "oil_temp": 104, "oil_press_kpa": 410, "turbo_bar": 1.4,
                            "throttle_pct": 100, "brake_pct": 0, "pos": "P3/20", "fuel": "38,6", "fuel_l": 38.6,
                            "fuel_laps_left": 14, "fuel_per_lap_l": 2.7, "lap_str": "7/20",
                            "lap_time": "1:12.384", "last_lap": "1:42.117", "best_lap": "1:41.902",
                            "delta": "-0.218", "flag_label": "Verde", "game": "Assetto Corsa",
                            "car": "GT3", "track": "Interlagos",
                            **{f"tyre_temp_{p}_c": t for p, t in (("fl", 86), ("fr", 91), ("rl", 82), ("rr", 88))},
                            **{f"tyre_press_{p}_kpa": t for p, t in (("fl", 186), ("fr", 188), ("rl", 182), ("rr", 184))}})
    return v


def sample_art(seed: int = 3, size: int = 300) -> Image.Image:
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

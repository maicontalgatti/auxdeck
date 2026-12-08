"""Especificação declarativa de layout (v1), compartilhada por editor, simulador e firmware.

A validação aqui espelha firmware/src/screens/layout_model.cpp — um layout
aceito por este módulo também é aceito pelo ESP32 (testado em tests/).
Documentação: docs/layout.md.
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path

SCREEN_W, SCREEN_H = 320, 240
MAX_WIDGETS = 24
MAX_KEY_LEN = 24          # inclui terminador no C -> 23 bytes úteis
MAX_TEXT_LEN = 64         # idem -> 63 bytes
MAX_LAYOUT_BYTES = 4096
SCREENS = ["spotify", "hardware", "clock", "ambient", "telemetry"]
SCREEN_LABELS = {"spotify": "Spotify", "hardware": "Hardware", "clock": "Relógio",
                 "ambient": "Ambiente", "telemetry": "Telemetria"}
WIDGET_TYPES = ["text", "artwork", "progress", "bar", "rect", "link", "play", "eq", "pulse"]
ALIGNS = ["left", "center", "right"]
FONT_IDS = [1, 2, 3, 4, 5, 6]

# Chaves disponíveis para "bind"/"{chave}" (documentação e editor).
KNOWN_KEYS = {
    "media.title": "Título da música", "media.artist": "Artista", "media.album": "Álbum",
    "media.source": "Player (ex.: Spotify)", "media.pos": "Posição (m:ss)", "media.dur": "Duração (m:ss)",
    "media.remaining": "Restante (-m:ss)", "media.progress": "Progresso 0..1",
    "media.state_label": "TOCANDO / PAUSADO", "media.oneline": "Título · Artista",
    "media.playing": "1 tocando / 0 pausado",
    "clock.hm": "Hora (HH:MM)", "clock.hms": "Hora (HH:MM:SS)", "date.dm": "Data (dd/mm)",
    "date.full": "Data (dd/mm/aaaa)", "date.weekday": "Dia da semana", "date.wd_short": "Dia abreviado",
    "date.long": "Data por extenso",
    "link.state": "bt / usb / off", "link.name": "Bluetooth / USB / Desconectado",
    "link.status": "Status da conexão", "link.hint": "Dica de conexão", "bt.name": "Nome Bluetooth",
    "hw.cpu": "CPU %", "hw.cpu_temp": "Temp. CPU °C", "hw.ram": "RAM %", "hw.ram_used": "RAM usada GB",
    "hw.ram_total": "RAM total GB", "hw.gpu": "GPU %", "hw.gpu_temp": "Temp. GPU °C",
    "hw.disk": "Disco %", "hw.disk_free": "Disco livre GB", "hw.net_down": "Download",
    "hw.net_up": "Upload", "hw.battery": "Bateria %", "hw.power": "Na tomada / Bateria",
    "tel.rpm": "RPM", "tel.rpm_pct": "RPM % do limite", "tel.gear": "Marcha", "tel.speed": "Velocidade",
    "tel.water_temp": "Temp. água", "tel.oil_temp": "Temp. óleo", "tel.game": "Jogo",
}

_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


class LayoutError(ValueError):
    pass


def _utf8_len(s: str) -> int:
    return len(s.encode("utf-8"))


def validate_layout(layout: dict) -> None:
    """Levanta LayoutError com a mesma regra do firmware."""
    raw = json.dumps(layout, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(raw) > MAX_LAYOUT_BYTES:
        raise LayoutError(f"layout com {len(raw)} B excede {MAX_LAYOUT_BYTES} B")
    if not isinstance(layout, dict):
        raise LayoutError("layout deve ser um objeto")
    if layout.get("v") != 1:
        raise LayoutError("versão de layout não suportada")
    screen = layout.get("screen")
    if screen not in SCREENS:
        raise LayoutError(f"tela desconhecida: '{screen}'")
    if "bg" in layout and not (isinstance(layout["bg"], str) and _COLOR_RE.match(layout["bg"])):
        raise LayoutError("layout: cor 'bg' inválida (use #RRGGBB)")
    widgets = layout.get("widgets")
    if not isinstance(widgets, list):
        raise LayoutError("'widgets' deve ser uma lista")
    if len(widgets) > MAX_WIDGETS:
        raise LayoutError(f"{len(widgets)} widgets (máximo {MAX_WIDGETS})")
    for i, w in enumerate(widgets):
        _validate_widget(i, w)


def _validate_widget(i: int, w: dict) -> None:
    if not isinstance(w, dict):
        raise LayoutError(f"widget {i} não é objeto")
    wid = f"'{w['id']}'" if isinstance(w.get("id"), str) and w.get("id") else f"widget {i}"

    def s(key: str, cap: int):
        v = w.get(key)
        if v is None:
            return ""
        if not isinstance(v, str):
            raise LayoutError(f"{wid}: '{key}' deve ser texto")
        if _utf8_len(v) >= cap:
            raise LayoutError(f"{wid}: '{key}' excede {cap - 1} bytes")
        return v

    def n(key: str, lo: int, hi: int, default: int) -> int:
        v = w.get(key)
        if v is None:
            return default
        if isinstance(v, bool) or not isinstance(v, int):
            raise LayoutError(f"{wid}: '{key}' deve ser inteiro")
        if not lo <= v <= hi:
            raise LayoutError(f"{wid}: '{key}'={v} fora de [{lo},{hi}]")
        return v

    s("id", 16)
    t = w.get("type")
    if t not in WIDGET_TYPES:
        raise LayoutError(f"{wid}: tipo '{t}' desconhecido")
    x = n("x", 0, SCREEN_W - 1, 0)
    y = n("y", 0, SCREEN_H - 1, 0)
    ww = n("w", 1, SCREEN_W, 10)
    hh = n("h", 1, SCREEN_H, 10)
    if x + ww > SCREEN_W or y + hh > SCREEN_H:
        raise LayoutError(f"{wid}: sai da tela ({x},{y} {ww}x{hh})")
    n("font", 1, 6, 2)
    n("radius", 0, 60, 0)
    for key in ("color", "color2", "bg"):
        v = w.get(key)
        if v is not None and not (isinstance(v, str) and _COLOR_RE.match(v)):
            raise LayoutError(f"{wid}: cor '{key}' inválida (use #RRGGBB)")
    bind = s("bind", MAX_KEY_LEN)
    text = s("text", MAX_TEXT_LEN)
    s("placeholder", MAX_TEXT_LEN)
    for key in ("scroll", "visible"):
        if key in w and not isinstance(w[key], bool):
            raise LayoutError(f"{wid}: '{key}' deve ser true/false")
    if w.get("align", "left") not in ALIGNS:
        raise LayoutError(f"{wid}: align '{w.get('align')}' inválido")
    mx = w.get("max", 100)
    if not isinstance(mx, (int, float)) or isinstance(mx, bool) or mx <= 0:
        raise LayoutError(f"{wid}: 'max' deve ser > 0")
    if t == "text" and not bind and not text:
        raise LayoutError(f"{wid}: texto precisa de 'bind' ou 'text'")
    if t in ("progress", "bar") and not bind:
        raise LayoutError(f"{wid}: '{t}' precisa de 'bind'")


def minify(layout: dict) -> str:
    return json.dumps(layout, ensure_ascii=False, separators=(",", ":"))


def assets_dir() -> Path:
    import sys

    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return base / "assets"


def load_default_layouts() -> dict[str, dict]:
    out = {}
    for name in SCREENS:
        data = json.loads((assets_dir() / "layouts" / f"{name}.json").read_text(encoding="utf-8"))
        validate_layout(data)
        out[name] = data
    return out


def new_widget(wtype: str, x: int = 20, y: int = 20) -> dict:
    base = {"id": wtype, "type": wtype, "x": x, "y": y, "w": 100, "h": 24}
    if wtype == "text":
        base.update(font=2, color="#FFFFFF", text="Texto")
    elif wtype == "artwork":
        base.update(w=120, h=120, radius=6)
    elif wtype in ("progress", "bar"):
        base.update(w=200, h=10, color="#1DB954", color2="#3E3E3E",
                    bind="media.progress" if wtype == "progress" else "hw.cpu",
                    max=1 if wtype == "progress" else 100)
    elif wtype == "rect":
        base.update(color="#181818", radius=8)
    elif wtype in ("link", "play"):
        base.update(w=20, h=20, color="#1DB954", color2="#B3B3B3")
    elif wtype == "eq":
        base.update(w=18, h=14, color="#1DB954", color2="#535353")
    elif wtype == "pulse":
        base.update(w=16, h=16, color="#1DB954")
    return base


def clone(layout: dict) -> dict:
    return copy.deepcopy(layout)

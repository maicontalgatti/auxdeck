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
WIDGET_TYPES = ["text", "artwork", "progress", "bar", "rect", "link", "play", "eq", "pulse",
                "tile", "gauge", "shift", "value"]
WIDGET_LABELS = {
    "text": "Texto", "artwork": "Capa do álbum", "progress": "Barra de progresso", "bar": "Barra de valor",
    "rect": "Retângulo / cartão", "link": "Ícone de conexão", "play": "Ícone tocar/pausar",
    "eq": "Equalizador animado", "pulse": "Ponto pulsante", "tile": "Quadro de sensor (com alarme)",
    "gauge": "Ponteiro em arco", "shift": "Luz de troca (LEDs)", "value": "Texto dinâmico (valor formatado)",
}
# Painel de customização (mesmas opções do Studio do ShiftLight)
OPS = ["<", "<=", ">", ">=", "==", "!=", "available", "unavailable"]
VALUE_MODES = ["abs", "pct_rpm_max", "pct_rpm_shift"]
SHAPES = ["rect", "round", "circle"]
VALUE_FORMATS = ["number", "laptime", "delta", "gear", "clock"]
DIRECTIONS = ["ltr", "rtl", "btt", "ttb", "center"]
GAUGE_STYLES = ["arc", "needle", "segments"]
SHIFT_MODES = ["legacy", "auto", "manual"]
ORIENTATIONS = ["landscape", "portrait", "landscape_flipped", "portrait_flipped"]
MAX_CONDS, MAX_RULES, MAX_SEGCOLORS = 40, 32, 64


def screen_size(layout: dict) -> tuple[int, int]:
    """(largura, altura) conforme a orientação do layout."""
    return (SCREEN_H, SCREEN_W) if layout.get("orient") in ("portrait", "portrait_flipped") else (SCREEN_W, SCREEN_H)
ALIGNS = ["left", "center", "right"]
FONT_IDS = [1, 2, 3, 4, 5, 6]

# Chaves disponíveis para "bind"/"{chave}", por grupo (editor, documentação e seletor de dados).
KEY_GROUPS: dict[str, dict[str, str]] = {
    "Música": {
        "media.title": "Título da música", "media.artist": "Artista", "media.album": "Álbum",
        "media.source": "Player (ex.: Spotify)", "media.pos": "Posição (m:ss)", "media.dur": "Duração (m:ss)",
        "media.remaining": "Restante (-m:ss)", "media.progress": "Progresso 0..1 (barra, max 1)",
        "media.state_label": "TOCANDO / PAUSADO", "media.oneline": "Título · Artista",
        "media.playing": "1 tocando / 0 pausado",
    },
    "Relógio": {
        "clock.hm": "Hora (HH:MM)", "clock.hms": "Hora (HH:MM:SS)", "date.dm": "Data (dd/mm)",
        "date.full": "Data (dd/mm/aaaa)", "date.weekday": "Dia da semana", "date.wd_short": "Dia abreviado",
        "date.long": "Data por extenso",
    },
    "Conexão e volume": {
        "link.state": "bt / usb / off", "link.name": "Bluetooth / USB / Desconectado",
        "link.status": "Status da conexão", "link.hint": "Dica de conexão", "bt.name": "Nome Bluetooth",
        "audio.volume": "Volume do Windows %", "audio.muted": "1 mudo / 0 com som",
    },
    "PC": {
        "hw.cpu": "CPU %", "hw.cpu_temp": "Temp. CPU °C", "hw.ram": "RAM %", "hw.ram_used": "RAM usada GB",
        "hw.ram_total": "RAM total GB", "hw.gpu": "GPU % (opção NVIDIA)", "hw.gpu_temp": "Temp. GPU °C",
        "hw.disk": "Disco %", "hw.disk_free": "Disco livre GB", "hw.net_down": "Download",
        "hw.net_up": "Upload", "hw.battery": "Bateria %", "hw.power": "Na tomada / Bateria",
    },
    "Motor (jogo)": {
        "tel.rpm": "RPM", "tel.rpm_pct": "RPM % do máximo (0-100)", "tel.rpm_max": "RPM máximo",
        "tel.rpm_shift": "RPM ideal de troca", "tel.shift": "1 = hora de trocar",
        "tel.water_temp": "Temp. água °C", "tel.oil_temp": "Temp. óleo °C",
        "tel.oil_press_kpa": "Pressão do óleo kPa", "tel.turbo_bar": "Turbo bar",
        "tel.throttle_pct": "Acelerador %", "tel.brake_pct": "Freio %", "tel.clutch_pct": "Embreagem %",
    },
    "Carro (jogo)": {
        "tel.gear": "Marcha (R/N/1..)", "tel.speed": "Velocidade km/h", "tel.fuel": "Combustível L (texto)",
        "tel.fuel_l": "Combustível L", "tel.fuel_laps_left": "Voltas de combustível",
        "tel.fuel_per_lap_l": "Consumo por volta L", "tel.abs_level": "ABS (ajuste)", "tel.tc_level": "TC (ajuste)",
        "tel.brake_bias_pct": "Balanço de freio %", "tel.engine_map": "Mapa do motor",
        "tel.pit_limiter": "1 = limitador de box", "tel.drs_active": "1 = DRS aberto", "tel.ers_pct": "Bateria ERS %",
        "tel.steering_deg": "Volante °", "tel.g_lat": "G lateral", "tel.g_lon": "G longitudinal",
    },
    "Caminhão (jogo)": {
        "tel.speed_limit": "Limite de velocidade km/h", "tel.cruise_control": "1 = piloto automático ligado",
        "tel.cruise_speed": "Piloto automático km/h", "tel.fuel_range_km": "Autonomia km", "tel.cargo": "Carga",
    },
    "Corrida (jogo)": {
        "tel.pos": "Posição (P3/20)", "tel.lap_str": "Volta (7/20)", "tel.lap_time": "Volta atual",
        "tel.last_lap": "Última volta", "tel.best_lap": "Melhor volta", "tel.delta": "Delta (+0.123)",
        "tel.flag_label": "Bandeira", "tel.sector": "Setor", "tel.game": "Jogo", "tel.car": "Carro",
        "tel.track": "Pista", "tel.air_temp_c": "Temp. ar °C", "tel.track_temp_c": "Temp. pista °C",
    },
    "Pneus e freios (jogo)": {
        **{f"tel.tyre_temp_{p}_c": f"Temp. pneu {n} °C" for p, n in (("fl", "DE"), ("fr", "DD"), ("rl", "TE"), ("rr", "TD"))},
        **{f"tel.tyre_press_{p}_kpa": f"Pressão pneu {n} kPa" for p, n in (("fl", "DE"), ("fr", "DD"), ("rl", "TE"), ("rr", "TD"))},
        **{f"tel.tyre_wear_{p}_pct": f"Desgaste pneu {n} %" for p, n in (("fl", "DE"), ("fr", "DD"), ("rl", "TE"), ("rr", "TD"))},
        **{f"tel.brake_temp_{p}_c": f"Temp. freio {n} °C" for p, n in (("fl", "DE"), ("fr", "DD"), ("rl", "TE"), ("rr", "TD"))},
    },
}


def _add_raw_telemetry() -> None:
    """Todos os campos do modelo de telemetria (mesma lista do Studio do ShiftLight) como `tel.<campo>`."""
    try:
        from ..games.fields import FIELDS
    except ImportError:  # pragma: no cover
        return
    known = {k for g in KEY_GROUPS.values() for k in g}
    dest = {"engine": "Motor (jogo)", "vehicle": "Carro (jogo)", "fuel": "Carro (jogo)", "race": "Corrida (jogo)",
            "tyres": "Pneus e freios (jogo)"}
    KEY_GROUPS["Motor (jogo)"].setdefault("tel.gear_num", "Marcha (número: -1 = R, 0 = N)")
    for f in FIELDS:
        key = f"tel.{f['key']}"
        if key in known or f["key"] == "gear":
            continue
        label = f["label"] + (f" ({f['unit']})" if f.get("unit") else "")
        KEY_GROUPS.setdefault(dest.get(f["group"], "Outros (jogo)"), {})[key] = label


_add_raw_telemetry()
KNOWN_KEYS = {k: v for g in KEY_GROUPS.values() for k, v in g.items()}

_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


class LayoutError(ValueError):
    pass


def _utf8_len(s: str) -> int:
    return len(s.encode("utf-8"))


EDITOR_ONLY_LAYOUT = ("name", "desc")
EDITOR_ONLY_WIDGET = ("name", "lock")


def device_layout(layout: dict) -> dict:
    """Cópia sem os campos que só o editor usa (nome, descrição, trava): é o que vai ao ESP32."""
    out = {k: v for k, v in layout.items() if k not in EDITOR_ONLY_LAYOUT}
    if isinstance(layout.get("widgets"), list):
        out["widgets"] = [{k: v for k, v in w.items() if k not in EDITOR_ONLY_WIDGET} if isinstance(w, dict) else w
                          for w in layout["widgets"]]
    return out


def validate_layout(layout: dict) -> None:
    """Levanta LayoutError com a mesma regra do firmware (nome/descrição/trava do editor não contam)."""
    raw = json.dumps(device_layout(layout) if isinstance(layout, dict) else layout, ensure_ascii=False,
                     separators=(",", ":")).encode("utf-8")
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
    if layout.get("orient", "landscape") not in ORIENTATIONS:
        raise LayoutError("layout: orientação inválida")
    sw, sh = screen_size(layout)
    widgets = layout.get("widgets")
    if not isinstance(widgets, list):
        raise LayoutError("'widgets' deve ser uma lista")
    if len(widgets) > MAX_WIDGETS:
        raise LayoutError(f"{len(widgets)} widgets (máximo {MAX_WIDGETS})")
    pools = {"conds": 0, "rules": 0, "cols": 0}
    for i, w in enumerate(widgets):
        _validate_widget(i, w, sw, sh, pools)


def _validate_widget(i: int, w: dict, sw: int = SCREEN_W, sh: int = SCREEN_H, pools: dict | None = None) -> None:
    pools = pools if pools is not None else {"conds": 0, "rules": 0, "cols": 0}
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
    x = n("x", 0, sw - 1, 0)
    y = n("y", 0, sh - 1, 0)
    ww = n("w", 1, sw, 10)
    hh = n("h", 1, sh, 10)
    if x + ww > sw or y + hh > sh:
        raise LayoutError(f"{wid}: sai da tela ({x},{y} {ww}x{hh})")
    n("font", 1, 8, 2)
    n("radius", 0, 160, 0)
    for key in ("color", "color2", "bg"):
        v = w.get(key)
        if v is not None and not (isinstance(v, str) and _COLOR_RE.match(v)):
            raise LayoutError(f"{wid}: cor '{key}' inválida (use #RRGGBB)")
    bind = s("bind", MAX_KEY_LEN)
    text = s("text", MAX_TEXT_LEN)
    s("placeholder", MAX_TEXT_LEN)
    s("label", MAX_KEY_LEN)
    n("n", 1, 24, 10)
    lo = w.get("low")
    if lo is not None and (isinstance(lo, bool) or not isinstance(lo, (int, float))):
        raise LayoutError(f"{wid}: 'low' deve ser número")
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
    _validate_custom(w, wid, s, n, pools)
    legacy_shift = t == "shift" and w.get("mode", "legacy") == "legacy"
    if (t in ("progress", "bar", "gauge", "value") or legacy_shift) and not bind:
        raise LayoutError(f"{wid}: '{t}' precisa de 'bind'")
    if t == "tile" and not bind and not text:
        raise LayoutError(f"{wid}: quadro precisa de 'bind' ou 'text'")


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _validate_custom(w: dict, wid: str, s, n, pools: dict) -> None:
    """Campos do painel de customização (espelha o firmware)."""
    def enum(key, names, what):
        v = w.get(key)
        if v is not None and v not in names:
            raise LayoutError(f"{wid}: '{key}' inválido")

    def color(key, v=None):
        v = w.get(key) if v is None else v
        if v is not None and not (isinstance(v, str) and _COLOR_RE.match(v)):
            raise LayoutError(f"{wid}: cor '{key}' inválida (use #RRGGBB)")

    def number(key):
        if key in w and not _num(w[key]):
            raise LayoutError(f"{wid}: '{key}' deve ser número")

    n("bw", 0, 20, 0)
    color("bc")
    enum("shape", SHAPES, "formato")
    number("min")
    number("mul")
    if w.get("maxk") is not None:
        if s("maxk", MAX_KEY_LEN):
            _take(pools, "conds", MAX_CONDS, "muitas condições/regras")
    enum("fmt", VALUE_FORMATS, "formato")
    n("dec", 0, 6, 0)
    s("unit", 12)
    enum("dir", DIRECTIONS, "direção")
    n("segs", 0, 60, 0)
    n("gap", 0, 40, 2)
    enum("style", GAUGE_STYLES, "estilo")
    n("thick", 0, 120, 0)
    n("ticks", 0, 30, 0)
    enum("mode", SHIFT_MODES, "modo")
    n("start_pct", 0, 99, 75)
    n("fb_pct", 50, 100, 95)
    n("hz", 0, 30, 8)
    n("a0", -360, 360, 225)
    n("sweep", 1, 360, 270)
    n("rpm0", 0, 65535, 5000)
    n("rpm1", 0, 65535, 7500)
    color("nc")
    cl = w.get("colors")
    if cl is not None:
        if not isinstance(cl, list):
            raise LayoutError(f"{wid}: 'colors' deve ser lista")
        for k, c in enumerate(cl):
            _take(pools, "cols", MAX_SEGCOLORS, "muitas cores de segmento")
            color("colors", c) if isinstance(c, str) else color("colors", 0)
            if k >= 24:
                raise LayoutError(f"{wid}: no máximo 24 cores")
    vis = w.get("vis")
    if vis is not None:
        if not isinstance(vis, list):
            raise LayoutError(f"{wid}: 'vis' deve ser lista")
        for c in vis:
            _cond(c, wid, pools)
    rules = w.get("rules")
    if rules is not None:
        if not isinstance(rules, list):
            raise LayoutError(f"{wid}: 'rules' deve ser lista")
        for r in rules:
            if not isinstance(r, dict):
                raise LayoutError(f"{wid}: regra deve ser objeto")
            _take(pools, "rules", MAX_RULES, "muitas regras de cor")
            _cond(r, wid, pools)
            for k in ("c", "b"):
                if r.get(k) is not None and not (isinstance(r[k], str) and _COLOR_RE.match(r[k])):
                    raise LayoutError(f"{wid}: cor '{k}' inválida (use #RRGGBB)")
            hz = r.get("hz")
            if hz is not None and (isinstance(hz, bool) or not isinstance(hz, int) or not 0 <= hz <= 30):
                raise LayoutError(f"{wid}: 'hz' fora de [0,30]")


def _take(pools: dict, key: str, cap: int, msg: str) -> None:
    pools[key] += 1
    if pools[key] > cap:
        raise LayoutError(f"{msg} (máximo {cap})")


def _cond(c, wid: str, pools: dict) -> None:
    if not isinstance(c, dict):
        raise LayoutError(f"{wid}: condição deve ser objeto")
    _take(pools, "conds", MAX_CONDS, "muitas condições/regras")
    f = c.get("f")
    if not isinstance(f, str) or not f:
        raise LayoutError(f"{wid}: condição sem dado ('f')")
    if _utf8_len(f) >= MAX_KEY_LEN:
        raise LayoutError(f"{wid}: 'f' excede {MAX_KEY_LEN - 1} bytes")
    if c.get("op", ">=") not in OPS:
        raise LayoutError(f"{wid}: operador inválido")
    if c.get("m", "abs") not in VALUE_MODES:
        raise LayoutError(f"{wid}: modo de valor inválido")
    if "v" in c and not _num(c["v"]):
        raise LayoutError(f"{wid}: 'v' deve ser número")


_TPL_KEY = re.compile(r"\{([^}]{1,23})\}")
SHIFT_KEYS = ("tel.rpm", "tel.rpm_shift", "tel.rpm_max", "tel.rev_lights_pct")


def widget_keys(w: dict) -> set[str]:
    """Todas as chaves que um elemento lê (dado, modelo de texto, máximo, regras, visibilidade)."""
    keys: set[str] = set()
    if w.get("bind"):
        keys.add(w["bind"])
    if w.get("type") != "value":
        keys.update(_TPL_KEY.findall(w.get("text", "") or ""))
    if w.get("maxk"):
        keys.add(w["maxk"])
    if w.get("type") == "shift" and w.get("mode", "legacy") != "legacy":
        keys.update(SHIFT_KEYS)
    for c in [*(w.get("vis") or []), *(w.get("rules") or [])]:
        if isinstance(c, dict) and c.get("f"):
            keys.add(c["f"])
            if c.get("m") == "pct_rpm_max":
                keys.add("tel.rpm_max")
            elif c.get("m") == "pct_rpm_shift":
                keys.add("tel.rpm_shift")
    return keys


def layout_keys(layout: dict | None) -> set[str]:
    keys: set[str] = set()
    for w in (layout or {}).get("widgets", []):
        if w.get("visible", True):
            keys |= widget_keys(w)
    return keys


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
    elif wtype == "tile":
        base.update(w=96, h=56, radius=8, bg="#141414", font=4, color="#FFFFFF", align="center",
                    label="ÁGUA °C", bind="tel.water_temp", warn=105)
    elif wtype == "gauge":
        base.update(w=140, h=140, radius=14, color="#1DB954", color2="#262626", bind="tel.rpm_pct", max=100,
                    warn=92, text="{tel.gear}", font=5, label="RPM")
    elif wtype == "value":
        base.update(w=110, h=34, font=4, color="#FFFFFF", align="center", bind="tel.speed")
    elif wtype == "shift":
        base.update(w=300, h=14, radius=3, color="#3B82F6", color2="#1F1F1F", bind="tel.rpm_pct", max=100,
                    low=60, warn=95, n=12)
    return base


def clone(layout: dict) -> dict:
    return copy.deepcopy(layout)

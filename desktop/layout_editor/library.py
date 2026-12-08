"""Biblioteca de componentes do editor (a mesma do Studio do ShiftLight, editor/factory.ts).

Os itens estão escritos no formato do Studio (field, color_rules, visible_when, params…) e são
convertidos para o formato de layout deste projeto por `to_widget`. Alguns itens são "compostos":
geram vários elementos primitivos.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

WHITE, GRAY, GREEN, YELLOW, RED, PANEL = "#F2F4F8", "#8A93A3", "#22DD44", "#FFCC00", "#FF2222", "#11151C"
BLUE = "#2A7FFF"

# fontes do Studio → índice de fonte do firmware (assets/fonts/fonts.json)
FONT_MAP = {"sans14": 1, "sans18": 2, "sans24": 3, "sans32": 4, "num48": 5, "num64": 7, "num96": 6, "num140": 8}
# campos do Studio que aqui têm outro nome
FIELD_MAP = {"gear": "gear_num"}


def _key(field: str | None) -> str | None:
    return None if not field else f"tel.{FIELD_MAP.get(field, field)}"


def _cond(c: dict) -> dict:
    out = {"f": _key(c["field"]), "op": c["op"]}
    if c["op"] not in ("available", "unavailable"):
        out["v"] = c.get("value", 0)
        if c.get("mode", "abs") != "abs":
            out["m"] = c["mode"]
    return out


def to_widget(s: dict) -> dict:
    """Converte um componente no formato do Studio para um elemento de layout deste projeto."""
    t = {"shiftlight": "shift"}.get(s["type"], s["type"])
    w: dict = {"type": t, "x": int(s.get("x", 0)), "y": int(s.get("y", 0)), "w": int(s.get("w", 80)),
               "h": int(s.get("h", 30))}
    if s.get("name"):
        w["name"] = s["name"]
    p = s.get("params") or {}
    if t != "shift" and s.get("color"):
        w["color"] = s["color"].upper()
    if s.get("background"):
        w["bg"] = s["background"].upper()
    if s.get("radius"):
        w["radius"] = s["radius"]
    if s.get("border_width"):
        w["bw"] = s["border_width"]
        w["bc"] = (s.get("border_color") or "#FFFFFF").upper()
    if t in ("rect",):
        w["shape"] = s.get("shape", "rect")
    if t in ("text", "value"):
        w["font"] = FONT_MAP.get(s.get("font", "sans18"), 2)
        w["align"] = s.get("align", "center")
        if s.get("text"):
            w["text"] = s["text"]
    if s.get("field"):
        w["bind"] = _key(s["field"])
    if t == "value":
        if s.get("format", "number") != "number":
            w["fmt"] = s["format"]
        if s.get("decimals"):
            w["dec"] = s["decimals"]
        if s.get("unit"):
            w["unit"] = s["unit"]
    if t in ("value", "bar", "gauge") and s.get("multiplier", 1) != 1:
        w["mul"] = s["multiplier"]
    if t in ("bar", "gauge"):
        if s.get("min"):
            w["min"] = s["min"]
        w["max"] = s.get("max", 100)
        if s.get("max_from"):
            w["maxk"] = _key(s["max_from"])
        w["color2"] = p.get("track_color", "#20242C").upper()
    if t == "bar":
        if p.get("direction", "ltr") != "ltr":
            w["dir"] = p["direction"]
        if p.get("segments"):
            w["segs"] = p["segments"]
            w["gap"] = p.get("gap", 2)
    if t == "gauge":
        if p.get("style", "arc") != "arc":
            w["style"] = p["style"]
        w["a0"] = p.get("start_deg", 225)
        w["sweep"] = p.get("sweep_deg", 270)
        w["thick"] = p.get("thickness", 12)
        if p.get("segments"):
            w["segs"] = p["segments"]
        if p.get("ticks"):
            w["ticks"] = p["ticks"]
        if p.get("needle_color"):
            w["nc"] = p["needle_color"].upper()
    if t == "shift":
        w["mode"] = p.get("mode", "auto")
        w["n"] = p.get("segments", 10)
        w["shape"] = p.get("shape", "round")
        w["gap"] = p.get("gap", 4)
        if p.get("direction", "ltr") != "ltr":
            w["dir"] = p["direction"]
        if w["mode"] == "auto":
            w["start_pct"] = p.get("start_pct", 75)
            w["fb_pct"] = p.get("fallback_pct", 95)
        else:
            w["rpm0"] = p.get("manual_start_rpm", 5000)
            w["rpm1"] = p.get("manual_shift_rpm", 7500)
        w["hz"] = p.get("blink_hz", 8)
        w["color"] = p.get("blink_color", "#FF1A1A").upper()
        w["color2"] = p.get("off_color", "#1C1F26").upper()
        if p.get("colors"):
            w["colors"] = [c.upper() for c in p["colors"]]
    rules = []
    for r in s.get("color_rules") or []:
        o = _cond(r["when"])
        if r.get("color"):
            o["c"] = r["color"].upper()
        if r.get("background"):
            o["b"] = r["background"].upper()
        if r.get("blink_hz"):
            o["hz"] = r["blink_hz"]
        rules.append(o)
    if rules:
        w["rules"] = rules
    if s.get("visible_when"):
        w["vis"] = [_cond(c) for c in s["visible_when"]]
    return w


@dataclass
class LibraryItem:
    key: str
    label: str
    group: str
    make: Callable[[int, int, int, int], list[dict]]  # (x, y, largura da tela, altura da tela) -> elementos


def _w(**p) -> dict:
    return {"x": 0, "y": 0, "w": 80, "h": 30, **p}


def _at(items: list[dict], x: int, y: int) -> list[dict]:
    mx, my = min(i["x"] for i in items), min(i["y"] for i in items)
    return [{**i, "x": round(i["x"] - mx + x), "y": round(i["y"] - my + y)} for i in items]


def _shift_rule(pct: float, color: str, blink: int = 0) -> dict:
    return {"when": {"field": "rpm", "op": ">=", "value": pct, "mode": "pct_rpm_shift"}, "color": color, "blink_hz": blink}


def _abs_rule(field: str, op: str, value: float, **act) -> dict:
    return {"when": {"field": field, "op": op, "value": value, "mode": "abs"}, **act}


def _tyres(x: int, y: int) -> list[dict]:
    out = []
    for i, p in enumerate(("fl", "fr", "rl", "rr")):
        t, cx, cy = f"tyre_temp_{p}_c", (i % 2) * 74, (i // 2) * 58
        out += [_w(type="value", name=f"Pneu {p.upper()}", field=t, font="sans24", x=cx, y=cy, w=70, h=36, radius=6,
                   background="#1d2430", color=WHITE,
                   color_rules=[_abs_rule(t, ">=", 105, background="#b01818"),
                                _abs_rule(t, ">=", 70, background="#167a2c"),
                                {"when": {"field": t, "op": "available", "value": 0, "mode": "abs"},
                                 "background": "#1d4f9a"}]),
                _w(type="value", name=f"Pressão {p.upper()}", field=f"tyre_press_{p}_kpa", multiplier=0.145038,
                   decimals=1, font="sans14", x=cx, y=cy + 37, w=70, h=18, color=GRAY)]
    return _at(out, x, y)


_FLAG_RULES = [_abs_rule("flag", "==", 1, color=GREEN), _abs_rule("flag", "==", 2, color=YELLOW, blink_hz=2),
               _abs_rule("flag", "==", 3, color=BLUE), _abs_rule("flag", "==", 4, color="#ffffff"),
               _abs_rule("flag", "==", 5, color=RED), _abs_rule("flag", "==", 6, color="#333333"),
               _abs_rule("flag", "==", 7, color="#dddddd", blink_hz=3)]

_STUDIO: list[tuple[str, str, str, Callable]] = [
    ("text", "Texto estático", "Básicos", lambda x, y, W, H: [
        _w(type="text", name="Texto", text="TEXTO", x=x, y=y, w=90, h=24, font="sans18", color=GRAY)]),
    ("value", "Texto dinâmico", "Básicos", lambda x, y, W, H: [
        _w(type="value", name="Valor", field="speed_kmh", x=x, y=y, w=100, h=34, font="sans24", color=WHITE)]),
    ("rect", "Retângulo", "Formas", lambda x, y, W, H: [
        _w(type="rect", name="Retângulo", x=x, y=y, w=100, h=60, color=PANEL, shape="round", radius=8)]),
    ("circle", "Círculo", "Formas", lambda x, y, W, H: [
        _w(type="rect", name="Círculo", x=x, y=y, w=40, h=40, color=RED, shape="circle")]),
    ("gear", "Indicador de marcha", "Motor", lambda x, y, W, H: [
        _w(type="value", name="Marcha", field="gear", format="gear", font="num140", x=x, y=y, w=112, h=156,
           color=WHITE, color_rules=[_shift_rule(100, RED)])]),
    ("speed", "Velocímetro digital", "Motor", lambda x, y, W, H: _at([
        _w(type="value", name="Velocidade", field="speed_kmh", font="num48", x=0, y=0, w=110, h=52, color=WHITE),
        _w(type="text", name="km/h", text="KM/H", font="sans14", x=0, y=52, w=110, h=18, color=GRAY)], x, y)),
    ("speedo", "Velocímetro analógico", "Motor", lambda x, y, W, H: [
        _w(type="gauge", name="Velocímetro", field="speed_kmh", min=0, max=300, x=x, y=y, w=150, h=150,
           color="#ff3030", params={"style": "needle", "start_deg": 225, "sweep_deg": 270, "thickness": 6, "ticks": 11,
                                    "track_color": "#3a4150", "needle_color": "#ff3030"})]),
    ("tacho", "Conta-giros circular", "Motor", lambda x, y, W, H: [
        _w(type="gauge", name="Conta-giros", field="rpm", max_from="rpm_max", min=0, max=100, x=x, y=y, w=160, h=160,
           color="#22ccee", params={"style": "arc", "start_deg": 225, "sweep_deg": 270, "thickness": 14, "ticks": 9},
           color_rules=[_shift_rule(96, RED), _shift_rule(85, YELLOW)])]),
    ("rpmbar", "Barra de RPM", "Motor", lambda x, y, W, H: [
        _w(type="bar", name="Barra de RPM", field="rpm", max_from="rpm_max", min=0, max=100, x=x, y=y, w=300, h=20,
           radius=4, color=GREEN, params={"direction": "ltr"},
           color_rules=[_shift_rule(96, RED), _shift_rule(85, YELLOW)])]),
    ("shift", "Shift light segmentado", "Shift light", lambda x, y, W, H: [
        _w(type="shiftlight", name="Shift light", x=x, y=y, w=300, h=26,
           params={"segments": 12, "shape": "round", "gap": 4, "direction": "ltr", "start_pct": 70, "blink_hz": 8,
                   "blink_color": BLUE, "colors": [GREEN] * 5 + [YELLOW] * 4 + [RED] * 3})]),
    ("shift_dots", "Shift light (LEDs redondos)", "Shift light", lambda x, y, W, H: [
        _w(type="shiftlight", name="Shift light LEDs", x=x, y=y, w=300, h=24,
           params={"segments": 10, "shape": "circle", "gap": 6, "direction": "center", "start_pct": 70, "blink_hz": 8,
                   "blink_color": BLUE,
                   "colors": [GREEN, GREEN, YELLOW, RED, RED, RED, RED, YELLOW, GREEN, GREEN]})]),
    ("shift_circle", "Shift light circular", "Shift light", lambda x, y, W, H: [
        _w(type="gauge", name="Shift light circular", field="rpm", max_from="rpm_shift", min=0, max=100, x=x, y=y,
           w=150, h=150, color=GREEN, params={"style": "segments", "segments": 12, "start_deg": 225, "sweep_deg": 270,
                                              "thickness": 16},
           color_rules=[_shift_rule(100, BLUE, 8), _shift_rule(90, RED), _shift_rule(75, YELLOW)])]),
    ("flash", "Flash de tela na troca", "Shift light", lambda x, y, W, H: [
        _w(type="rect", name="Flash de troca", x=0, y=0, w=W, h=H, color=RED,
           visible_when=[{"field": "rpm", "op": ">=", "value": 100, "mode": "pct_rpm_shift"}],
           color_rules=[{"when": {"field": "rpm", "op": ">=", "value": 100, "mode": "pct_rpm_shift"}, "blink_hz": 6}])]),
    ("fuel", "Barra de combustível", "Veículo", lambda x, y, W, H: _at([
        _w(type="bar", name="Combustível", field="fuel_l", max_from="fuel_capacity_l", min=0, max=100, x=0, y=0, w=140,
           h=16, radius=4, color=GREEN, params={"direction": "ltr"},
           color_rules=[_abs_rule("fuel_laps_left", "<", 2, color=RED, blink_hz=2)]),
        _w(type="value", name="Combustível (L)", field="fuel_l", decimals=1, unit=" L", font="sans18", x=0, y=18,
           w=140, h=24, color=WHITE)], x, y)),
    ("temp", "Indicador de temperatura", "Veículo", lambda x, y, W, H: _at([
        _w(type="value", name="Temp. água", field="water_temp_c", font="sans24", x=0, y=0, w=90, h=32, color=WHITE,
           color_rules=[_abs_rule("water_temp_c", ">=", 110, color=RED, blink_hz=2),
                        _abs_rule("water_temp_c", ">=", 100, color=YELLOW)]),
        _w(type="text", name="Rótulo água", text="ÁGUA °C", font="sans14", x=0, y=32, w=90, h=18, color=GRAY)], x, y)),
    ("pressure", "Indicador de pressão", "Veículo", lambda x, y, W, H: _at([
        _w(type="value", name="Pressão do óleo", field="oil_press_kpa", multiplier=0.01, decimals=1, unit=" bar",
           font="sans24", x=0, y=0, w=110, h=32, color=WHITE),
        _w(type="text", name="Rótulo óleo", text="ÓLEO", font="sans14", x=0, y=32, w=110, h=18, color=GRAY)], x, y)),
    ("pedals", "Barras de acelerador e freio", "Veículo", lambda x, y, W, H: _at([
        _w(type="bar", name="Freio", field="brake_pct", min=0, max=100, x=0, y=0, w=16, h=100, radius=3, color=RED,
           params={"direction": "btt"}),
        _w(type="bar", name="Acelerador", field="throttle_pct", min=0, max=100, x=22, y=0, w=16, h=100, radius=3,
           color=GREEN, params={"direction": "btt"})], x, y)),
    ("abs", "Indicador ABS", "Indicadores", lambda x, y, W, H: [
        _w(type="text", name="ABS", text="ABS", font="sans18", x=x, y=y, w=56, h=28, radius=6, color="#555b66",
           background="#1a1e26", color_rules=[_abs_rule("abs_active", "==", 1, color="#000000", background=YELLOW)])]),
    ("tc", "Indicador TC", "Indicadores", lambda x, y, W, H: [
        _w(type="text", name="TC", text="TC", font="sans18", x=x, y=y, w=56, h=28, radius=6, color="#555b66",
           background="#1a1e26", color_rules=[_abs_rule("tc_active", "==", 1, color="#000000", background="#ff8800")])]),
    ("drs", "Indicador DRS", "Indicadores", lambda x, y, W, H: [
        _w(type="text", name="DRS", text="DRS", font="sans18", x=x, y=y, w=64, h=28, radius=6, color="#555b66",
           background="#1a1e26", color_rules=[_abs_rule("drs_active", "==", 1, color="#000000", background=GREEN),
                                              _abs_rule("drs_available", "==", 1, color=GREEN)])]),
    ("pit", "Limitador de pit", "Indicadores", lambda x, y, W, H: [
        _w(type="text", name="Pit limiter", text="PIT", font="sans24", x=x, y=y, w=80, h=34, radius=6, color="#000000",
           background=BLUE, visible_when=[{"field": "pit_limiter", "op": "==", "value": 1, "mode": "abs"}],
           color_rules=[_abs_rule("pit_limiter", "==", 1, blink_hz=2)])]),
    ("flag", "Indicador de bandeira", "Indicadores", lambda x, y, W, H: [
        _w(type="rect", name="Bandeira", x=x, y=y, w=60, h=40, color="#000000", shape="round", radius=6,
           visible_when=[{"field": "flag", "op": ">", "value": 0, "mode": "abs"}], color_rules=_FLAG_RULES)]),
    ("laptime", "Cronômetro (volta atual)", "Corrida", lambda x, y, W, H: [
        _w(type="value", name="Volta atual", field="lap_time_ms", format="laptime", decimals=1, font="sans24", x=x, y=y,
           w=130, h=32, color=WHITE)]),
    ("lastlap", "Última / melhor volta", "Corrida", lambda x, y, W, H: _at([
        _w(type="value", name="Última volta", field="last_lap_ms", format="laptime", decimals=3, font="sans24", x=0,
           y=0, w=130, h=30, color=WHITE),
        _w(type="value", name="Melhor volta", field="best_lap_ms", format="laptime", decimals=3, font="sans24", x=0,
           y=32, w=130, h=30, color="#c070ff")], x, y)),
    ("delta", "Delta de volta", "Corrida", lambda x, y, W, H: [
        _w(type="value", name="Delta", field="delta_ms", format="delta", decimals=2, font="num48", x=x, y=y, w=140,
           h=52, color=WHITE, color_rules=[_abs_rule("delta_ms", "<", 0, color=GREEN),
                                           _abs_rule("delta_ms", ">", 0, color=RED)])]),
    ("position", "Posição", "Corrida", lambda x, y, W, H: [
        _w(type="value", name="Posição", field="position", text="P", font="sans32", x=x, y=y, w=80, h=40,
           color=WHITE)]),
    ("tyres", "Monitor de pneus", "Pneus", lambda x, y, W, H: _tyres(x, y)),
]

LIBRARY: list[LibraryItem] = [
    LibraryItem(k, label, group, lambda x, y, W=320, H=240, _f=f: [to_widget(s) for s in _f(x, y, W, H)])
    for k, label, group, f in _STUDIO
]
LIBRARY_BY_KEY = {i.key: i for i in LIBRARY}
GROUPS = list(dict.fromkeys(i.group for i in LIBRARY))

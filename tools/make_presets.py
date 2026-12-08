"""Gera a galeria de modelos prontos (assets/presets/*.json).

Cada modelo: {"id", "name", "description", "tags", "layout": <layout v1>}.
Os painéis de corrida seguem o estilo dos painéis de injeção programável (grade de sensores com
alarme, luz de troca em LEDs, marcha grande, arco de RPM) — nomes genéricos, sem marcas.

    python tools/make_presets.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from desktop.layout_editor.model import validate_layout  # noqa: E402

OUT = ROOT / "assets" / "presets"

GREEN, WHITE, GREY, DIM, CARD, OFF = "#1DB954", "#FFFFFF", "#B3B3B3", "#7A7A7A", "#141414", "#1F1F1F"
ORANGE, BLUE, YELLOW, RED = "#F59B23", "#3B82F6", "#FACC15", "#E22134"


def lay(screen: str, widgets: list[dict], bg: str = "#000000") -> dict:
    return {"v": 1, "screen": screen, "bg": bg, "widgets": widgets}


def text(id, x, y, w, h, *, font=2, color=WHITE, bind=None, tpl=None, align=None, scroll=False, ph=None, bg=None):
    d = {"id": id, "type": "text", "x": x, "y": y, "w": w, "h": h, "font": font, "color": color}
    if bind:
        d["bind"] = bind
    if tpl:
        d["text"] = tpl
    if align:
        d["align"] = align
    if scroll:
        d["scroll"] = True
    if ph:
        d["placeholder"] = ph
    if bg:
        d["bg"] = bg
    return d


def tile(id, x, y, w, h, label, *, bind=None, tpl=None, font=4, warn=None, low=None, color=WHITE, bg=CARD,
         align="center", radius=8):
    d = {"id": id, "type": "tile", "x": x, "y": y, "w": w, "h": h, "radius": radius, "bg": bg, "font": font,
         "color": color, "align": align, "label": label}
    if bind:
        d["bind"] = bind
    if tpl:
        d["text"] = tpl
    if warn is not None:
        d["warn"] = warn
    if low is not None:
        d["low"] = low
    return d


def shift(id, x, y, w, h, n=16, low=60, warn=95, color=BLUE):
    return {"id": id, "type": "shift", "x": x, "y": y, "w": w, "h": h, "radius": 3, "color": color, "color2": OFF,
            "bind": "tel.rpm_pct", "max": 100, "low": low, "warn": warn, "n": n}


def gauge(id, x, y, s, *, bind="tel.rpm_pct", mx=100, warn=92, tpl="{tel.gear}", font=6, label="RPM", th=14,
          color=GREEN):
    return {"id": id, "type": "gauge", "x": x, "y": y, "w": s, "h": s, "radius": th, "color": color,
            "color2": "#262626", "bind": bind, "max": mx, "warn": warn, "text": tpl, "font": font, "label": label}


def bar(id, x, y, w, h, bind, *, mx=100, warn=None, color=GREEN, color2="#2A2A2A", radius=3):
    d = {"id": id, "type": "bar", "x": x, "y": y, "w": w, "h": h, "radius": radius, "color": color,
         "color2": color2, "bind": bind, "max": mx}
    if warn is not None:
        d["warn"] = warn
    return d


# Sensores comuns em painéis de injeção (rótulo, chave, alarme alto, alarme baixo)
S_AGUA = ("ÁGUA °C", "tel.water_temp", 105, None)
S_OLEO = ("ÓLEO °C", "tel.oil_temp", 130, None)
S_POLEO = ("P. ÓLEO kPa", "tel.oil_press_kpa", None, 150)
S_TURBO = ("TURBO bar", "tel.turbo_bar", None, None)
S_ACEL = ("ACEL. %", "tel.throttle_pct", None, None)
S_FREIO = ("FREIO %", "tel.brake_pct", None, None)
S_VEL = ("KM/H", "tel.speed", None, None)
S_RPM = ("RPM", "tel.rpm", None, None)


def sensor(id, x, y, w, h, spec, font=4, label=None):
    lbl, key, warn, low = spec
    return tile(id, x, y, w, h, label or lbl, bind=key, warn=warn, low=low, font=font)


def presets() -> list[dict]:
    P: list[dict] = []

    def add(pid, name, desc, tags, layout):
        P.append({"id": pid, "name": name, "description": desc, "tags": tags, "layout": layout})

    # ------------------------------------------------------------------ corrida
    tw, th = 98, 50
    cols = (8, 111, 214)
    add("tel_injecao_classico", "Injeção — clássico",
        "Luz de troca em LEDs, marcha grande e grade de sensores com alarme (fica vermelho fora da faixa).",
        ["corrida", "injeção", "sensores"], lay("telemetry", [
            shift("shift", 8, 6, 304, 14),
            sensor("rpm", 8, 26, tw, th, S_RPM),
            sensor("vel", 8, 80, tw, th, S_VEL),
            text("gear", 111, 22, 98, 110, font=6, bind="tel.gear", align="center", ph="-"),
            sensor("agua", 214, 26, tw, th, S_AGUA),
            sensor("oleo", 214, 80, tw, th, S_OLEO),
            sensor("poleo", cols[0], 136, tw, th, S_POLEO),
            sensor("turbo", cols[1], 136, tw, th, S_TURBO),
            tile("comb", cols[2], 136, tw, th, "COMB. L", bind="tel.fuel_l", tpl="{tel.fuel}", low=5),
            tile("volta", cols[0], 190, tw * 2 + 5, th, "VOLTA", bind="tel.lap_time", font=3),
            tile("pos", cols[2], 190, tw, th, "POSIÇÃO", bind="tel.pos", font=3),
        ]))
    add("tel_injecao_arco", "Injeção — arco de RPM",
        "Arco de RPM com a marcha no centro, sensores nas laterais e LEDs de troca embaixo.",
        ["corrida", "injeção", "arco"], lay("telemetry", [
            gauge("rpm", 80, 4, 160, font=5),
            sensor("agua", 4, 6, 72, 50, S_AGUA, font=3),
            sensor("oleo", 4, 60, 72, 50, S_OLEO, font=3),
            sensor("turbo", 4, 114, 72, 50, S_TURBO, font=3, label="TURBO"),
            sensor("vel", 244, 6, 72, 50, S_VEL, font=3),
            tile("comb", 244, 60, 72, 50, "COMB.", bind="tel.fuel_l", tpl="{tel.fuel}", low=5, font=3),
            sensor("poleo", 244, 114, 72, 50, S_POLEO, font=3, label="P.ÓLEO"),
            tile("volta", 4, 170, 154, 44, "VOLTA", bind="tel.lap_time", font=3),
            tile("melhor", 162, 170, 154, 44, "MELHOR", bind="tel.best_lap", font=3, color=GREEN),
            shift("shift", 4, 220, 312, 14, n=20),
        ]))
    add("tel_arrancada", "Arrancada",
        "Velocidade gigante, LEDs de troca e os sensores críticos de arrancada (turbo, pressão de óleo, água).",
        ["corrida", "arrancada", "injeção"], lay("telemetry", [
            shift("shift", 8, 6, 304, 18, n=12, low=70, warn=96, color=RED),
            text("vel", 8, 30, 210, 100, font=6, bind="tel.speed", align="center", ph="0"),
            text("vel_l", 8, 128, 210, 16, font=1, color=DIM, tpl="KM/H", align="center"),
            tile("gear", 222, 30, 90, 114, "MARCHA", bind="tel.gear", font=6),
            sensor("rpm", 8, 150, 98, 43, S_RPM, font=3),
            sensor("turbo", 111, 150, 98, 43, S_TURBO, font=3),
            sensor("poleo", 214, 150, 98, 43, S_POLEO, font=3),
            sensor("agua", 8, 196, 98, 43, S_AGUA, font=3),
            sensor("acel", 111, 196, 98, 43, S_ACEL, font=3),
            sensor("oleo", 214, 196, 98, 43, S_OLEO, font=3),
        ]))
    add("tel_endurance", "Endurance — combustível e tempos",
        "Estratégia de prova: combustível, voltas restantes, consumo, volta atual, melhor volta e delta.",
        ["corrida", "endurance", "combustível"], lay("telemetry", [
            shift("shift", 8, 6, 304, 10, n=20),
            tile("comb", 8, 22, 150, 62, "COMBUSTÍVEL L", bind="tel.fuel_l", tpl="{tel.fuel}", low=5, font=5),
            tile("voltas", 162, 22, 150, 62, "VOLTAS DE COMB.", bind="tel.fuel_laps_left", font=5, low=2),
            tile("consumo", 8, 88, 98, 46, "L / VOLTA", bind="tel.fuel_per_lap_l", font=3),
            tile("pos", 111, 88, 98, 46, "POSIÇÃO", bind="tel.pos", font=3),
            tile("gear", 214, 88, 98, 46, "MARCHA", bind="tel.gear", font=4),
            tile("volta", 8, 138, 150, 46, "VOLTA ATUAL", bind="tel.lap_time", font=3),
            tile("ultima", 162, 138, 150, 46, "ÚLTIMA", bind="tel.last_lap", font=3),
            tile("melhor", 8, 188, 150, 46, "MELHOR", bind="tel.best_lap", font=3, color=GREEN),
            tile("delta", 162, 188, 150, 46, "DELTA", bind="tel.delta", font=3, color=ORANGE),
        ]))
    tyres = [("fl", "DE", 8, 26), ("fr", "DD", 214, 26), ("rl", "TE", 8, 132), ("rr", "TD", 214, 132)]
    tw2 = []
    for p, n, x, y in tyres:
        tw2.append(tile(f"t_{p}", x, y, 98, 50, f"PNEU {n} °C", bind=f"tel.tyre_temp_{p}_c", warn=105, low=65))
        tw2.append(tile(f"p_{p}", x, y + 54, 98, 46, "kPa", bind=f"tel.tyre_press_{p}_kpa", font=3))
    add("tel_pneus", "Pneus — temperatura e pressão",
        "Os quatro pneus em volta do carro: temperatura (azul frio / vermelho quente pelo alarme) e pressão.",
        ["corrida", "pneus"], lay("telemetry", [
            shift("shift", 8, 6, 304, 12, n=20),
            *tw2,
            {"id": "carro", "type": "rect", "x": 130, "y": 40, "w": 60, "h": 150, "radius": 22, "color": "#202020"},
            text("gear", 132, 70, 56, 90, font=6, bind="tel.gear", align="center", ph="-", bg="#202020"),
            text("vel", 111, 196, 98, 30, font=4, bind="tel.speed", align="center"),
        ]))
    add("tel_minimo", "Mínimo — marcha e LEDs",
        "Só o essencial para não tirar o olho da pista: LEDs de troca, marcha gigante e velocidade.",
        ["corrida", "simples"], lay("telemetry", [
            shift("shift", 8, 8, 304, 26, n=10, color=RED),
            text("gear", 40, 46, 240, 130, font=6, bind="tel.gear", align="center", ph="-"),
            text("vel", 40, 182, 240, 40, font=5, bind="tel.speed", align="center"),
        ]))

    # ------------------------------------------------------------------ spotify
    add("spotify_capa_grande", "Spotify — capa grande",
        "Capa centralizada em destaque com título e artista embaixo.",
        ["música"], lay("spotify", [
            {"id": "art", "type": "artwork", "x": 84, "y": 6, "w": 152, "h": 152, "radius": 8},
            text("clock", 8, 6, 70, 20, bind="clock.hm"),
            {"id": "link", "type": "link", "x": 292, "y": 6, "w": 20, "h": 20, "color": GREEN},
            {"id": "play", "type": "play", "x": 296, "y": 34, "w": 14, "h": 14, "color": GREEN, "color2": GREY},
            text("title", 8, 162, 304, 28, font=3, bind="media.title", align="center", scroll=True, ph="Nada tocando"),
            text("artist", 8, 190, 304, 20, font=2, color=GREY, bind="media.artist", align="center", scroll=True),
            {"id": "progress", "type": "progress", "x": 48, "y": 216, "w": 224, "h": 12, "color": GREEN,
             "color2": "#3E3E3E", "bind": "media.progress", "max": 1},
            text("pos", 4, 214, 42, 16, font=1, color=GREY, bind="media.pos", align="right"),
            text("dur", 274, 214, 42, 16, font=1, color=GREY, bind="media.dur"),
        ]))
    add("spotify_com_pc", "Spotify + uso do PC",
        "Tela de música com barras discretas de CPU e RAM embaixo.",
        ["música", "pc"], lay("spotify", [
            text("clock", 12, 5, 70, 20, bind="clock.hm"),
            {"id": "play", "type": "play", "x": 262, "y": 7, "w": 16, "h": 16, "color": GREEN, "color2": GREY},
            {"id": "link", "type": "link", "x": 288, "y": 5, "w": 20, "h": 20, "color": GREEN},
            {"id": "art", "type": "artwork", "x": 12, "y": 30, "w": 128, "h": 128, "radius": 6},
            {"id": "eq", "type": "eq", "x": 152, "y": 36, "w": 18, "h": 14, "color": GREEN, "color2": "#535353"},
            text("state", 176, 33, 132, 20, font=1, color=GREEN, bind="media.state_label"),
            text("title", 152, 58, 156, 30, font=3, bind="media.title", scroll=True, ph="Nada tocando"),
            text("artist", 152, 90, 156, 22, color=GREY, bind="media.artist", scroll=True),
            text("album", 152, 114, 156, 20, font=1, color=DIM, bind="media.album", scroll=True),
            {"id": "progress", "type": "progress", "x": 12, "y": 166, "w": 296, "h": 12, "color": GREEN,
             "color2": "#3E3E3E", "bind": "media.progress", "max": 1},
            text("pos", 12, 180, 70, 16, font=1, color=GREY, bind="media.pos"),
            text("dur", 238, 180, 70, 16, font=1, color=GREY, bind="media.dur", align="right"),
            text("cpu_l", 12, 202, 140, 14, font=1, color=DIM, tpl="CPU {hw.cpu}%"),
            bar("cpu_b", 12, 220, 140, 6, "hw.cpu", warn=90),
            text("ram_l", 168, 202, 140, 14, font=1, color=DIM, tpl="RAM {hw.ram}%"),
            bar("ram_b", 168, 220, 140, 6, "hw.ram", warn=90),
        ]))
    add("spotify_texto", "Spotify — só texto",
        "Sem capa: título grande, ideal para ler de longe.",
        ["música", "simples"], lay("spotify", [
            text("clock", 12, 8, 80, 22, font=3, bind="clock.hm"),
            {"id": "link", "type": "link", "x": 288, "y": 8, "w": 20, "h": 20, "color": GREEN},
            {"id": "eq", "type": "eq", "x": 12, "y": 60, "w": 22, "h": 18, "color": GREEN, "color2": "#535353"},
            text("state", 42, 60, 200, 20, font=1, color=GREEN, bind="media.state_label"),
            text("title", 12, 86, 296, 40, font=4, bind="media.title", scroll=True, ph="Nada tocando"),
            text("artist", 12, 130, 296, 30, font=3, color=GREY, bind="media.artist", scroll=True),
            {"id": "progress", "type": "progress", "x": 12, "y": 190, "w": 296, "h": 12, "color": GREEN,
             "color2": "#3E3E3E", "bind": "media.progress", "max": 1},
            text("pos", 12, 208, 70, 18, font=1, color=GREY, bind="media.pos"),
            text("dur", 238, 208, 70, 18, font=1, color=GREY, bind="media.remaining", align="right"),
        ]))

    # ------------------------------------------------------------------ hardware
    add("hw_quadros", "PC — quadros com alarme",
        "Uso do PC no estilo painel de injeção: cada quadro fica vermelho acima do limite.",
        ["pc", "injeção"], lay("hardware", [
            text("head", 12, 6, 160, 20, font=1, color=GREEN, tpl="DESEMPENHO"),
            text("clock", 200, 4, 80, 22, bind="clock.hm", align="right"),
            {"id": "link", "type": "link", "x": 288, "y": 4, "w": 20, "h": 20, "color": GREEN},
            tile("cpu", 8, 30, 148, 60, "CPU %", bind="hw.cpu", warn=90, font=5),
            tile("ram", 164, 30, 148, 60, "RAM %", bind="hw.ram", warn=90, font=5),
            tile("gpu", 8, 96, 98, 52, "GPU %", bind="hw.gpu", warn=95),
            tile("disk", 111, 96, 98, 52, "DISCO %", bind="hw.disk", warn=95),
            tile("bat", 214, 96, 98, 52, "BATERIA %", bind="hw.battery", low=15),
            tile("down", 8, 154, 148, 40, "DOWNLOAD", bind="hw.net_down", font=3),
            tile("up", 164, 154, 148, 40, "UPLOAD", bind="hw.net_up", font=3),
            tile("ramgb", 8, 198, 304, 36, "RAM EM USO", tpl="{hw.ram_used} / {hw.ram_total} GB", font=2),
        ]))
    add("hw_arcos", "PC — arcos",
        "CPU e RAM em arcos grandes, rede e bateria embaixo.",
        ["pc", "arco"], lay("hardware", [
            gauge("cpu", 8, 8, 150, bind="hw.cpu", warn=90, tpl="{hw.cpu}%", font=4, label="CPU", th=12),
            gauge("ram", 162, 8, 150, bind="hw.ram", warn=90, tpl="{hw.ram}%", font=4, label="RAM", th=12),
            text("net", 8, 168, 304, 20, font=1, color=GREY, tpl="Baixando {hw.net_down}  ·  Enviando {hw.net_up}", align="center"),
            text("bat", 8, 192, 304, 20, font=1, color=GREY, tpl="Bateria {hw.battery}% · {hw.power}", align="center"),
            text("clock", 8, 214, 304, 22, font=2, bind="clock.hm", align="center"),
        ]))

    # ------------------------------------------------------------------ relógio
    add("clock_musica", "Relógio + música",
        "Relógio grande com a música atual e a barra de progresso.",
        ["relógio", "música"], lay("clock", [
            {"id": "link", "type": "link", "x": 288, "y": 5, "w": 20, "h": 20, "color": GREEN},
            text("time", 0, 20, 320, 100, font=6, bind="clock.hm", align="center"),
            text("date", 0, 122, 320, 24, color=GREEN, bind="date.long", align="center"),
            {"id": "eq", "type": "eq", "x": 20, "y": 172, "w": 18, "h": 14, "color": GREEN, "color2": "#535353"},
            text("song", 46, 166, 260, 26, font=2, bind="media.oneline", scroll=True, ph="Nada tocando"),
            {"id": "progress", "type": "progress", "x": 20, "y": 204, "w": 280, "h": 10, "color": GREEN,
             "color2": "#3E3E3E", "bind": "media.progress", "max": 1},
        ]))
    add("clock_pc", "Relógio + PC",
        "Relógio com CPU, RAM e rede numa linha discreta.",
        ["relógio", "pc"], lay("clock", [
            {"id": "link", "type": "link", "x": 288, "y": 5, "w": 20, "h": 20, "color": GREEN},
            text("time", 0, 30, 320, 100, font=6, bind="clock.hm", align="center"),
            text("weekday", 0, 132, 320, 28, font=3, color=GREEN, bind="date.weekday", align="center"),
            text("date", 0, 162, 320, 22, color=GREY, bind="date.long", align="center"),
            text("pc", 8, 208, 304, 20, font=1, color=DIM, tpl="CPU {hw.cpu}%  ·  RAM {hw.ram}%  ·  Rede {hw.net_down}",
                 align="center"),
        ]))
    return P


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.json"):
        old.unlink()
    ps = presets()
    for p in ps:
        validate_layout(p["layout"])
        (OUT / f"{p['id']}.json").write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")
        size = len(json.dumps(p["layout"], ensure_ascii=False, separators=(",", ":")).encode())
        print(f"{p['id']:24} {p['layout']['screen']:10} {len(p['layout']['widgets']):2} elementos {size:5} B")
    return 0


if __name__ == "__main__":
    sys.exit(main())

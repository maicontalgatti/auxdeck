"""Renderizador de prévia (Pillow) que imita firmware/src/screens/renderer.cpp.

Usa a mesma especificação de layout, as mesmas chaves calculadas e a mesma
fonte/tamanhos do firmware (assets/fonts/fonts.json), por isso a prévia do
editor e o simulador ficam muito próximos do display real. Diferenças
conhecidas: suavização das bordas (Pillow x VLW) e decodificação JPEG.
"""

from __future__ import annotations

import json
import math
import time
from dataclasses import dataclass, field

from PIL import Image, ImageDraw, ImageFont

from .model import SCREEN_H, SCREEN_W, assets_dir

SCROLL_GAP = 48
SCROLL_PAUSE_MS = 1800
SCROLL_PX_PER_MS = 0.032
ALERT_COLOR = "#E22134"
LABEL_COLOR = "#9A9A9A"
WARN_COLOR = "#F59B23"
OFF_COLOR = "#535353"

WEEKDAYS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
WD_SHORT = ["SEG", "TER", "QUA", "QUI", "SEX", "SÁB", "DOM"]
MONTHS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
          "outubro", "novembro", "dezembro"]


def _rgb(c: str | None, default: str = "#FFFFFF") -> tuple[int, int, int]:
    c = c or default
    return int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)


_FONTS: dict[int, ImageFont.FreeTypeFont] = {}


def font(idx: int) -> ImageFont.FreeTypeFont:
    if idx not in _FONTS:
        spec = json.loads((assets_dir() / "fonts" / "fonts.json").read_text(encoding="utf-8"))
        f = spec["fonts"].get(str(idx)) or spec["fonts"]["2"]
        ft = ImageFont.truetype(str(assets_dir() / "fonts" / spec["file"]), f["size"])
        try:
            ft.set_variation_by_axes([f["weight"]])
        except OSError:
            pass
        _FONTS[idx] = ft
    return _FONTS[idx]


def fmt_time(ms: int, neg: bool = False) -> str:
    s = ms // 1000
    sign = "-" if neg else ""
    if s >= 3600:
        return f"{sign}{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}"
    return f"{sign}{s // 60}:{s % 60:02d}"


@dataclass
class SimValues:
    """Equivalente ao AppValues do firmware (main.cpp)."""

    store: dict[str, str] = field(default_factory=dict)
    media_has: bool = False
    playing: bool = False
    pos_ms: int = 0
    dur_ms: int = 0
    sync_at: float = field(default_factory=time.monotonic)
    link: str = "bt"                # bt | usb | off
    bonded: int = 1
    bt_name: str = "ESP32-Companion-1A2B"
    clock_valid: bool = True
    clock_offset_s: float = 0.0
    now: float = field(default_factory=time.monotonic)

    def set_media(self, msg: dict | None) -> None:
        for k in [k for k in self.store if k.startswith("media.")]:
            del self.store[k]
        if not msg or msg.get("type") == "media_clear":
            self.media_has = False
            self.playing = False
            return
        for key in ("title", "artist", "album", "source"):
            if msg.get(key):
                self.store[f"media.{key}"] = str(msg[key])
        self.media_has = True
        self.playing = bool(msg.get("playing"))
        self.store["media.playing"] = "1" if self.playing else "0"
        self.pos_ms = int(msg.get("position_ms") or 0)
        self.dur_ms = int(msg.get("duration_ms") or 0)
        self.sync_at = time.monotonic()

    def set_prefixed(self, prefix: str, msg: dict) -> None:
        for k, v in msg.items():
            if k == "type":
                continue
            key = prefix + k
            if v is None:
                self.store.pop(key, None)
            elif isinstance(v, bool):
                self.store[key] = "1" if v else "0"
            elif isinstance(v, int):
                self.store[key] = str(v)
            elif isinstance(v, float):
                self.store[key] = f"{v:.1f}" if abs(v) < 10 else f"{v:.0f}"
            else:
                self.store[key] = str(v)

    def media_pos(self) -> int | None:
        if not self.media_has:
            return None
        pos = self.pos_ms
        if self.playing and self.link != "off":
            pos += int((self.now - self.sync_at) * 1000)
        if self.dur_ms > 0:
            pos = min(pos, self.dur_ms)
        return max(0, pos)

    def str(self, key: str) -> str | None:
        if key.startswith(("clock.", "date.")):
            if not self.clock_valid:
                return None
            t = time.localtime(time.time() + self.clock_offset_s)
            return {
                "clock.hm": f"{t.tm_hour:02d}:{t.tm_min:02d}",
                "clock.hms": f"{t.tm_hour:02d}:{t.tm_min:02d}:{t.tm_sec:02d}",
                "date.dm": f"{t.tm_mday:02d}/{t.tm_mon:02d}",
                "date.full": f"{t.tm_mday:02d}/{t.tm_mon:02d}/{t.tm_year}",
                "date.weekday": WEEKDAYS[t.tm_wday],
                "date.wd_short": WD_SHORT[t.tm_wday],
                "date.long": f"{t.tm_mday} de {MONTHS[t.tm_mon - 1]}",
            }.get(key)
        if key == "media.pos":
            p = self.media_pos()
            return None if p is None else fmt_time(p)
        if key == "media.dur":
            return fmt_time(self.dur_ms) if self.media_has and self.dur_ms > 0 else None
        if key == "media.remaining":
            p = self.media_pos()
            return None if p is None or self.dur_ms <= 0 else fmt_time(self.dur_ms - p, True)
        if key == "media.state_label":
            return None if not self.media_has else ("TOCANDO" if self.playing else "PAUSADO")
        if key == "media.oneline":
            t, a = self.store.get("media.title"), self.store.get("media.artist")
            return None if not t else (f"{t} · {a}" if a else t)
        on = self.link != "off"
        if key == "link.state":
            return self.link
        if key == "link.name":
            return {"bt": "Bluetooth", "usb": "USB"}.get(self.link, "Desconectado")
        if key == "link.status":
            if on:
                return f"Conectado via {'Bluetooth' if self.link == 'bt' else 'USB'}"
            if self.bonded == 0:
                return f"Pareie no Windows: {self.bt_name}"
            return "Desconectado — aguardando o computador"
        if key == "link.hint":
            if on:
                return None
            return f"Pareie: {self.bt_name}" if self.bonded == 0 else "Aguardando o computador"
        if key == "bt.name":
            return self.bt_name
        return self.store.get(key)

    def num(self, key: str) -> float | None:
        if key == "media.progress":
            p = self.media_pos()
            if p is None or self.dur_ms <= 0:
                return None
            return p / self.dur_ms
        v = self.store.get(key)
        try:
            return float(v) if v is not None else None
        except ValueError:
            return None


def expand_template(tpl: str, values: SimValues) -> str:
    out, i = [], 0
    while i < len(tpl):
        if tpl[i] == "{":
            end = tpl.find("}", i)
            if end != -1 and end - i - 1 < 24:
                v = values.str(tpl[i + 1:end])
                out.append(v if v else "--")
                i = end + 1
                continue
        out.append(tpl[i])
        i += 1
    return "".join(out)


class PreviewRenderer:
    def __init__(self):
        self._scroll_t0: dict[str, tuple[str, float]] = {}

    def render(self, layout: dict, values: SimValues, artwork: Image.Image | None = None,
               now: float | None = None) -> Image.Image:
        now = time.monotonic() if now is None else now
        values.now = now
        img = Image.new("RGB", (SCREEN_W, SCREEN_H), _rgb(layout.get("bg"), "#000000"))
        draw = ImageDraw.Draw(img)
        for i, w in enumerate(layout.get("widgets", [])):
            if not w.get("visible", True):
                continue
            t = w.get("type")
            if t == "text":
                self._text(img, w, values, now, layout, i)
            elif t in ("progress", "bar"):
                self._bar(draw, w, values, layout)
            elif t == "rect":
                draw.rounded_rectangle(self._box(w), w.get("radius", 0), fill=_rgb(w.get("color")))
            elif t == "artwork":
                self._artwork(img, draw, w, artwork)
            elif t == "tile":
                self._tile(img, w, values, layout)
            elif t == "gauge":
                self._gauge(img, draw, w, values, layout)
            elif t == "shift":
                self._shift(draw, w, values, now, layout)
            else:
                self._icon(draw, w, values, now, layout)
        return img

    @staticmethod
    def _box(w):
        return (w["x"], w["y"], w["x"] + w["w"] - 1, w["y"] + w["h"] - 1)

    def _text(self, img, w, values, now, layout, idx):
        text = expand_template(w["text"], values) if w.get("text") else (values.str(w.get("bind", "")) or "")
        if not text and w.get("placeholder"):
            text = w["placeholder"]
        f = font(w.get("font", 2))
        bg = _rgb(w.get("bg") or layout.get("bg"), "#000000")
        fg = _rgb(w.get("color"))
        tw = int(round(f.getlength(text)))
        box = Image.new("RGB", (w["w"], w["h"]), bg)
        d = ImageDraw.Draw(box)
        cy = w["h"] // 2
        key = f"{idx}:{w.get('id', '')}"
        prev = self._scroll_t0.get(key)
        if prev is None or prev[0] != text:
            self._scroll_t0[key] = (text, now)
        t0 = self._scroll_t0[key][1]
        overflow = tw > w["w"]
        if overflow and w.get("scroll"):
            cycle = tw + SCROLL_GAP
            cycle_ms = SCROLL_PAUSE_MS + cycle / SCROLL_PX_PER_MS
            el = ((now - t0) * 1000) % cycle_ms
            off = 0 if el < SCROLL_PAUSE_MS else int((el - SCROLL_PAUSE_MS) * SCROLL_PX_PER_MS)
            off = 0 if off >= cycle else off
            d.text((-off, cy), text, font=f, fill=fg, anchor="lm")
            if off > 0:
                d.text((-off + cycle, cy), text, font=f, fill=fg, anchor="lm")
        else:
            if overflow:
                while text and f.getlength(text + "...") > w["w"]:
                    text = text[:-1]
                text += "..."
            align = w.get("align", "left")
            if align == "center":
                d.text((w["w"] // 2, cy), text, font=f, fill=fg, anchor="mm")
            elif align == "right":
                d.text((w["w"] - 1, cy), text, font=f, fill=fg, anchor="rm")
            else:
                d.text((0, cy), text, font=f, fill=fg, anchor="lm")
        img.paste(box, (w["x"], w["y"]))

    def _bar(self, draw, w, values, layout):
        v = values.num(w.get("bind", ""))
        has = v is not None
        mx = w.get("max", 100)
        frac = max(0.0, min(1.0, (v or 0) / mx)) if has else 0.0
        warn = has and w.get("warn", -1) >= 0 and v >= w["warn"]
        track = _rgb(w.get("color2"), "#1DB954")
        fg = _rgb(WARN_COLOR if warn else w.get("color"))
        x, y, ww, hh = w["x"], w["y"], w["w"], w["h"]
        draw.rectangle((x, y, x + ww - 1, y + hh - 1), fill=_rgb(w.get("bg") or layout.get("bg"), "#000000"))
        if w["type"] == "progress":
            t = 4 if hh >= 8 else hh
            ty = y + (hh - t) // 2
            r = hh // 2 if hh >= 8 else 0
            x0, x1 = x + r, x + ww - r
            fx = x0 + round(frac * (x1 - x0))
            draw.rounded_rectangle((x0, ty, x1 - 1, ty + t - 1), t // 2, fill=track)
            if has and fx > x0:
                draw.rounded_rectangle((x0, ty, fx - 1, ty + t - 1), t // 2, fill=fg)
            if r and has:
                cy = y + hh // 2
                draw.ellipse((fx - r + 1, cy - r + 1, fx + r - 1, cy + r - 1), fill=(255, 255, 255))
        else:
            rad = w.get("radius", 0)
            draw.rounded_rectangle((x, y, x + ww - 1, y + hh - 1), rad, fill=track)
            fill = round(frac * ww)
            if fill > 0:
                draw.rounded_rectangle((x, y, x + fill - 1, y + hh - 1), rad, fill=fg)

    # --- elementos de painel de injeção (espelham renderer.cpp) ---------------------
    @staticmethod
    def _wtext(w, values) -> str:
        if w.get("text"):
            return expand_template(w["text"], values)
        v = values.str(w.get("bind", "")) if w.get("bind") else None
        return v if v else (w.get("placeholder") or "--")

    @staticmethod
    def _alarm(w, values) -> bool:
        v = values.num(w.get("bind", "")) if w.get("bind") else None
        if v is None:
            return False
        warn, low = w.get("warn", -1), w.get("low")
        return (warn >= 0 and v >= warn) or (low is not None and v < low)

    def _tile(self, img, w, values, layout):
        text = self._wtext(w, values)
        alarm = self._alarm(w, values)
        page = _rgb(layout.get("bg"), "#000000")
        box = _rgb(w.get("bg") or layout.get("bg"), "#000000")
        alert = _rgb(w.get("color2"), ALERT_COLOR) if w.get("color2") else _rgb(ALERT_COLOR)
        fg = alert if alarm else _rgb(w.get("color"))
        ww, hh, r = w["w"], w["h"], w.get("radius", 0)
        tile = Image.new("RGB", (ww, hh), page)
        d = ImageDraw.Draw(tile)
        d.rounded_rectangle((0, 0, ww - 1, hh - 1), r, fill=alert if alarm else box)
        if alarm:
            d.rounded_rectangle((2, 2, ww - 3, hh - 3), max(0, r - 2), fill=box)
        label = w.get("label")
        if label:
            d.text((8, 5), label, font=font(1), fill=alert if alarm else _rgb(LABEL_COLOR), anchor="lt")
        cy = (hh + 14) // 2 if label else hh // 2
        f = font(w.get("font", 2))
        align = w.get("align", "left")
        if align == "left":
            d.text((8, cy), text, font=f, fill=fg, anchor="lm")
        elif align == "right":
            d.text((ww - 8, cy), text, font=f, fill=fg, anchor="rm")
        else:
            d.text((ww // 2, cy), text, font=f, fill=fg, anchor="mm")
        img.paste(tile, (w["x"], w["y"]))

    def _gauge(self, img, draw, w, values, layout):
        v = values.num(w.get("bind", ""))
        has = v is not None
        frac = max(0.0, min(1.0, v / w.get("max", 100))) if has else 0.0
        warn = has and w.get("warn", -1) >= 0 and v >= w["warn"]
        ang = round(frac * 270)
        x, y, ww, hh = w["x"], w["y"], w["w"], w["h"]
        bg = _rgb(w.get("bg") or layout.get("bg"), "#000000")
        draw.rectangle((x, y, x + ww - 1, y + hh - 1), fill=bg)
        r1 = min(ww, hh) // 2 - 1
        th = w.get("radius") or max(4, r1 // 6)
        cx, cy = x + ww // 2, y + hh // 2
        bbox = (cx - r1, cy - r1, cx + r1, cy + r1)
        draw.arc(bbox, 135, 405, fill=_rgb(w.get("color2"), "#1DB954"), width=th)
        if ang > 0:
            draw.arc(bbox, 135, 135 + ang, fill=_rgb(WARN_COLOR if warn else w.get("color")), width=th)
        if w.get("text") or w.get("label"):
            r0 = r1 - th
            ih = int(r0 * 1.1)
            if w.get("text"):
                draw.text((cx, cy - (6 if w.get("label") else 0)), self._wtext(w, values), font=font(w.get("font", 2)),
                          fill=_rgb(WARN_COLOR if warn else "#FFFFFF"), anchor="mm")
            if w.get("label"):
                draw.text((cx, cy - ih // 2 + ih - 2), w["label"], font=font(1), fill=_rgb(LABEL_COLOR), anchor="mb")

    def _shift(self, draw, w, values, now, layout):
        v = values.num(w.get("bind", ""))
        mx = w.get("max", 100)
        start = w["low"] if w.get("low") is not None else mx * 0.6
        end = w["warn"] if w.get("warn", -1) >= 0 else mx * 0.95
        n = w.get("n", 10)
        flash = v is not None and v >= end
        lit = 0
        if v is not None and not flash and v >= start:
            step = (end - start) / n if n > 1 else (end - start)
            lit = min(n, 1 + int((v - start) / (step if step > 0 else 1)))
        on = flash and int(now * 1000 / 60) % 2 == 0
        x, y, ww, hh = w["x"], w["y"], w["w"], w["h"]
        draw.rectangle((x, y, x + ww - 1, y + hh - 1), fill=_rgb(w.get("bg") or layout.get("bg"), "#000000"))
        gap = 3
        sw = max(2, (ww - gap * (n - 1)) // n)
        off = _rgb(w.get("color2"), "#1DB954")
        for i in range(n):
            c = off
            if flash:
                c = _rgb(w.get("color")) if on else off
            elif i < lit:
                c = _rgb("#22C55E") if i < n * 5 // 10 else (_rgb("#FACC15") if i < n * 8 // 10 else _rgb(ALERT_COLOR))
            sx = x + i * (sw + gap)
            draw.rounded_rectangle((sx, y, sx + sw - 1, y + hh - 1), w.get("radius", 0), fill=c)

    def _artwork(self, img, draw, w, artwork):
        x, y, ww, hh = w["x"], w["y"], w["w"], w["h"]
        if artwork is not None:
            img.paste(artwork.convert("RGB").resize((ww, hh)), (x, y))
            return
        draw.rounded_rectangle((x, y, x + ww - 1, y + hh - 1), w.get("radius") or 6, fill=(0x28, 0x28, 0x28))
        cx, cy, u = x + ww // 2, y + hh // 2, min(ww, hh) // 10
        c = (0x53, 0x53, 0x53)
        r = u + u // 2
        draw.ellipse((cx - u - r, cy + 2 * u - r, cx - u + r, cy + 2 * u + r), fill=c)
        draw.rectangle((cx + u // 2, cy - 3 * u, cx + u // 2 + u // 2, cy + 2 * u), fill=c)
        draw.polygon([(cx + u, cy - 3 * u), (cx + u, cy - u), (cx + 3 * u, cy - 2 * u)], fill=c)

    def _icon(self, draw, w, values, now, layout):
        x, y, ww, hh = w["x"], w["y"], w["w"], w["h"]
        bg = _rgb(w.get("bg") or layout.get("bg"), "#000000")
        fg, dim = _rgb(w.get("color")), _rgb(w.get("color2"), "#1DB954")
        draw.rectangle((x, y, x + ww - 1, y + hh - 1), fill=bg)
        cx, cy = x + ww // 2, y + hh // 2
        playing = values.str("media.playing") == "1"
        t = w["type"]
        if t == "link":
            link = values.str("link.state")
            c = fg if link in ("bt", "usb") else _rgb(OFF_COLOR)
            if link == "usb":
                draw.text((cx, cy), "USB", font=font(1), fill=c, anchor="mm")
            else:
                h = hh - 2
                hh2, q = h // 2, h // 4
                for dx in (0, 1):
                    draw.line([(cx + dx, cy - hh2), (cx + dx, cy + hh2)], fill=c)
                draw.line([(cx, cy - hh2), (cx + q, cy - q), (cx - q, cy + q)], fill=c)
                draw.line([(cx, cy + hh2), (cx + q, cy + q), (cx - q, cy - q)], fill=c)
                if link != "bt":
                    draw.line([(cx - hh // 2, cy + hh // 2 - 1), (cx + hh // 2, cy - hh // 2 + 1)], fill=(0xE2, 0x21, 0x34))
        elif t == "play":
            r = min(ww, hh) // 2 - 1
            if playing:
                draw.polygon([(cx - r // 2, cy - r), (cx - r // 2, cy + r), (cx + r, cy)], fill=fg)
            else:
                bw = max(2, r // 2)
                for sx in (cx - r // 2, cx + r // 2):
                    draw.rectangle((sx - bw // 2, cy - r, sx - bw // 2 + bw - 1, cy + r - 1), fill=dim)
        elif t == "eq":
            bars = 4
            gap = ww // (bars * 3)
            bw = (ww - gap * (bars - 1)) // bars
            frame = int(now * 1000 / 70) if playing else -1
            for i in range(bars):
                if frame < 0:
                    hgt = 0.18
                else:
                    tt = frame * 0.38
                    hgt = 0.35 + 0.3 * math.sin(tt + i * 1.7) + 0.25 * math.sin(tt * 1.9 + i * 0.9)
                    hgt = max(0.15, min(1.0, hgt))
                bh = int(hgt * hh)
                bx = x + i * (bw + gap)
                draw.rectangle((bx, y + hh - bh, bx + bw - 1, y + hh - 1), fill=dim if frame < 0 else fg)
        elif t == "pulse":
            frame = int(now * 1000 / 50) % 80
            ph = (1 - math.cos(frame * 2 * math.pi / 80)) / 2
            rmax = min(ww, hh) // 2 - 1
            r = int(rmax * (0.35 + 0.65 * ph))
            k = 0.4 + 0.6 * ph
            col = tuple(int(c * k) for c in fg)
            draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col)


VOL_RECT = (60, 186, 200, 44)  # mesmo lugar do aviso do firmware (main.cpp: VOL_X..VOL_H)


def draw_volume_toast(img: Image.Image, pct: int, muted: bool) -> None:
    """Desenha o aviso de volume igual ao do firmware (drawVolumeToast)."""
    from PIL import ImageDraw

    x, y, w, h = VOL_RECT
    d = ImageDraw.Draw(img)
    d.rectangle((x, y, x + w - 1, y + h - 1), fill="#000000")
    d.rounded_rectangle((x, y, x + w - 1, y + h - 1), 10, fill="#282828")
    ic = "#7A7A7A" if muted else "#FFFFFF"
    d.rectangle((x + 14, y + 17, x + 19, y + 26), fill=ic)
    d.polygon([(x + 18, y + 22), (x + 28, y + 12), (x + 28, y + 32)], fill=ic)
    if muted:
        d.line((x + 31, y + 16, x + 39, y + 28), fill="#E5484D")
        d.line((x + 31, y + 28, x + 39, y + 16), fill="#E5484D")
    elif pct > 0:
        d.arc((x + 21, y + 15, x + 35, y + 29), 300, 60, fill=ic)
        if pct > 50:
            d.arc((x + 16, y + 10, x + 40, y + 34), 300, 60, fill=ic)
    bx, bw, by = x + 48, 100, y + 20
    d.rounded_rectangle((bx, by, bx + bw - 1, by + 4), 2, fill="#4D4D4D")
    fill = 0 if muted else pct * bw // 100
    if fill > 0:
        d.rounded_rectangle((bx, by, bx + fill - 1, by + 4), 2, fill="#1DB954")
    txt = "Mudo" if muted else f"{pct}%"
    d.text((x + w - 12, y + h // 2), txt, font=font(2), fill=ic, anchor="rm")

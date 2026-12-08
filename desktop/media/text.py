"""Normalização de textos antes de enviar ao display.

As fontes do firmware cobrem ASCII + Latin-1 (acentos do português, espanhol,
francês, alemão...). Caracteres fora disso são decompostos (NFKD) e, se ainda
assim não forem suportados, trocados por '?'. Nunca inventa conteúdo: apenas
adapta a grafia ao que o display consegue desenhar.
"""

from __future__ import annotations

import unicodedata

MAX_TEXT_BYTES = 120   # igual a MAX_VALUE_LEN-1 do firmware (UTF-8)

# Caracteres além do Latin-1 incluídos nas fontes (assets/fonts/fonts.json "extras").
EXTRAS = set("…•–—‘’“”€")

_REPLACEMENTS = {
    "‚": ",", " ": " ", "™": "TM", "Œ": "OE", "œ": "oe",
    "Š": "S", "š": "s", "Ž": "Z", "ž": "z", "Ÿ": "Y",
    "′": "'", "″": '"',
}


def _supported(ch: str) -> bool:
    o = ord(ch)
    return 0x20 <= o <= 0x7E or 0xA1 <= o <= 0xFF or ch in EXTRAS


def display_text(value: str | None, max_bytes: int = MAX_TEXT_BYTES) -> str:
    if not value:
        return ""
    s = unicodedata.normalize("NFC", str(value))
    out: list[str] = []
    for ch in s:
        if _supported(ch):
            out.append(ch)
            continue
        if ch in _REPLACEMENTS:
            out.append(_REPLACEMENTS[ch])
            continue
        if ch in "\t\r\n":
            out.append(" ")
            continue
        if unicodedata.category(ch)[0] == "C":   # controle/formatação: descarta
            continue
        base = "".join(c for c in unicodedata.normalize("NFKD", ch) if _supported(c))
        if base:
            out.append(base)
        elif unicodedata.category(ch) in ("So", "Sk", "Mn"):  # emoji, símbolos
            continue
        else:
            out.append("?")
    text = " ".join("".join(out).split())
    return truncate_utf8(text, max_bytes)


def truncate_utf8(text: str, max_bytes: int) -> str:
    raw = text.encode("utf-8")
    if len(raw) <= max_bytes:
        return text
    cut = raw[: max_bytes - 3]
    while cut and (cut[-1] & 0xC0) == 0x80:   # não parte um caractere ao meio
        cut = cut[:-1]
    if cut and cut[-1] >= 0xC0:
        cut = cut[:-1]
    return cut.decode("utf-8", errors="ignore").rstrip() + "..."

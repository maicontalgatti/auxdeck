"""Modelo normalizado de telemetria de jogos (portado do projeto dash-jogos / ShiftLight).

Um campo ausente de `Frame.values` é INDISPONÍVEL: nunca preencha com zero um dado que o
jogo não fornece. A lista de campos vem de `fields.py` (gerado no dash-jogos, IDs estáveis).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from desktop.games.fields import ENUMS, FIELD_BY_KEY, FIELDS, STRINGS  # noqa: F401

STRING_KEYS = [s["key"] for s in STRINGS]


@dataclass
class Frame:
    values: dict[str, float] = field(default_factory=dict)
    strings: dict[str, str] = field(default_factory=dict)
    source: str = ""
    timestamp: float = 0.0

    def get(self, key: str, default: float | None = None) -> float | None:
        return self.values.get(key, default)

    def set(self, key: str, value: float | int | bool | None) -> None:
        if key not in FIELD_BY_KEY:
            raise KeyError(f"campo desconhecido: {key}")
        if value is None:
            self.values.pop(key, None)
            return
        v = float(value)
        if math.isnan(v) or math.isinf(v):
            self.values.pop(key, None)
            return
        self.values[key] = v

    def copy(self) -> "Frame":
        return Frame(dict(self.values), dict(self.strings), self.source, self.timestamp)

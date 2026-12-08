"""Detecção de processos em execução (somente leitura, sem interagir com os jogos)."""
from __future__ import annotations

import time

try:
    import psutil
except ImportError:  # pragma: no cover
    psutil = None

_cache: tuple[float, set[str]] = (0.0, set())


def running_process_names(max_age: float = 2.0) -> set[str]:
    global _cache
    now = time.monotonic()
    if now - _cache[0] < max_age:
        return _cache[1]
    names: set[str] = set()
    if psutil is not None:
        for p in psutil.process_iter(["name"]):
            n = p.info.get("name")
            if n:
                names.add(n.lower())
    _cache = (now, names)
    return names


def any_running(candidates: tuple[str, ...]) -> bool:
    if not candidates:
        return False
    names = running_process_names()
    return any(c.lower() in names for c in candidates)

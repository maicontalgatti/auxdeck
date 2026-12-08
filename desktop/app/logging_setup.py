"""Logs locais rotativos (%LOCALAPPDATA%\\ESP32DesktopCompanion\\logs) + buffer para a UI."""

from __future__ import annotations

import collections
import logging
import logging.handlers

from .paths import log_dir


class MemoryHandler(logging.Handler):
    def __init__(self, capacity: int = 500):
        super().__init__()
        self.lines: collections.deque[str] = collections.deque(maxlen=capacity)
        self.listeners = []

    def emit(self, record: logging.LogRecord) -> None:
        line = self.format(record)
        self.lines.append(line)
        for cb in list(self.listeners):
            try:
                cb(line)
            except Exception:
                pass


memory_handler = MemoryHandler()


def setup(debug: bool = False) -> str:
    path = log_dir() / "app.log"
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S")
    fh = logging.handlers.RotatingFileHandler(path, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    fh.setFormatter(fmt)
    memory_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%H:%M:%S"))
    root = logging.getLogger()
    root.setLevel(logging.DEBUG if debug else logging.INFO)
    root.addHandler(fh)
    root.addHandler(memory_handler)
    return str(path)

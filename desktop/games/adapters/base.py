from __future__ import annotations

import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from desktop.games.model import Frame


@dataclass
class AdapterInfo:
    id: str
    name: str
    method: str                     # "shared_memory" | "udp" | "sdk" | "simulator" | "playback"
    platforms: tuple[str, ...]      # ("windows",) / ("windows", "linux")
    status: str                     # implementado | simulado | testado | pendente
    rate_hz: str = ""
    setup: str = ""                 # configuração necessária no jogo
    notes: str = ""
    process_names: tuple[str, ...] = ()
    fields: tuple[str, ...] = field(default_factory=tuple)


class Adapter(ABC):
    """Contrato de um adaptador. Não pode bloquear: read() devolve o quadro mais recente ou None."""

    info: AdapterInfo

    @property
    def id(self) -> str:
        return self.info.id

    def supported_here(self) -> bool:
        plat = "windows" if sys.platform == "win32" else ("linux" if sys.platform.startswith("linux") else "mac")
        return plat in self.info.platforms

    @abstractmethod
    def probe(self) -> bool:
        """Barato: o jogo parece estar ativo/produzindo dados?"""

    def open(self) -> None:  # noqa: B027
        pass

    @abstractmethod
    def read(self) -> Frame | None:
        """Quadro normalizado mais recente, ou None se não houver dados novos."""

    def close(self) -> None:  # noqa: B027
        pass

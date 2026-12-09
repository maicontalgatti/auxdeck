from __future__ import annotations

import logging
import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from desktop.games.model import Frame

log = logging.getLogger(__name__)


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

    # -- diagnóstico -----------------------------------------------------------------------------
    def snapshot(self) -> dict[str, bytes] | None:
        """Cópia crua (anonimizada) das memórias que este adaptador lê, para gravar um diagnóstico.
        None = jogo sem memória aberta (ou adaptador sem suporte)."""
        return None

    def load_snapshot(self, regions: dict[str, bytes]) -> None:
        """Passa a ler de uma cópia gravada por `snapshot()` (reprodução offline)."""
        raise NotImplementedError

    def mapping_status(self) -> dict:
        """Para o diagnóstico: quais memórias abriram e com que tamanho."""
        return {}

    def waiting_hint(self) -> str | None:
        """Processo do jogo aberto mas sem dados: o que o usuário precisa ajustar (None = nada a dizer)."""
        return None

    # -- jogo pausado ----------------------------------------------------------------------
    HOLD_EVERY_S = 0.5
    _held: Frame | None = None
    _held_t: float = 0.0
    _holding: bool = False

    def _fresh(self, frame: Frame) -> Frame:
        """Registra um quadro novo (com dados que mudaram) e o devolve."""
        import time
        if self._holding:
            self._holding = False
            log.info("%s: jogo retomado", self.info.name)
        self._held, self._held_t = frame, time.monotonic()
        return frame

    def _hold(self) -> Frame | None:
        """Sem dados novos (jogo pausado, no menu ou em replay): repete o último quadro a cada 0,5 s enquanto
        o processo do jogo seguir aberto, para o serviço não dar o jogo por encerrado."""
        import time

        from .procs import any_running
        now = time.monotonic()
        if self._held is None or now - self._held_t < self.HOLD_EVERY_S:
            return None
        if not any_running(self.info.process_names):
            return None
        if not self._holding:  # só registra no log; o painel segue mostrando o último quadro
            self._holding = True
            log.info("%s: jogo pausado ou no menu (mantendo o último quadro)", self.info.name)
        self._held_t = now
        return self._held.copy()

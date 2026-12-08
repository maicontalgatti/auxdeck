"""Converte o estado de mídia em mensagens do protocolo e prepara as capas."""

from __future__ import annotations

import logging
import threading
from typing import Callable

from desktop.communication import protocol as P

from .artwork import PreparedArtwork, prepare_artwork
from .base import MediaState, friendly_source
from .text import display_text

log = logging.getLogger(__name__)


def media_message(state: MediaState | None, art: PreparedArtwork | None) -> dict:
    if state is None:
        return {"type": "media_clear"}
    msg: dict = {"type": "media", "playing": bool(state.playing),
                 "source": friendly_source(state.source_app)}
    # Só envia o que a sessão informou: nada é inventado.
    for key, val in (("title", state.title), ("artist", state.artist), ("album", state.album)):
        if val:
            msg[key] = display_text(val)
    pos = state.position_now()
    if pos is not None:
        msg["position_ms"] = int(pos)
    if state.duration_ms:
        msg["duration_ms"] = int(state.duration_ms)
    if art is not None:
        msg["artwork_id"] = P.art_id_to_str(art.art_id)
    return msg


class MediaBridge:
    """Recebe estados da fonte de mídia e alimenta o DeviceLink.

    A capa é convertida uma vez por faixa (cache pelo hash dos bytes originais).
    """

    def __init__(self, link, art_size: tuple[int, int] = (144, 144),
                 on_state: Callable[[MediaState | None, PreparedArtwork | None], None] | None = None):
        self.link = link
        self.art_size = art_size
        self.on_state = on_state
        self._lock = threading.Lock()
        self._art_cache: dict[tuple[str, tuple[int, int]], PreparedArtwork] = {}
        self.state: MediaState | None = None
        self.art: PreparedArtwork | None = None

    def set_art_size(self, size: tuple[int, int]) -> None:
        self.art_size = size
        self.update(self.state)

    def _prepare(self, state: MediaState) -> PreparedArtwork | None:
        if not state.artwork or not state.artwork_key:
            return None
        key = (state.artwork_key, self.art_size)
        art = self._art_cache.get(key)
        if art is None:
            try:
                art = prepare_artwork(state.artwork, self.art_size)
            except Exception as exc:
                log.warning("capa ignorada (formato inválido?): %s", exc)
                return None
            self._art_cache[key] = art
            while len(self._art_cache) > 16:
                self._art_cache.pop(next(iter(self._art_cache)))
        return art

    def update(self, state: MediaState | None) -> None:
        with self._lock:
            art = self._prepare(state) if state else None
            self.state, self.art = state, art
            if art is not None:
                self.link.add_artwork(art)
            # função: o enlace recalcula a posição a cada (re)envio
            self.link.set_media(lambda s=state, a=art: media_message(s, a))
        if self.on_state:
            self.on_state(state, art)

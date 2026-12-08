"""Modelo de dados de mídia, independente da fonte (GSMTC, simulador, testes)."""

from __future__ import annotations

import time
from dataclasses import dataclass, field, replace
from typing import Callable, Protocol


@dataclass
class MediaState:
    """Estado da reprodução tal como a fonte informou. Campos ausentes = None.

    ``position_ms`` vale no instante ``position_at`` (relógio monotônico, s).
    Nada é inventado: se a sessão não informa duração, ``duration_ms`` é None.
    """

    source_app: str = ""
    title: str | None = None
    artist: str | None = None
    album: str | None = None
    duration_ms: int | None = None
    position_ms: int | None = None
    position_at: float = field(default_factory=time.monotonic)
    playing: bool = False
    artwork: bytes | None = None          # bytes originais (PNG/JPEG) da sessão
    artwork_key: str | None = None        # identifica a capa sem comparar bytes

    def track_key(self) -> tuple:
        return (self.source_app, self.title, self.artist, self.album)

    def position_now(self, now: float | None = None) -> int | None:
        if self.position_ms is None:
            return None
        pos = self.position_ms
        if self.playing:
            pos += int(((now if now is not None else time.monotonic()) - self.position_at) * 1000)
        if self.duration_ms:
            pos = min(pos, self.duration_ms)
        return max(0, pos)

    def copy(self, **changes) -> "MediaState":
        return replace(self, **changes)


class MediaProvider(Protocol):
    """Fonte de mídia. Implementações: GsmtcProvider (Windows) e FakeProvider."""

    name: str

    def start(self, on_change: Callable[[MediaState | None], None]) -> None: ...

    def stop(self) -> None: ...


# Preferência de sessões. A primeira regra que casar com o AUMID da sessão vence.
# Spotify Desktop clássico: "Spotify.exe"; versão da Microsoft Store:
# "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify". Novos players entram aqui.
DEFAULT_SOURCE_PRIORITY: list[str] = ["spotify"]
KNOWN_SOURCES: dict[str, str] = {
    "spotify": "Spotify",
    "deezer": "Deezer",
    "chrome": "Google Chrome",
    "msedge": "Microsoft Edge",
    "firefox": "Firefox",
    "zunemusic": "Media Player",
    "applemusic": "Apple Music",
    "vlc": "VLC",
}


def friendly_source(aumid: str) -> str:
    low = aumid.lower()
    for key, name in KNOWN_SOURCES.items():
        if key in low:
            return name
    return aumid.split("!")[-1].removesuffix(".exe") or aumid


def choose_session(aumids: list[str], priority: list[str], allow_others: bool,
                   playing: dict[str, bool] | None = None) -> str | None:
    """Escolhe a sessão a exibir.

    1. Primeira sessão cujo AUMID contém um termo de ``priority`` (na ordem da lista),
       preferindo a que está tocando.
    2. Se ``allow_others``: qualquer sessão tocando; senão, nenhuma.
    """
    playing = playing or {}
    for term in priority:
        matches = [a for a in aumids if term.lower() in a.lower()]
        if matches:
            matches.sort(key=lambda a: not playing.get(a, False))
            return matches[0]
    if allow_others:
        tocando = [a for a in aumids if playing.get(a)]
        if tocando:
            return tocando[0]
    return None

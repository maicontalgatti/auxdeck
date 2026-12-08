"""Captura de mídia pela API do Windows (GlobalSystemMediaTransportControlsSessionManager).

Não usa API do Spotify, credenciais, rede nem scraping: lê apenas o que o player
publica para o Windows (o mesmo que aparece no controle de volume/mídia).

Roda num thread próprio com um loop asyncio. Consulta a sessão a cada
``poll_interval`` segundos (eventos WinRT entre threads são pouco confiáveis no
Python e o custo de uma consulta é desprezível) e só notifica quando algo muda.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import hashlib
import logging
import threading
import time
from typing import Callable

from .base import DEFAULT_SOURCE_PRIORITY, MediaState, choose_session

log = logging.getLogger(__name__)

# PlaybackStatus do WinRT: 0 fechado, 1 aberto, 2 mudando, 3 parado, 4 tocando, 5 pausado
_PLAYING = 4

try:  # importação tardia: permite rodar testes fora do Windows
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as _Manager,
    )
    from winrt.windows.storage.streams import Buffer, DataReader, InputStreamOptions

    WINRT_AVAILABLE = True
except Exception:  # pragma: no cover - depende do SO
    WINRT_AVAILABLE = False


def _td_ms(value) -> int | None:
    if value is None:
        return None
    if isinstance(value, dt.timedelta):
        return int(value.total_seconds() * 1000)
    try:  # versões antigas do pywinrt devolvem TimeSpan com .duration (100 ns)
        return int(value.duration / 10_000)
    except Exception:
        return None


class GsmtcProvider:
    name = "windows-gsmtc"

    def __init__(self, priority: list[str] | None = None, allow_others: bool = False,
                 poll_interval: float = 1.0, artwork_max_bytes: int = 4 * 1024 * 1024):
        self.priority = list(priority or DEFAULT_SOURCE_PRIORITY)
        self.allow_others = allow_others
        self.poll_interval = poll_interval
        self.artwork_max_bytes = artwork_max_bytes
        self._on_change: Callable[[MediaState | None], None] | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._last: MediaState | None = None
        self._last_sig = None
        self._art_cache: tuple[tuple, bytes | None, str | None] | None = None
        self.last_error: str | None = None

    # -- ciclo de vida --------------------------------------------------------
    def start(self, on_change: Callable[[MediaState | None], None]) -> None:
        if not WINRT_AVAILABLE:
            raise RuntimeError("WinRT indisponível: instale winrt-Windows.Media.Control")
        self._on_change = on_change
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="gsmtc", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)

    def _run(self) -> None:
        asyncio.run(self._loop())

    async def _loop(self) -> None:
        manager = None
        while not self._stop.is_set():
            try:
                if manager is None:
                    manager = await _Manager.request_async()
                state = await self._read(manager)
                self.last_error = None
                self._publish(state)
            except Exception as exc:  # sessão fechou no meio da leitura, etc.
                self.last_error = str(exc)
                log.debug("GSMTC: falha na leitura: %s", exc)
                manager = None
            await asyncio.sleep(self.poll_interval)

    # -- leitura --------------------------------------------------------------
    async def _read(self, manager) -> MediaState | None:
        sessions = {s.source_app_user_model_id: s for s in manager.get_sessions()}
        playing = {}
        for aumid, s in sessions.items():
            try:
                playing[aumid] = s.get_playback_info().playback_status == _PLAYING
            except Exception:
                playing[aumid] = False
        chosen = choose_session(list(sessions), self.priority, self.allow_others, playing)
        if chosen is None:
            return None
        s = sessions[chosen]
        props = await s.try_get_media_properties_async()
        timeline = s.get_timeline_properties()
        info = s.get_playback_info()

        title = props.title or None
        artist = props.artist or props.album_artist or None
        album = props.album_title or None
        end_ms = _td_ms(timeline.end_time)
        start_ms = _td_ms(timeline.start_time) or 0
        pos_ms = _td_ms(timeline.position)
        duration = (end_ms - start_ms) if end_ms and end_ms > start_ms else None
        is_playing = info.playback_status == _PLAYING

        # Corrige a posição pelo instante em que o player a publicou.
        position_at = time.monotonic()
        if pos_ms is not None:
            pos_ms -= start_ms
            upd = getattr(timeline, "last_updated_time", None)
            if is_playing and isinstance(upd, dt.datetime) and upd.year > 1601:
                age = (dt.datetime.now(dt.timezone.utc) - upd).total_seconds()
                if 0 <= age < 24 * 3600:
                    pos_ms += int(age * 1000)
            if duration:
                pos_ms = max(0, min(pos_ms, duration))

        key = (chosen, title, artist, album)
        art, art_key = await self._artwork(props, key)
        return MediaState(source_app=chosen, title=title, artist=artist, album=album,
                          duration_ms=duration, position_ms=pos_ms, position_at=position_at,
                          playing=is_playing, artwork=art, artwork_key=art_key)

    async def _artwork(self, props, key) -> tuple[bytes | None, str | None]:
        # A capa só é relida quando a faixa muda (ler o stream custa ~centenas de KB).
        if self._art_cache and self._art_cache[0] == key and self._art_cache[1] is not None:
            return self._art_cache[1], self._art_cache[2]
        data = None
        thumb = props.thumbnail
        if thumb is not None:
            try:
                stream = await thumb.open_read_async()
                size = int(stream.size)
                if 0 < size <= self.artwork_max_bytes:
                    buf = Buffer(size)
                    await stream.read_async(buf, buf.capacity, InputStreamOptions.READ_AHEAD)
                    reader = DataReader.from_buffer(buf)
                    raw = bytearray(buf.length)
                    reader.read_bytes(raw)
                    data = bytes(raw)
            except Exception as exc:
                log.debug("GSMTC: capa indisponível: %s", exc)
        art_key = hashlib.sha1(data).hexdigest() if data else None
        # O Spotify às vezes publica a capa alguns instantes depois do título:
        # só guarda em cache quando conseguiu ler, para tentar de novo no próximo ciclo.
        self._art_cache = (key, data, art_key)
        return data, art_key

    def _publish(self, state: MediaState | None) -> None:
        if state is None:
            sig = None
        else:
            # Posição muda o tempo todo: compara a posição extrapolada (tolerância 1,5 s)
            # para detectar seek sem notificar a cada ciclo.
            sig = (state.track_key(), state.playing, state.duration_ms, state.artwork_key)
        changed = sig != self._last_sig
        if not changed and state is not None and self._last is not None:
            exp = self._last.position_now(state.position_at)
            if exp is not None and state.position_ms is not None:
                changed = abs(exp - state.position_ms) > 1500
        if changed:
            self._last_sig = sig
            self._last = state
            if self._on_change:
                self._on_change(state)

"""Orquestração do app (sem widgets): mídia, hardware, enlace, modos e layouts.

Sinais Qt são usados para notificar a interface a partir dos threads de trabalho
(entregues com segurança no thread da UI).
"""

from __future__ import annotations

import io
import json
import logging
import time

from PySide6.QtCore import QObject, QTimer, Signal

from desktop.communication.link import DeviceLink, LinkStatus
from desktop.games.service import GameService, layout_tel_keys
from desktop.communication.ports import list_device_ports
from desktop.layout_editor.model import (SCREENS, LayoutError, device_layout, load_default_layouts,
                                         validate_layout)
from desktop.media.artwork import PreparedArtwork
from desktop.media.base import MediaState
from desktop.media.bridge import MediaBridge
from desktop.media.volume import VolumeWatcher
from desktop.monitoring.hardware import HardwareMonitor

from .paths import layouts_dir
from .settings import Settings

log = logging.getLogger(__name__)
DEMO_SECONDS = 30



def layout_uses_hw(layout: dict | None) -> bool:
    """True se algum elemento visível da tela mostra dados de hardware (hw.*)."""
    from desktop.layout_editor.model import layout_keys
    return any(k.startswith("hw.") for k in layout_keys(layout))

class Controller(QObject):
    status_changed = Signal(object)          # LinkStatus
    media_changed = Signal(object, object)   # MediaState | None, PreparedArtwork | None
    device_event = Signal(dict)
    hw_sample = Signal(dict)
    telemetry_sample = Signal(object)        # valores tel.* completos (sem filtro) | None — prévia do editor
    mode_changed = Signal(str, bool)         # modo, auto
    game_changed = Signal(object)            # nome do jogo | None
    game_hint = Signal(object)               # jogo aberto sem dados: o que ajustar | None
    volume_changed = Signal(int, bool)

    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings
        self.link = DeviceLink(self._candidates, on_status=self._on_status, on_event=self._on_event)
        self.bridge = MediaBridge(self.link, on_state=self._on_media)
        self.hw = HardwareMonitor(settings.hw_interval_s, use_gpu=settings.gpu_nvidia)
        self.provider = None
        self.provider_error: str | None = None
        self.media: MediaState | None = None
        self._last_playing = time.monotonic()
        self._demo_until = 0.0
        self._current_mode: str | None = None
        self._panel_visible = False
        self.layouts = self._load_layouts()
        self._update_art_size()
        self.games = GameService(self._on_telemetry, self._on_game, on_hint=self.game_hint.emit)
        self.game: str | None = None
        self._tel_keys = layout_tel_keys(self.layouts.get("telemetry"))
        self.volume = VolumeWatcher(self._on_volume)
        self._volume_seen = False
        self._auto_timer = QTimer(self)
        self._auto_timer.timeout.connect(self._auto_mode_tick)

    # -- ciclo de vida --------------------------------------------------------
    def start(self) -> None:
        self._start_provider()
        self.hw.start(self._on_hw)
        self.apply_mode(self.settings.mode, self.settings.auto_mode)
        self.link.start()
        if self.settings.games_enabled:
            self.games.start()
        self.volume.start()
        self._auto_timer.start(1000)

    def stop(self) -> None:
        self._auto_timer.stop()
        if self.provider:
            self.provider.stop()
        self.hw.stop()
        self.games.stop()
        self.volume.stop()
        self.link.stop()

    def _start_provider(self) -> None:
        try:
            from desktop.media.gsmtc import GsmtcProvider

            self.provider = GsmtcProvider(priority=self.settings.source_priority,
                                          allow_others=self.settings.other_players)
            self.provider.start(self._on_provider)
            self.provider_error = None
        except Exception as exc:
            self.provider = None
            self.provider_error = str(exc)
            log.error("captura de mídia indisponível: %s", exc)

    def restart_provider(self) -> None:
        if self.provider:
            self.provider.stop()
        self._start_provider()

    # -- portas ---------------------------------------------------------------
    def _candidates(self) -> list[tuple[str, str]]:
        s = self.settings
        ports = list_device_ports()
        if s.port != "auto":
            kind = next((p.kind for p in ports if p.device == s.port), "usb")
            return [(s.port, kind)]
        cands = [p for p in ports if p.likely_esp32 and (s.transport == "auto" or p.kind == s.transport)]
        # última porta que funcionou; depois USB (cabo plugado responde na hora; Bluetooth fora de alcance trava ~30 s)
        cands.sort(key=lambda p: (p.device != s.last_good_port, p.kind != "usb"))
        return [(p.device, p.kind) for p in cands]

    def reconnect(self) -> None:
        self.link.restart()

    # -- callbacks de threads --------------------------------------------------
    def _on_status(self, st: LinkStatus) -> None:
        if st.state == "conectado" and st.port and st.port != self.settings.last_good_port:
            self.settings.last_good_port = st.port
            self.settings.save()
        self.status_changed.emit(st)

    def _on_event(self, msg: dict) -> None:
        if msg.get("type") == "event" and msg.get("event") == "mode":
            # usuário trocou a tela pelo botão BOOT: respeita a escolha manual
            self.settings.mode = msg.get("mode", self.settings.mode)
            self.settings.auto_mode = False
            self.settings.save()
            self._current_mode = self.settings.mode
            self.update_hw_activity(self._panel_visible)
            self.mode_changed.emit(self.settings.mode, False)
        self.device_event.emit(msg)

    def _on_provider(self, state: MediaState | None) -> None:
        if time.monotonic() < self._demo_until:
            return
        self.bridge.update(state)

    def _on_media(self, state: MediaState | None, art: PreparedArtwork | None) -> None:
        self.media = state
        if state and state.playing:
            self._last_playing = time.monotonic()
        self.media_changed.emit(state, art)

    # -- jogos e volume (threads próprias) --------------------------------------
    def _on_telemetry(self, values: dict | None) -> None:
        # A prévia "Ao vivo" do editor recebe TODOS os campos: o layout em edição pode usar
        # campos que o layout salvo (o que define o que vai para o ESP32) ainda não usa.
        self.telemetry_sample.emit(dict(values) if values is not None else None)
        if values is None:
            self.link.set_state("telemetry", {"type": "telemetry_clear"}, on_reconnect={})
            return
        keys = self._tel_keys
        msg = {"type": "telemetry", **{k: v for k, v in values.items() if k in keys}}
        self.link.set_state("telemetry", msg)

    def _on_game(self, name: str | None) -> None:
        self.game = name
        self.game_changed.emit(name)

    def set_race_simulation(self, on: bool) -> None:
        self.games.set_simulation(on)
        if on and not (self.games._thread and self.games._thread.is_alive()):
            self.games.start()

    def set_games_enabled(self, on: bool) -> None:
        self.settings.games_enabled = on
        self.settings.save()
        if on:
            if not (self.games._thread and self.games._thread.is_alive()):
                self.games.start()
        else:
            self.games.stop()
            self._on_telemetry(None)
            self._on_game(None)

    def _on_volume(self, pct: int, muted: bool) -> None:
        show = self._volume_seen and self.settings.show_volume
        self._volume_seen = True
        base = {"type": "audio", "volume": pct, "muted": muted}
        self.link.set_state("audio", dict(base, show=show), on_reconnect=base)
        self.volume_changed.emit(pct, muted)

    def _on_hw(self, msg: dict) -> None:
        self.link.set_hw(msg)
        self.hw_sample.emit(msg)

    # -- modos ----------------------------------------------------------------
    def apply_mode(self, mode: str, auto: bool) -> None:
        if mode not in SCREENS:
            return
        self.settings.mode = mode
        self.settings.auto_mode = auto
        self.settings.save()
        self._send_mode(mode)
        self.mode_changed.emit(mode, auto)

    def _send_mode(self, mode: str) -> None:
        if mode != self._current_mode:
            self._current_mode = mode
            self.link.set_mode(mode)
        self.update_hw_activity()

    def update_hw_activity(self, panel_visible: bool | None = None) -> None:
        """Coleta de hardware só quando a tela atual do ESP32 usa dados hw.* ou o Painel está aberto."""
        self._panel_visible = panel_visible if panel_visible is not None else self._panel_visible
        self.hw.set_active(self._panel_visible or layout_uses_hw(self.layouts.get(self._current_mode or "")))

    def _auto_mode_tick(self) -> None:
        now = time.monotonic()
        if self._demo_until and now >= self._demo_until:
            # fim da demonstração: volta ao estado real do player
            self._demo_until = 0.0
            self.bridge.update(getattr(self.provider, "_last", None) if self.provider else None)
        if self.game and self.settings.games_auto:
            self._send_mode("telemetry")      # jogo rodando: painel de corrida
            return
        if not self.settings.auto_mode:
            self._send_mode(self.settings.mode)  # volta à tela escolhida quando o jogo fecha
            return
        playing = bool(self.media and self.media.playing)
        if playing:
            self._last_playing = now
            target = "spotify"
        elif now - self._last_playing >= self.settings.idle_minutes * 60:
            target = "ambient"
        else:
            target = "spotify"
        self._send_mode(target)

    # -- layouts ----------------------------------------------------------------
    def _load_layouts(self) -> dict[str, dict]:
        layouts = load_default_layouts()
        for name in SCREENS:
            p = layouts_dir() / f"{name}.json"
            if p.exists():
                try:
                    data = json.loads(p.read_text(encoding="utf-8"))
                    validate_layout(data)
                    layouts[name] = data
                except (ValueError, LayoutError) as exc:
                    log.warning("layout salvo de %s inválido, usando padrão: %s", name, exc)
        return layouts

    def save_layout(self, layout: dict) -> None:
        validate_layout(layout)
        name = layout["screen"]
        self.layouts[name] = layout
        (layouts_dir() / f"{name}.json").write_text(json.dumps(layout, ensure_ascii=False, indent=1),
                                                    encoding="utf-8")
        if name == "spotify":
            self._update_art_size()
        self._tel_keys = layout_tel_keys(self.layouts.get("telemetry"))
        self.update_hw_activity()

    def reset_layout(self, screen: str) -> dict:
        p = layouts_dir() / f"{screen}.json"
        if p.exists():
            p.unlink()
        self.layouts[screen] = load_default_layouts()[screen]
        if screen == "spotify":
            self._update_art_size()
        self._tel_keys = layout_tel_keys(self.layouts.get("telemetry"))
        self.update_hw_activity()
        return self.layouts[screen]

    def send_layout(self, layout: dict) -> bool:
        validate_layout(layout)
        if not self.link.connected:
            return False
        return self.link.send({"type": "layout", "screen": layout["screen"], "layout": device_layout(layout)})

    def send_layout_reset(self, screen: str) -> bool:
        if not self.link.connected:
            return False
        return self.link.send({"type": "layout_reset", "screen": screen})

    def _update_art_size(self) -> None:
        for w in self.layouts.get("spotify", {}).get("widgets", []):
            if w.get("type") == "artwork" and w.get("visible", True):
                size = (int(w["w"]), int(w["h"]))
                if size != self.bridge.art_size:
                    self.bridge.set_art_size(size)
                return

    # -- testes do display ---------------------------------------------------------
    def send_demo(self) -> None:
        """Música fictícia + capa gerada: testa o display sem o Spotify aberto."""
        from PIL import Image, ImageDraw

        img = Image.new("RGB", (300, 300), (18, 18, 18))
        d = ImageDraw.Draw(img)
        for i in range(300):
            d.line([(0, i), (300, i)], fill=(29, int(80 + i * 0.5), 84))
        d.ellipse((60, 60, 240, 240), outline=(255, 255, 255), width=6)
        d.ellipse((135, 135, 165, 165), fill=(255, 255, 255))
        buf = io.BytesIO()
        img.save(buf, "PNG")
        import hashlib

        data = buf.getvalue()
        state = MediaState(source_app="Demonstração", title="Música de demonstração com um título bem longo",
                           artist="Artista de Teste · Ação & Coração", album="Álbum de validação do display",
                           duration_ms=200_000, position_ms=42_000, playing=True,
                           artwork=data, artwork_key=hashlib.sha1(data).hexdigest())
        self._demo_until = time.monotonic() + DEMO_SECONDS
        self.bridge.update(state)
        self._send_mode("spotify")

    def send_test_pattern(self) -> None:
        self.link.send({"type": "test", "pattern": "colors"})

    def request_status(self) -> None:
        self.link.send({"type": "status_req"})

    def bt_pair(self) -> None:
        self.link.send({"type": "bt_pair"})

    def bt_forget(self) -> None:
        self.link.send({"type": "bt_forget"})

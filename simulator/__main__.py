"""Simulador do display 320x240 (sem ESP32).

Usa a mesma especificação de layout, fontes e chaves calculadas do firmware.
Permite simular músicas, capas, progresso, desconexões, títulos longos,
hardware e layouts personalizados.

Uso: python -m simulator [--layout arquivo.json]
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image  # noqa: E402
from PySide6.QtCore import Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout,  # noqa: E402
                               QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSlider,
                               QSpinBox, QVBoxLayout, QWidget)

from desktop.layout_editor.canvas import LayoutCanvas  # noqa: E402
from desktop.layout_editor.model import (SCREEN_LABELS, SCREENS, LayoutError,  # noqa: E402
                                         load_default_layouts, validate_layout)
from desktop.layout_editor.render import SimValues, fmt_time  # noqa: E402
from desktop.media.text import display_text  # noqa: E402

PRESETS = {
    "Normal": ("In The End", "Linkin Park", "Hybrid Theory", 216_000),
    "Título longo": ("Uma Música Com Um Título Extremamente Longo Para Testar a Rolagem Suave (Ao Vivo)",
                     "Artista Convidado feat. Outro Artista & Banda Sinfônica", "Coletânea Edição Especial", 488_000),
    "Acentos": ("Coração Acelerado — Ação", "Ñandú & Über Café", "São João: Pão, Maçã e Avó", 190_000),
    "Sem metadados": ("Faixa sem álbum", "", "", 0),
    "Caracteres fora da fonte": ("東京 Night 🔥 Ⅳ", "Beyoncé", "", 180_000),
}


def gen_art(seed: int) -> Image.Image:
    sys.path.insert(0, str(ROOT / "tools"))
    from render_previews import demo_art

    return demo_art(seed)


class Simulator(QWidget):
    def __init__(self, layout_path: str | None):
        super().__init__()
        self.setWindowTitle("Simulador — ESP32 Desktop Companion (320x240)")
        self.values = SimValues()
        self.layouts = load_default_layouts()
        user_dir = Path.home() / "AppData" / "Roaming" / "ESP32DesktopCompanion" / "layouts"
        for name in SCREENS:
            p = user_dir / f"{name}.json"
            if p.exists():
                try:
                    d = json.loads(p.read_text(encoding="utf-8"))
                    validate_layout(d)
                    self.layouts[name] = d
                except (ValueError, LayoutError):
                    pass
        self.canvas = LayoutCanvas(self.values, editable=False, scale=2)
        self.canvas.artwork = gen_art(3)
        self._gsmtc = None
        self._art_seed = 3

        # --- controles -----------------------------------------------------------
        self.screen = QComboBox()
        for s in SCREENS:
            self.screen.addItem(SCREEN_LABELS[s], s)
        self.screen.currentIndexChanged.connect(self._apply_screen)

        song = QGroupBox("Música")
        f = QFormLayout(song)
        self.preset = QComboBox()
        self.preset.addItems(list(PRESETS) + ["Nada tocando"])
        self.preset.currentTextChanged.connect(self._apply_preset)
        self.e_title, self.e_artist, self.e_album = QLineEdit(), QLineEdit(), QLineEdit()
        self.dur = QSpinBox()
        self.dur.setRange(0, 3600)
        self.dur.setSuffix(" s")
        self.pos = QSlider(Qt.Orientation.Horizontal)
        self.pos.setRange(0, 1000)
        self.lbl_pos = QLabel()
        self.playing = QCheckBox("tocando")
        self.playing.setChecked(True)
        for w in (self.e_title, self.e_artist, self.e_album):
            w.editingFinished.connect(self._push_media)
        self.dur.valueChanged.connect(self._push_media)
        self.pos.sliderReleased.connect(self._push_media)
        self.playing.toggled.connect(self._push_media)
        f.addRow("Exemplo", self.preset)
        f.addRow("Título", self.e_title)
        f.addRow("Artista", self.e_artist)
        f.addRow("Álbum", self.e_album)
        f.addRow("Duração", self.dur)
        f.addRow("Posição", self.pos)
        f.addRow("", self.lbl_pos)
        f.addRow("", self.playing)
        arts = QHBoxLayout()
        for text, fn in (("Nova capa", self._new_art), ("Abrir imagem…", self._open_art), ("Sem capa", self._no_art)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            arts.addWidget(b)
        f.addRow("Capa", arts)
        self.real = QCheckBox("Usar o Spotify real deste computador (GSMTC)")
        self.real.toggled.connect(self._toggle_real)
        f.addRow(self.real)

        conn = QGroupBox("Conexão e relógio")
        c = QFormLayout(conn)
        self.link = QComboBox()
        for label, v in (("Bluetooth", "bt"), ("USB", "usb"), ("Desconectado", "off")):
            self.link.addItem(label, v)
        self.link.currentIndexChanged.connect(lambda _i: setattr(self.values, "link", self.link.currentData()))
        self.unpaired = QCheckBox("ESP32 ainda sem pareamento")
        self.unpaired.toggled.connect(lambda v: setattr(self.values, "bonded", 0 if v else 1))
        self.noclock = QCheckBox("Relógio ainda não sincronizado")
        self.noclock.toggled.connect(lambda v: setattr(self.values, "clock_valid", not v))
        c.addRow("Link", self.link)
        c.addRow(self.unpaired)
        c.addRow(self.noclock)

        hw = QGroupBox("Hardware e jogos")
        h = QFormLayout(hw)
        self.hw_mode = QComboBox()
        self.hw_mode.addItems(["Aleatório", "Real (psutil)", "Parado"])
        h.addRow("Hardware", self.hw_mode)
        self.race_mode = QComboBox()
        self.race_mode.addItems(["Corrida simulada (física)", "Jogo real deste PC (AC/ACC/AMS2/iRacing)", "Parado"])
        self.race_mode.currentIndexChanged.connect(self._race_mode_changed)
        h.addRow("Telemetria", self.race_mode)
        self.lbl_game = QLabel("--")
        h.addRow("Jogo", self.lbl_game)

        vol = QGroupBox("Volume do Windows")
        vf = QFormLayout(vol)
        self.vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(40)
        self.vol_mute = QCheckBox("mudo")
        self.vol_real = QCheckBox("Usar o volume real deste PC")
        self.vol_slider.valueChanged.connect(lambda v: self._set_volume(v, self.vol_mute.isChecked()))
        self.vol_mute.toggled.connect(lambda m: self._set_volume(self.vol_slider.value(), m))
        self.vol_real.toggled.connect(self._toggle_real_volume)
        vf.addRow("Volume", self.vol_slider)
        vf.addRow(self.vol_mute)
        vf.addRow(self.vol_real)
        self._vol = (40, False)
        self._vol_until = 0.0
        self._vol_watcher = None
        self.canvas.post_render = self._draw_volume

        tools = QHBoxLayout()
        for text, fn in (("Abrir layout JSON…", self._open_layout), ("Salvar captura PNG…", self._save_png)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            tools.addWidget(b)

        left = QVBoxLayout()
        top = QHBoxLayout()
        top.addWidget(QLabel("Tela:"))
        top.addWidget(self.screen, 1)
        left.addLayout(top)
        left.addWidget(self.canvas)
        left.addLayout(tools)
        self.info = QLabel()
        self.info.setStyleSheet("color:#888")
        left.addWidget(self.info)
        left.addStretch(1)
        right = QVBoxLayout()
        for g in (song, conn, hw, vol):
            right.addWidget(g)
        right.addStretch(1)
        main = QHBoxLayout(self)
        main.addLayout(left)
        main.addLayout(right, 1)

        self._hw_monitor = None
        self._hw_timer = QTimer(self)
        self._hw_timer.timeout.connect(self._tick_hw)
        self._hw_timer.start(2000)
        self._ui_timer = QTimer(self)
        self._ui_timer.timeout.connect(self._tick_ui)
        self._ui_timer.start(250)
        from desktop.games.race_sim import SimulatorAdapter
        self._race = SimulatorAdapter()
        self._games = None
        self._race_timer = QTimer(self)
        self._race_timer.timeout.connect(self._tick_race)
        self._race_timer.start(66)
        self._apply_preset("Normal")
        self._tick_hw()
        self._apply_screen()
        if layout_path:
            self._load_layout(layout_path)

    # -- ações ------------------------------------------------------------------
    def _apply_screen(self) -> None:
        self.canvas.set_layout(self.layouts[self.screen.currentData()])

    def _apply_preset(self, name: str) -> None:
        if name == "Nada tocando":
            self.values.set_media(None)
            return
        t, a, al, d = PRESETS[name]
        for w, v in ((self.e_title, t), (self.e_artist, a), (self.e_album, al)):
            w.setText(v)
        self.dur.setValue(d // 1000)
        self.pos.setValue(300)
        self._push_media()

    def _push_media(self) -> None:
        dur_ms = self.dur.value() * 1000
        msg = {"type": "media", "playing": self.playing.isChecked(), "source": "Simulador"}
        for k, w in (("title", self.e_title), ("artist", self.e_artist), ("album", self.e_album)):
            if w.text():
                msg[k] = display_text(w.text())   # mesmo saneamento do app real
        if dur_ms:
            msg["duration_ms"] = dur_ms
            msg["position_ms"] = int(self.pos.value() / 1000 * dur_ms)
        else:
            msg["position_ms"] = 0
        self.values.set_media(msg)

    def _new_art(self) -> None:
        self._art_seed += 1
        self.canvas.artwork = gen_art(self._art_seed)

    def _open_art(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Imagem da capa", "", "Imagens (*.png *.jpg *.jpeg *.webp)")
        if p:
            from desktop.media.artwork import prepare_artwork
            import io

            art = prepare_artwork(Path(p).read_bytes(), (144, 144))   # mesmo pipeline do app
            self.canvas.artwork = Image.open(io.BytesIO(art.jpeg))
            self.info.setText(f"capa JPEG {art.width}x{art.height}, {len(art.jpeg)} B, qualidade {art.quality}")

    def _no_art(self) -> None:
        self.canvas.artwork = None

    def _toggle_real(self, on: bool) -> None:
        if on:
            from desktop.media.gsmtc import GsmtcProvider

            self._gsmtc = GsmtcProvider()
            self._gsmtc.start(self._on_real)
        elif self._gsmtc:
            self._gsmtc.stop()
            self._gsmtc = None

    def _on_real(self, state) -> None:
        from desktop.media.bridge import media_message
        from desktop.media.artwork import prepare_artwork
        import io

        art = None
        if state and state.artwork:
            try:
                art = prepare_artwork(state.artwork, (144, 144))
            except Exception:
                art = None
        msg = media_message(state, art)
        img = Image.open(io.BytesIO(art.jpeg)) if art else None

        def apply():
            self.values.set_media(msg)
            self.canvas.artwork = img

        QTimer.singleShot(0, apply)

    def _tick_hw(self) -> None:
        mode = self.hw_mode.currentText()
        if mode == "Parado":
            return
        if mode.startswith("Real"):
            if self._hw_monitor is None:
                from desktop.monitoring.hardware import HardwareMonitor

                self._hw_monitor = HardwareMonitor()
            msg = self._hw_monitor.sample()
        else:
            r = random.Random()
            msg = {"cpu": r.randint(3, 100), "cpu_temp": r.choice([None, r.randint(40, 95)]), "ram": r.randint(30, 95),
                   "ram_used": round(r.uniform(4, 30), 1), "ram_total": 31.8, "gpu": r.randint(0, 100),
                   "gpu_temp": r.randint(35, 85), "disk": 39, "disk_free": 568,
                   "net_down": f"{r.randint(1, 900)} KB/s", "net_up": f"{r.randint(1, 300)} KB/s",
                   "battery": r.randint(5, 100), "power": r.choice(["na tomada", "na bateria"])}
        self.values.set_prefixed("hw.", msg)

    # -- jogos (mesmo serviço e conversão do app) --------------------------------
    def _set_tel(self, values: dict | None) -> None:
        from desktop.games.service import layout_tel_keys

        for k in [k for k in list(self.values.store) if k.startswith("tel.")]:
            self.values.store.pop(k, None)
        if values:
            keys = layout_tel_keys(self.layouts.get("telemetry"))
            self.values.set_prefixed("tel.", {k: v for k, v in values.items() if k in keys})

    def _tick_race(self) -> None:
        if self.race_mode.currentIndex() != 0:
            return
        from desktop.games.service import frame_to_values

        self._set_tel(frame_to_values(self._race.step(0.066)))
        self.lbl_game.setText("Simulador de corrida")

    def _race_mode_changed(self, idx: int) -> None:
        if self._games:
            self._games.stop()
            self._games = None
        self._set_tel(None)
        self.lbl_game.setText("--")
        if idx == 1:
            from desktop.games.service import GameService

            def on_tel(v):
                QTimer.singleShot(0, lambda: self._set_tel(v))

            def on_game(n):
                QTimer.singleShot(0, lambda: self.lbl_game.setText(n or "nenhum jogo aberto"))

            self._games = GameService(on_tel, on_game)
            self._games.start()
            self.lbl_game.setText("procurando…")

    # -- volume --------------------------------------------------------------------
    def _set_volume(self, pct: int, muted: bool) -> None:
        if (pct, muted) == self._vol:
            return
        self._vol = (pct, muted)
        self._vol_until = time.monotonic() + 2.0   # VOLUME_TOAST_MS do firmware
        self.values.set_prefixed("audio.", {"volume": pct, "muted": "1" if muted else "0"})

    def _draw_volume(self, img) -> None:
        if time.monotonic() < self._vol_until:
            from desktop.layout_editor.render import draw_volume_toast

            draw_volume_toast(img, *self._vol)

    def _toggle_real_volume(self, on: bool) -> None:
        if self._vol_watcher:
            self._vol_watcher.stop()
            self._vol_watcher = None
        if on:
            from desktop.media.volume import VolumeWatcher

            self._vol_watcher = VolumeWatcher(lambda p, m: QTimer.singleShot(0, lambda: self._set_volume(p, m)))
            self._vol_watcher.start()

    def _tick_ui(self) -> None:
        p = self.values.media_pos()
        self.lbl_pos.setText(f"{fmt_time(p) if p is not None else '--'} / "
                             f"{fmt_time(self.values.dur_ms) if self.values.dur_ms else '--'}")

    def _open_layout(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Layout", "", "Layout (*.json)")
        if p:
            self._load_layout(p)

    def _load_layout(self, path: str) -> None:
        try:
            d = json.loads(Path(path).read_text(encoding="utf-8"))
            validate_layout(d)
        except (ValueError, LayoutError) as exc:
            self.info.setText(f"layout inválido: {exc}")
            return
        self.layouts[d["screen"]] = d
        self.screen.setCurrentIndex(SCREENS.index(d["screen"]))
        self._apply_screen()
        self.info.setText(f"layout carregado: {path}")

    def _save_png(self) -> None:
        p, _ = QFileDialog.getSaveFileName(self, "Salvar captura", f"tela_{int(time.time())}.png", "PNG (*.png)")
        if p:
            self.canvas.snapshot().resize((640, 480), Image.Resampling.NEAREST).save(p)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--layout")
    args = ap.parse_args()
    app = QApplication(sys.argv)
    w = Simulator(args.layout)
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

"""Janela "Verificar este PC": lista o que o painel precisa, atualiza sozinha e tem o botão que resolve cada item."""

from __future__ import annotations

import threading
import time
import webbrowser

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout,
                               QWidget)

from . import autostart, flasher, syscheck
from ..communication.ports import list_device_ports

ICON = {syscheck.OK: ("✔", "#2e9d57"), syscheck.WARN: ("!", "#d08a00"), syscheck.FAIL: ("✖", "#d0453a"),
        syscheck.INFO: ("i", "#6b7785")}
SPOTIFY_STORE = "ms-windows-store://pdp/?productid=9NCBCSZSJRSB"


class _Sig(QObject):
    probed = Signal(object)
    driver_done = Signal(bool, str)
    plugin_done = Signal(bool, str)


class CheckDialog(QDialog):
    def __init__(self, win, parent=None):
        super().__init__(parent or win)
        self.win = win
        self.setWindowTitle("Verificar este PC — AuxDeck")
        self.resize(640, 560)
        self._sig = _Sig()
        self._sig.probed.connect(self._render)
        self._sig.driver_done.connect(self._driver_done)
        self._sig.plugin_done.connect(self._plugin_done)
        self._busy = False
        self._driver_running = False
        self._probe: syscheck.Probe | None = None
        self._port_since: float | None = None

        lay = QVBoxLayout(self)
        intro = QLabel("O programa confere tudo o que o painel precisa neste computador. A lista se atualiza "
                       "sozinha: plugue o painel no USB e acompanhe.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.head = QLabel("Verificando…")
        self.head.setStyleSheet("font-size:16px; font-weight:600; padding:6px 0")
        lay.addWidget(self.head)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(6)
        box = QWidget()
        box.setLayout(self.rows)
        lay.addWidget(box, 1)
        bottom = QHBoxLayout()
        self.lbl_note = QLabel("")
        self.lbl_note.setWordWrap(True)
        bottom.addWidget(self.lbl_note, 1)
        close = QPushButton("Fechar")
        close.clicked.connect(self.accept)
        bottom.addWidget(close)
        lay.addLayout(bottom)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._timer.start(4000)
        win.ctl.status_changed.connect(lambda _s: self._render(None))
        self.refresh()

    # -- sondagem --------------------------------------------------------------------------
    def refresh(self) -> None:
        if self._busy or (not self.isVisible() and self._probe is not None):
            return
        self._busy = True

        def work():
            try:
                self._sig.probed.emit(syscheck.probe())
            finally:
                self._busy = False

        threading.Thread(target=work, name="syscheck", daemon=True).start()

    def checks(self) -> list[syscheck.Check]:
        st = getattr(self.win, "_last_status", None)
        connected = bool(st and st.state == "conectado")
        b = flasher.bundled_firmware()
        ports = [p.device for p in list_device_ports() if p.kind == "usb" and p.likely_esp32]
        if connected or not ports:
            self._port_since = None
        elif self._port_since is None:
            self._port_since = time.monotonic()
        waited = time.monotonic() - self._port_since if self._port_since else 0.0
        return syscheck.evaluate(self._probe or syscheck.Probe(), connected=connected,
                                 transport=st.transport if st else None, port=st.port if st else None,
                                 device_fw=(st.device or {}).get("fw") if connected else None,
                                 bundled_fw=b[1] if b else None, media_error=self.win.ctl.provider_error,
                                 autostart_on=autostart.is_enabled(), esp_ports=ports, waited_s=waited)

    def _render(self, pr) -> None:
        if pr is not None:
            self._probe = pr
        if self._probe is None:
            return
        checks = self.checks()
        level, text = syscheck.summary(checks)
        self.head.setText(text)
        self.head.setStyleSheet(f"font-size:16px; font-weight:600; padding:6px 0; color:{ICON[level][1]}")
        while self.rows.count():
            w = self.rows.takeAt(0).widget()
            if w:
                w.deleteLater()
        for c in checks:
            self.rows.addWidget(self._row(c))
        self.rows.addStretch(1)

    def _row(self, c: syscheck.Check) -> QWidget:
        f = QFrame()
        f.setFrameShape(QFrame.Shape.StyledPanel)
        h = QHBoxLayout(f)
        sym, color = ICON[c.status]
        ic = QLabel(sym)
        ic.setFixedWidth(26)
        ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ic.setStyleSheet(f"font-size:18px; font-weight:700; color:{color}")
        h.addWidget(ic)
        txt = QLabel(f"<b>{c.title}</b><br>{c.detail}")
        txt.setWordWrap(True)
        h.addWidget(txt, 1)
        if c.action:
            b = QPushButton(c.action)
            if c.action_id == "driver" and self._driver_running:
                b.setText("Instalando…")
                b.setEnabled(False)
            b.clicked.connect(lambda _=False, c=c: self._act(c))
            h.addWidget(b)
        return f

    # -- ações -----------------------------------------------------------------------------
    def _act(self, c: syscheck.Check) -> None:
        if c.action_id == "driver":
            self._install_driver(c.arg)
        elif c.action_id == "flash":
            self.win.tabs.setCurrentIndex(1)
            self.win._refresh_flash_ports()
            i = self.win.cb_flash_port.findData(c.arg)
            self.win.cb_flash_port.setCurrentIndex(max(0, i))
            self.win.chk_full.setChecked(True)
            self.win._flash_clicked()
        elif c.action_id == "update":
            self.win._update_now()
        elif c.action_id == "autostart":
            autostart.set_enabled(True)
            self.win.chk_autostart.setChecked(True)
            self._render(None)
        elif c.action_id == "spotify":
            webbrowser.open(SPOTIFY_STORE)
        elif c.action_id == "scs_plugin":
            self._install_scs_plugin(c)

    def _install_scs_plugin(self, c: syscheck.Check) -> None:
        from pathlib import Path

        from ..games import installed
        self.lbl_note.setText("Instalando o plugin de telemetria…")

        def work():
            ok, msg = installed.install_scs_plugin(Path(c.arg))
            self._sig.plugin_done.emit(ok, msg)

        threading.Thread(target=work, name="scs-plugin", daemon=True).start()

    def _plugin_done(self, ok: bool, msg: str) -> None:
        self.lbl_note.setText(msg)
        self.lbl_note.setStyleSheet(f"color:{ICON[syscheck.OK if ok else syscheck.FAIL][1]}")
        if self._probe is not None:
            syscheck.probe_games(self._probe)
        self._render(None)

    def _install_driver(self, instance_id: str) -> None:
        if QMessageBox.question(
                self, "Instalar driver USB",
                "O Windows vai pedir permissão de administrador (uma vez).<br><br>O programa procura o driver no "
                "<b>Windows Update</b>; para o chip CP210x, se não houver lá, baixa o pacote oficial da Silicon Labs "
                "e só instala se a assinatura digital for válida.<br><br>Continuar?") != QMessageBox.StandardButton.Yes:
            return
        self._driver_running = True
        self._driver_iid = instance_id
        self.lbl_note.setText("Instalando o driver… (pode levar alguns minutos)")
        self._render(None)

        def work():
            ok, msg = syscheck.install_driver(instance_id)
            self._sig.driver_done.emit(ok, msg)

        threading.Thread(target=work, name="driver-install", daemon=True).start()

    def _driver_done(self, ok: bool, msg: str) -> None:
        self._driver_running = False
        self.lbl_note.setText(msg)
        self.lbl_note.setStyleSheet(f"color:{ICON[syscheck.OK if ok else syscheck.FAIL][1]}")
        if not ok and "Windows Update" in msg:  # nada encontrado: abre a página oficial do fabricante
            cp = "VID_10C4" in getattr(self, "_driver_iid", "").upper()
            webbrowser.open(flasher.DRIVER_URL if cp else flasher.CH340_URL)
        self.refresh()

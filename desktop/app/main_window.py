"""Janela principal e ícone na bandeja do sistema."""

from __future__ import annotations

import io
import os
import threading
import webbrowser

from PIL import Image
from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
                               QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSpinBox,
                               QSystemTrayIcon, QTabWidget, QVBoxLayout, QWidget)

from desktop.communication.link import LinkStatus
from desktop.communication.ports import list_device_ports
from desktop.layout_editor.canvas import pil_to_qpixmap
from desktop.layout_editor.editor import LayoutEditor
from desktop.layout_editor.model import SCREEN_LABELS, SCREENS
from desktop.layout_editor.render import SimValues
from desktop.media.base import friendly_source

from . import autostart, flasher
from .controller import Controller
from .logging_setup import memory_handler
from .paths import log_dir

GREEN, GREY, RED, AMBER = "#1DB954", "#7A7A7A", "#E22134", "#F59B23"


class _Signals(QObject):
    """Ponte das threads (gravação, verificação de driver) para a interface."""
    flash_pct = Signal(int)
    flash_line = Signal(str)
    flash_done = Signal(bool, str)
    driver = Signal(str)
    diag_pct = Signal(int)
    diag_done = Signal(bool, str)


def make_icon(color: str) -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor("#121212"))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(2, 8, 60, 48, 8, 8)
    p.setBrush(QColor(color))
    for i, h in enumerate((18, 30, 22, 12)):
        p.drawRoundedRect(12 + i * 11, 46 - h, 8, h, 2, 2)
    p.end()
    return QIcon(pm)


class MainWindow(QMainWindow):
    def __init__(self, ctl: Controller):
        super().__init__()
        self.ctl = ctl
        self.setWindowTitle("AuxDeck")
        self.icons = {c: make_icon(c) for c in (GREEN, GREY, RED, AMBER)}
        self.setWindowIcon(self.icons[GREEN])
        self._quitting = False
        self.preview_values = SimValues()
        self._sig = _Signals()
        self._sig.flash_pct.connect(lambda v: self.flash_bar.setValue(v))
        self._sig.flash_line.connect(lambda s: (self.lbl_flash.setStyleSheet(f"color:{GREY}"),
                                                self.lbl_flash.setText(s)))
        self._sig.flash_done.connect(self._flash_finished)
        self._sig.driver.connect(self._on_driver)
        self._driver_timer = QTimer(self)
        self._driver_timer.timeout.connect(self._check_driver)
        self._driver_timer.start(20000)
        QTimer.singleShot(3000, self._check_driver)

        tabs = QTabWidget()
        tabs.addTab(self._build_panel(), "Painel")
        settings_scroll = QScrollArea()
        settings_scroll.setWidget(self._build_settings())
        settings_scroll.setWidgetResizable(True)
        tabs.addTab(settings_scroll, "Conexão e modos")
        tabs.addTab(self._build_games(), "Jogos e volume")
        self.editor = LayoutEditor(ctl.layouts, self.preview_values, on_save=ctl.save_layout,
                                   on_send=ctl.send_layout, on_reset=ctl.reset_layout,
                                   on_device_reset=ctl.send_layout_reset)
        tabs.addTab(self.editor, "Editor de telas")
        tabs.addTab(self._build_logs(), "Logs")
        self.setCentralWidget(tabs)
        self.tabs = tabs
        tabs.currentChanged.connect(lambda _i: self._update_hw_activity())
        self.resize(1180, 760)

        self._build_tray()
        ctl.status_changed.connect(self._on_status)
        ctl.media_changed.connect(self._on_media)
        ctl.device_event.connect(self._on_device_event)
        ctl.hw_sample.connect(self._on_hw)
        ctl.telemetry_sample.connect(self._on_telemetry_sample)
        ctl.mode_changed.connect(self._on_mode)
        self._tick = QTimer(self)
        self._tick.timeout.connect(self._refresh_position)
        self._tick.start(500)

    # -- Painel -----------------------------------------------------------------
    def _build_panel(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        conn = QGroupBox("Conexão com o ESP32")
        f = QFormLayout(conn)
        self.lbl_state = QLabel("—")
        self.lbl_state.setStyleSheet("font-size:16px; font-weight:600")
        self.lbl_port = QLabel("—")
        self.lbl_device = QLabel("—")
        self.lbl_rtt = QLabel("—")
        self.lbl_err = QLabel("")
        self.lbl_err.setStyleSheet(f"color:{GREY}")
        self.lbl_err.setWordWrap(True)
        f.addRow("Status", self.lbl_state)
        f.addRow("Porta", self.lbl_port)
        f.addRow("Dispositivo", self.lbl_device)
        f.addRow("Latência / capas", self.lbl_rtt)
        f.addRow("", self.lbl_err)
        self.notice = QWidget()
        nl = QHBoxLayout(self.notice)
        nl.setContentsMargins(8, 6, 8, 6)
        self.notice.setStyleSheet("background:#3a2a10; border-radius:6px")
        self.notice_lbl = QLabel()
        self.notice_lbl.setWordWrap(True)
        self.notice_btn = QPushButton()
        nl.addWidget(self.notice_lbl, 1)
        nl.addWidget(self.notice_btn)
        self.notice.hide()
        self._notice_kind = ""
        f.addRow(self.notice)
        btns = QHBoxLayout()
        for text, fn in (("Verificar este PC…", self.open_check), ("Reconectar", self.ctl.reconnect), ("Testar display (padrão de cores)", self.ctl.send_test_pattern),
                         ("Demonstração sem Spotify", self.ctl.send_demo), ("Status do ESP32", self.ctl.request_status)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            btns.addWidget(b)
        btns.addStretch(1)
        f.addRow(btns)

        media = QGroupBox("Tocando agora")
        mh = QHBoxLayout(media)
        self.art = QLabel()
        self.art.setFixedSize(144, 144)
        self.art.setStyleSheet("background:#282828; border-radius:6px")
        mv = QVBoxLayout()
        self.lbl_title = QLabel("—")
        self.lbl_title.setStyleSheet("font-size:18px; font-weight:700")
        self.lbl_title.setWordWrap(True)
        self.lbl_artist = QLabel("")
        self.lbl_album = QLabel("")
        self.lbl_album.setStyleSheet(f"color:{GREY}")
        self.lbl_pos = QLabel("")
        self.lbl_src = QLabel("")
        self.lbl_src.setStyleSheet(f"color:{GREY}")
        for x in (self.lbl_title, self.lbl_artist, self.lbl_album, self.lbl_pos, self.lbl_src):
            mv.addWidget(x)
        mv.addStretch(1)
        mh.addWidget(self.art)
        mh.addLayout(mv, 1)

        hw = QGroupBox("Hardware (enviado ao modo Hardware)")
        hv = QVBoxLayout(hw)
        self.lbl_hw = QLabel("—")
        self.lbl_hw.setWordWrap(True)
        hv.addWidget(self.lbl_hw)

        self.lbl_dev_status = QLabel("")
        self.lbl_dev_status.setStyleSheet(f"color:{GREY}")
        self.lbl_dev_status.setWordWrap(True)

        lay.addWidget(conn)
        lay.addWidget(media)
        lay.addWidget(hw)
        lay.addWidget(self.lbl_dev_status)
        lay.addStretch(1)
        return w

    # -- Configurações ---------------------------------------------------------------
    def _build_settings(self) -> QWidget:
        s = self.ctl.settings
        w = QWidget()
        lay = QVBoxLayout(w)

        conn = QGroupBox("Conexão")
        f = QFormLayout(conn)
        self.cb_transport = QComboBox()
        for label, val in (("Automático (Bluetooth, depois USB)", "auto"), ("Somente Bluetooth", "bluetooth"),
                           ("Somente USB", "usb")):
            self.cb_transport.addItem(label, val)
        self.cb_transport.setCurrentIndex(max(0, self.cb_transport.findData(s.transport)))
        self.cb_port = QComboBox()
        refresh = QPushButton("Atualizar portas")
        refresh.clicked.connect(self._refresh_ports)
        row = QHBoxLayout()
        row.addWidget(self.cb_port, 1)
        row.addWidget(refresh)
        f.addRow("Transporte", self.cb_transport)
        f.addRow("Porta COM", row)
        self._refresh_ports()
        self.cb_transport.currentIndexChanged.connect(self._conn_changed)
        self.cb_port.currentIndexChanged.connect(self._conn_changed)
        bt = QHBoxLayout()
        b1 = QPushButton("Abrir janela de pareamento no ESP32")
        b1.clicked.connect(self.ctl.bt_pair)
        b2 = QPushButton("Esquecer computadores pareados")
        b2.clicked.connect(self._forget)
        bt.addWidget(b1)
        bt.addWidget(b2)
        bt.addStretch(1)
        f.addRow("Bluetooth", bt)
        help_ = QLabel("Primeiro pareamento: Configurações do Windows > Bluetooth > Adicionar dispositivo > "
                       "AuxDeck-XXXX. Confira o código no display e aperte BOOT no ESP32. "
                       "O Windows cria duas portas COM; o app usa a de saída automaticamente.")
        help_.setWordWrap(True)
        help_.setStyleSheet(f"color:{GREY}")
        f.addRow("", help_)

        modes = QGroupBox("Tela do ESP32")
        m = QFormLayout(modes)
        self.cb_mode = QComboBox()
        for sc in SCREENS:
            self.cb_mode.addItem(SCREEN_LABELS[sc], sc)
        self.cb_mode.setCurrentIndex(SCREENS.index(s.mode) if s.mode in SCREENS else 0)
        self.chk_auto = QCheckBox("Automático: Spotify quando tocando, Ambiente quando parado")
        self.chk_auto.setChecked(s.auto_mode)
        self.sp_idle = QSpinBox()
        self.sp_idle.setRange(1, 240)
        self.sp_idle.setSuffix(" min parado")
        self.sp_idle.setValue(s.idle_minutes)
        self.cb_mode.currentIndexChanged.connect(self._mode_changed)
        self.chk_auto.toggled.connect(self._mode_changed)
        self.sp_idle.valueChanged.connect(self._idle_changed)
        m.addRow("Tela", self.cb_mode)
        m.addRow("", self.chk_auto)
        m.addRow("Ambiente após", self.sp_idle)

        media = QGroupBox("Fontes de mídia")
        mf = QFormLayout(media)
        self.chk_others = QCheckBox("Também mostrar outros players (navegador, YouTube, Deezer...) "
                                    "quando o Spotify não estiver aberto")
        self.chk_others.setChecked(s.other_players)
        self.chk_others.toggled.connect(self._others_changed)
        mf.addRow(self.chk_others)

        self.chk_gpu = QCheckBox("Ler uso/temperatura da GPU NVIDIA (nvidia-smi) na tela Hardware — "
                                 "pode causar engasgos de áudio em notebooks com GPU híbrida")
        self.chk_gpu.setChecked(s.gpu_nvidia)
        self.chk_gpu.toggled.connect(self._gpu_changed)
        mf.addRow(self.chk_gpu)

        sysg = QGroupBox("Sistema")
        sf = QFormLayout(sysg)
        self.chk_autostart = QCheckBox("Iniciar junto com o Windows (minimizado na bandeja)")
        self.chk_autostart.setChecked(autostart.is_enabled())
        self.chk_autostart.toggled.connect(self._autostart_changed)
        sf.addRow(self.chk_autostart)
        lbl = QLabel(f"Logs: {log_dir()}")
        lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lbl.setStyleSheet(f"color:{GREY}")
        sf.addRow(lbl)

        fwg = QGroupBox("Firmware do painel")
        ff = QFormLayout(fwg)
        b = flasher.bundled_firmware()
        self.lbl_fw = QLabel()
        self.lbl_fw.setWordWrap(True)
        ff.addRow("Versões", self.lbl_fw)
        self.cb_flash_port = QComboBox()
        rf = QPushButton("Atualizar portas")
        rf.clicked.connect(self._refresh_flash_ports)
        prow = QHBoxLayout()
        prow.addWidget(self.cb_flash_port, 1)
        prow.addWidget(rf)
        ff.addRow("Porta USB", prow)
        self.chk_full = QCheckBox("Instalação nova: apagar tudo antes (ESP32 vazio ou com outro firmware)")
        ff.addRow("", self.chk_full)
        self.btn_flash = QPushButton("Gravar firmware no ESP32…")
        self.btn_flash.setEnabled(b is not None)
        self.btn_flash.clicked.connect(self._flash_clicked)
        self.flash_bar = QProgressBar()
        self.flash_bar.setRange(0, 100)
        self.flash_bar.hide()
        frow = QHBoxLayout()
        frow.addWidget(self.btn_flash)
        frow.addWidget(self.flash_bar, 1)
        ff.addRow(frow)
        self.lbl_flash = QLabel("Só pelo cabo USB. Atualizar mantém layouts e pareamentos; a instalação nova "
                                "apaga tudo o que estiver no ESP32.")
        self.lbl_flash.setWordWrap(True)
        self.lbl_flash.setStyleSheet(f"color:{GREY}")
        ff.addRow(self.lbl_flash)
        self._refresh_flash_ports()
        self._update_fw_label()

        for g in (conn, modes, media, sysg, fwg):
            lay.addWidget(g)
        lay.addStretch(1)
        return w

    def _build_games(self) -> QWidget:
        from PySide6.QtWidgets import QHeaderView, QTableWidget, QTableWidgetItem

        from desktop.games.adapters.registry import compatibility_matrix

        s = self.ctl.settings
        w = QWidget()
        lay = QVBoxLayout(w)

        g = QGroupBox("Telemetria de jogos")
        f = QFormLayout(g)
        self.lbl_game = QLabel("Nenhum jogo detectado")
        self.lbl_game.setStyleSheet(f"color:{GREY}; font-weight:600")
        f.addRow("Jogo", self.lbl_game)
        self.lbl_game_hint = QLabel("")
        self.lbl_game_hint.setWordWrap(True)
        self.lbl_game_hint.setStyleSheet("color:#d08a00")
        self.lbl_game_hint.setVisible(False)
        f.addRow(self.lbl_game_hint)
        chk_en = QCheckBox("Detectar jogos suportados (memória compartilhada do jogo, somente leitura, sem rede)")
        chk_en.setChecked(s.games_enabled)
        chk_en.toggled.connect(self.ctl.set_games_enabled)
        f.addRow(chk_en)
        chk_auto = QCheckBox("Mostrar o painel de corrida automaticamente enquanto o jogo estiver aberto")
        chk_auto.setChecked(s.games_auto)

        def _auto(v: bool) -> None:
            s.games_auto = v
            s.save()

        chk_auto.toggled.connect(_auto)
        f.addRow(chk_auto)
        self.btn_race = QPushButton("Simular corrida (testar o painel sem jogo)")
        self.btn_race.setCheckable(True)
        self.btn_race.toggled.connect(self._race_toggled)
        f.addRow(self.btn_race)
        self.btn_diag = QPushButton("Gravar diagnóstico do jogo (15 s)")
        self.btn_diag.setToolTip("Com o jogo aberto e o carro na pista: grava a telemetria crua e o que o programa "
                                 "entendeu, num .zip na Área de Trabalho, para mandar a quem dá suporte.\n"
                                 "Nomes de pilotos, Steam IDs e placas são apagados do arquivo.")
        self.btn_diag.clicked.connect(self._diag_clicked)
        self.lbl_diag = QLabel("")
        self.lbl_diag.setWordWrap(True)
        self.lbl_diag.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        f.addRow(self.btn_diag)
        f.addRow(self.lbl_diag)
        self._share = None
        self.chk_share = QCheckBox("Compartilhar telemetria na rede local (diagnóstico ao vivo)")
        self.chk_share.setToolTip("Deixa outro PC da mesma rede ler ao vivo o mesmo que o diagnóstico grava "
                                  "(só leitura, sem nomes de pilotos nem placas), com o código mostrado abaixo.\n"
                                  "Desliga sozinho ao fechar o programa. Se o Windows perguntar sobre o firewall, "
                                  "permita em redes privadas.")
        self.chk_share.toggled.connect(self._share_toggled)
        self.lbl_share = QLabel("")
        self.lbl_share.setWordWrap(True)
        self.lbl_share.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.lbl_share.setVisible(False)
        f.addRow(self.chk_share)
        f.addRow(self.lbl_share)

        tbl = QTableWidget(0, 4)
        tbl.setHorizontalHeaderLabels(["Jogo", "Método", "Situação", "Observações"])
        tbl.verticalHeader().setVisible(False)
        tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        for r in compatibility_matrix():
            i = tbl.rowCount()
            tbl.insertRow(i)
            for c, val in enumerate((r["name"], r["method"], r["status"], r.get("setup") or r.get("notes", ""))):
                tbl.setItem(i, c, QTableWidgetItem(str(val)))
        tbl.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        tbl.resizeColumnsToContents()
        f.addRow(tbl)

        v = QGroupBox("Volume")
        vf = QFormLayout(v)
        self.lbl_volume = QLabel("--")
        vf.addRow("Volume do Windows", self.lbl_volume)
        chk_vol = QCheckBox("Mostrar aviso de volume no display quando o volume do Windows mudar")
        chk_vol.setChecked(s.show_volume)

        def _vol(val: bool) -> None:
            s.show_volume = val
            s.save()

        chk_vol.toggled.connect(_vol)
        vf.addRow(chk_vol)

        lay.addWidget(g, 1)
        lay.addWidget(v)
        self.ctl.game_changed.connect(self._on_game)
        self.ctl.game_hint.connect(self._on_game_hint)
        self._diag_sig = _Signals()
        self._diag_sig.diag_pct.connect(self._diag_progress)
        self._diag_sig.diag_done.connect(self._diag_done)
        self.ctl.volume_changed.connect(
            lambda p, m: self.lbl_volume.setText("Mudo" if m else f"{p}%"))
        return w

    def _race_toggled(self, on: bool) -> None:
        self.ctl.set_race_simulation(on)
        self.btn_race.setText("Parar simulação de corrida" if on else "Simular corrida (testar o painel sem jogo)")

    def _diag_clicked(self) -> None:
        self.btn_diag.setEnabled(False)
        self.lbl_diag.setStyleSheet("")
        self.lbl_diag.setText("Gravando… continue pilotando (acelere, frie, troque de marcha).")

        def work():
            from desktop.games import diagnostics
            try:
                path = diagnostics.record(progress=lambda p: self._diag_sig.diag_pct.emit(int(p * 100)))
                self._diag_sig.diag_done.emit(True, str(path))
            except Exception as exc:
                import logging
                logging.getLogger(__name__).exception("diagnóstico de jogo falhou")
                self._diag_sig.diag_done.emit(False, str(exc))

        threading.Thread(target=work, name="game-diag", daemon=True).start()

    def _share_toggled(self, on: bool) -> None:
        from desktop.games import remote
        if self._share is not None:
            self._share.stop()
            self._share = None
        self.lbl_share.setVisible(on)
        if not on:
            return
        try:
            self._share = remote.ShareServer()
            self._share.start()
        except OSError as exc:
            self._share = None
            self.lbl_share.setStyleSheet(f"color:{RED}")
            self.lbl_share.setText(f"Não deu para abrir a porta {remote.DEFAULT_PORT}: {exc}")
            return
        ips = remote.lan_addresses() or ["<IP deste PC>"]
        self.lbl_share.setStyleSheet(f"color:{GREEN}")
        self.lbl_share.setText(
            f"Ligado. Endereço: <b>{' ou '.join(f'{ip}:{self._share.port}' for ip in ips)}</b> · "
            f"código <b>{self._share.code}</b><br>No outro PC: <code>python -m desktop.games.remote "
            f"{ips[0]} --code {self._share.code}</code>")

    def _diag_progress(self, pct: int) -> None:
        self.btn_diag.setText(f"Gravando diagnóstico… {pct}%")

    def _diag_done(self, ok: bool, msg: str) -> None:
        self.btn_diag.setEnabled(True)
        self.btn_diag.setText("Gravar diagnóstico do jogo (15 s)")
        if ok:
            self.lbl_diag.setStyleSheet(f"color:{GREEN}")
            self.lbl_diag.setText(f"Pronto: {msg}<br>Mande este arquivo para quem dá suporte.")
            try:
                os.startfile(os.path.dirname(msg))
            except OSError:
                pass
        else:
            self.lbl_diag.setStyleSheet(f"color:{RED}")
            self.lbl_diag.setText(f"Falhou: {msg}")

    def _on_game_hint(self, hint) -> None:
        self.lbl_game_hint.setText(f"⚠ {hint}" if hint else "")
        self.lbl_game_hint.setVisible(bool(hint))

    def _on_game(self, name) -> None:
        self.lbl_game.setText(name or "Nenhum jogo detectado")
        self.lbl_game.setStyleSheet(f"color:{GREEN if name else GREY}; font-weight:600")

    def _refresh_ports(self) -> None:
        cur = self.ctl.settings.port
        self.cb_port.blockSignals(True)
        self.cb_port.clear()
        self.cb_port.addItem("Automático (detecta o ESP32 pelo handshake)", "auto")
        for p in list_device_ports():
            self.cb_port.addItem(p.label, p.device)
        idx = self.cb_port.findData(cur)
        self.cb_port.setCurrentIndex(idx if idx >= 0 else 0)
        self.cb_port.blockSignals(False)

    def _conn_changed(self) -> None:
        s = self.ctl.settings
        s.transport = self.cb_transport.currentData()
        s.port = self.cb_port.currentData() or "auto"
        s.save()
        self.ctl.reconnect()

    def _mode_changed(self) -> None:
        self.ctl.apply_mode(self.cb_mode.currentData(), self.chk_auto.isChecked())

    def _idle_changed(self, v: int) -> None:
        self.ctl.settings.idle_minutes = v
        self.ctl.settings.save()

    def _others_changed(self, v: bool) -> None:
        self.ctl.settings.other_players = v
        self.ctl.settings.save()
        self.ctl.restart_provider()

    def _gpu_changed(self, v: bool) -> None:
        self.ctl.settings.gpu_nvidia = v
        self.ctl.settings.save()
        self.ctl.hw.use_gpu = v

    def _autostart_changed(self, v: bool) -> None:
        try:
            autostart.set_enabled(v)
        except OSError as exc:
            QMessageBox.warning(self, "Iniciar com o Windows", f"Não foi possível alterar: {exc}")

    def _forget(self) -> None:
        if QMessageBox.question(self, "Bluetooth", "O ESP32 vai esquecer todos os computadores pareados. "
                                "Será preciso parear de novo (remova também o dispositivo no Windows). Continuar?") \
                == QMessageBox.StandardButton.Yes:
            self.ctl.bt_forget()

    # -- Logs ---------------------------------------------------------------------
    def _build_logs(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(2000)
        self.log_view.setPlainText("\n".join(memory_handler.lines))
        memory_handler.listeners.append(self._append_log)
        b = QPushButton("Abrir pasta de logs")
        b.clicked.connect(lambda: os.startfile(log_dir()))
        v.addWidget(self.log_view)
        v.addWidget(b, 0, Qt.AlignmentFlag.AlignLeft)
        return w

    def _append_log(self, line: str) -> None:
        QTimer.singleShot(0, lambda: self.log_view.appendPlainText(line))

    # -- Bandeja ---------------------------------------------------------------------
    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(self.icons[GREY], self)
        menu = QMenu()
        menu.addAction("Abrir", self.show_normal)
        modes = menu.addMenu("Tela do ESP32")
        self.tray_modes = QActionGroup(self)
        for sc in SCREENS:
            a = QAction(SCREEN_LABELS[sc], self, checkable=True)
            a.setData(sc)
            a.triggered.connect(lambda _c=False, sc=sc: self.ctl.apply_mode(sc, False))
            self.tray_modes.addAction(a)
            modes.addAction(a)
        menu.addAction("Reconectar", self.ctl.reconnect)
        menu.addAction("Verificar este PC…", self.open_check)
        menu.addSeparator()
        menu.addAction("Sair", self.quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda r: self.show_normal()
                                    if r == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.setToolTip("AuxDeck")
        self.tray.show()

    def show_normal(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _update_hw_activity(self) -> None:
        # coleta de hardware só com o Painel à vista (ou a tela Hardware no ESP32)
        self.ctl.update_hw_activity(self.isVisible() and not self.isMinimized() and self.tabs.currentIndex() == 0)

    def showEvent(self, ev) -> None:
        super().showEvent(ev)
        self._update_hw_activity()

    def hideEvent(self, ev) -> None:
        super().hideEvent(ev)
        self._update_hw_activity()

    def changeEvent(self, ev) -> None:
        super().changeEvent(ev)
        if ev.type() == ev.Type.WindowStateChange:
            self._update_hw_activity()

    def closeEvent(self, ev) -> None:
        if self._quitting or not QSystemTrayIcon.isSystemTrayAvailable():
            ev.accept()
            return
        ev.ignore()
        self.hide()
        if self.ctl.settings.first_run:
            self.tray.showMessage("AuxDeck", "Continuo rodando na bandeja do sistema.")
            self.ctl.settings.first_run = False
            self.ctl.settings.save()

    def quit(self) -> None:
        self._quitting = True
        self.tray.hide()
        self.close()
        from PySide6.QtWidgets import QApplication

        QApplication.quit()

    # -- Sinais do controlador ---------------------------------------------------------
    def _on_status(self, st: LinkStatus) -> None:
        names = {"conectado": ("Conectado", GREEN), "conectando": ("Conectando…", AMBER),
                 "procurando": ("Procurando ESP32…", AMBER), "aguardando": ("Desconectado — nova tentativa em breve", RED),
                 "parado": ("Parado", GREY)}
        text, color = names.get(st.state, (st.state, GREY))
        self.lbl_state.setText(text)
        self.lbl_state.setStyleSheet(f"font-size:16px; font-weight:600; color:{color}")
        self.lbl_port.setText(f"{st.port} ({st.transport})" if st.port else "—")
        d = st.device or {}
        self.lbl_device.setText(f"{d.get('bt_name', d.get('board', '—'))} · firmware {d.get('fw', '?')} · "
                                f"via {d.get('link', '?')}" if st.state == "conectado" else "—")
        rtt = f"{st.rtt_ms:.0f} ms" if st.rtt_ms is not None else "—"
        self.lbl_rtt.setText(f"{rtt} · {st.art_transfers} capas enviadas ({st.art_bytes / 1024:.1f} KB)")
        self.lbl_err.setText(st.last_error or "")
        self.tray.setIcon(self.icons[color])
        self.tray.setToolTip(f"AuxDeck — {text}")
        self.preview_values.link = {"bluetooth": "bt", "usb": "usb"}.get(st.transport or "", "off") \
            if st.state == "conectado" else "off"
        self._last_status = st
        self._update_fw_label()
        self._update_notice()

    # -- firmware, driver e avisos -------------------------------------------------------------
    def _device_fw(self) -> str | None:
        st = getattr(self, "_last_status", None)
        return (st.device or {}).get("fw") if st and st.state == "conectado" else None

    def _update_fw_label(self) -> None:
        if not hasattr(self, "lbl_fw"):
            return
        b = flasher.bundled_firmware()
        dev = self._device_fw()
        app_v = b[1] if b else "não incluso"
        if dev:
            state = "atualização disponível" if flasher.update_available(dev) else "atualizado"
            self.lbl_fw.setText(f"neste app: <b>{app_v}</b> · no painel: <b>{dev}</b> ({state})")
        else:
            self.lbl_fw.setText(f"neste app: <b>{app_v}</b> · painel não conectado")
        if not getattr(self, "_flashing", False):
            self.chk_full.setChecked(dev is None)

    def _refresh_flash_ports(self) -> None:
        cur = self.cb_flash_port.currentData()
        self.cb_flash_port.clear()
        for info in list_device_ports():
            if info.kind == "usb":
                self.cb_flash_port.addItem(info.label, info.device)
        if not self.cb_flash_port.count():
            self.cb_flash_port.addItem("nenhuma porta USB — plugue o ESP32 pelo cabo", None)
        i = self.cb_flash_port.findData(cur)
        self.cb_flash_port.setCurrentIndex(max(0, i))

    def _flash_clicked(self) -> None:
        self._refresh_flash_ports()
        port = self.cb_flash_port.currentData()
        b = flasher.bundled_firmware()
        if not port or not b:
            QMessageBox.warning(self, "Gravar firmware", "Plugue o ESP32 pelo cabo USB (de dados) e tente de novo.")
            return
        full = self.chk_full.isChecked()
        what = ("<b>Instalação nova</b>: TUDO o que estiver no ESP32 será apagado (inclusive outro firmware, que "
                "não poderá ser recuperado)." if full else
                "<b>Atualização</b>: layouts e pareamentos Bluetooth são mantidos.")
        if QMessageBox.question(self, "Gravar firmware",
                                f"Gravar o firmware {b[1]} no ESP32 da porta {port}?<br><br>{what}<br><br>"
                                "Não desconecte o cabo durante a gravação (~1 min).") != QMessageBox.StandardButton.Yes:
            return
        self._flashing = True
        self.btn_flash.setEnabled(False)
        self.flash_bar.setValue(0)
        self.flash_bar.show()
        self.lbl_flash.setText("Preparando…")
        self.ctl.link.stop()  # libera a porta

        def work():
            try:
                v = flasher.flash(port, full, self._sig.flash_line.emit, self._sig.flash_pct.emit)
                self._sig.flash_done.emit(True, f"Firmware {v} gravado. O painel reinicia e o app reconecta sozinho.")
            except Exception as exc:  # noqa: BLE001
                self._sig.flash_done.emit(False, f"Falhou: {exc}")

        threading.Thread(target=work, name="flash", daemon=True).start()

    def _flash_finished(self, ok: bool, text: str) -> None:
        self._flashing = False
        self.btn_flash.setEnabled(True)
        self.flash_bar.setValue(100 if ok else self.flash_bar.value())
        self.lbl_flash.setText(text)
        self.lbl_flash.setStyleSheet(f"color:{GREEN if ok else RED}")
        self.ctl.link.start()
        if not ok:
            QMessageBox.warning(self, "Gravar firmware", text)

    def _check_driver(self) -> None:
        st = getattr(self, "_last_status", None)
        if (st and st.state == "conectado") or getattr(self, "_driver_busy", False):
            return
        self._driver_busy = True

        def work():
            try:
                self._sig.driver.emit(flasher.usb_driver_problem() or "")
            finally:
                self._driver_busy = False

        threading.Thread(target=work, name="driver-check", daemon=True).start()

    def _on_driver(self, chip: str) -> None:
        self._driver_missing = chip
        self._update_notice()

    def _update_notice(self) -> None:
        if not hasattr(self, "notice"):
            return
        st = getattr(self, "_last_status", None)
        connected = bool(st and st.state == "conectado")
        chip = "" if connected else getattr(self, "_driver_missing", "")
        kind, text, btn = "", "", ""
        if chip:
            kind = "driver"
            text = (f"O painel está plugado, mas o Windows ainda não tem o driver USB ({chip}). Com internet, o "
                    "Windows Update costuma instalar sozinho em 1–2 minutos; se não instalar, baixe o driver "
                    "(precisa de administrador) ou use o Bluetooth.")
            btn = "Baixar driver"
        elif connected and flasher.update_available(self._device_fw()):
            kind = "update"
            text = (f"Há um firmware mais novo para o painel ({flasher.bundled_firmware()[1]}; no painel: "
                    f"{self._device_fw()}). A atualização mantém layouts e pareamentos.")
            btn = "Atualizar agora…"
        if kind != self._notice_kind:
            self._notice_kind = kind
            try:
                self.notice_btn.clicked.disconnect()
            except (RuntimeError, TypeError):
                pass
            if kind == "driver":
                url = flasher.DRIVER_URL if chip == "CP210x" else flasher.CH340_URL
                self.notice_btn.clicked.connect(lambda: webbrowser.open(url))
            elif kind == "update":
                self.notice_btn.clicked.connect(self._update_now)
        self.notice_lbl.setText(text)
        self.notice_btn.setText(btn)
        self.notice.setVisible(bool(kind))

    def open_check(self) -> None:
        """Janela de verificação do PC (uma só instância)."""
        from .check_dialog import CheckDialog

        self.show_normal()
        dlg = getattr(self, "_check_dlg", None)
        if dlg is None:
            dlg = self._check_dlg = CheckDialog(self)
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        dlg.refresh()

    def _update_now(self) -> None:
        st = getattr(self, "_last_status", None)
        if st and st.transport == "usb" and st.port:
            i = self.cb_flash_port.findData(st.port)
            if i < 0:
                self._refresh_flash_ports()
                i = self.cb_flash_port.findData(st.port)
            self.cb_flash_port.setCurrentIndex(max(0, i))
            self.chk_full.setChecked(False)
            self._flash_clicked()
        else:
            QMessageBox.information(self, "Atualizar firmware",
                                    "A atualização é feita pelo cabo USB. Plugue o painel por USB e use "
                                    "Conexão e modos → Firmware do painel.")

    def _on_media(self, state, art) -> None:
        from desktop.media.bridge import media_message

        self.preview_values.set_media(media_message(state, art))
        if state is None:
            self.lbl_title.setText("Nada tocando" if self.ctl.provider_error is None
                                   else f"Captura indisponível: {self.ctl.provider_error}")
            for x in (self.lbl_artist, self.lbl_album, self.lbl_pos, self.lbl_src):
                x.setText("")
            self.art.clear()
            self.editor.set_artwork(None)
            return
        self.lbl_title.setText(state.title or "(sem título)")
        self.lbl_artist.setText(state.artist or "")
        self.lbl_album.setText(state.album or "")
        self.lbl_src.setText(f"Fonte: {friendly_source(state.source_app)}"
                             + (f" · capa {art.width}x{art.height}, {len(art.jpeg)} B" if art else " · sem capa"))
        if art:
            img = Image.open(io.BytesIO(art.jpeg))
            self.art.setPixmap(pil_to_qpixmap(img).scaled(144, 144))
            self.editor.set_artwork(img)
        else:
            self.art.clear()
            self.editor.set_artwork(None)
        self._refresh_position()

    def _refresh_position(self) -> None:
        st = self.ctl.media
        if not st:
            return
        from desktop.layout_editor.render import fmt_time

        pos = st.position_now()
        dur = st.duration_ms
        txt = ("▶ " if st.playing else "❚❚ ") + (fmt_time(pos) if pos is not None else "--:--")
        txt += " / " + (fmt_time(dur) if dur else "--:--")
        self.lbl_pos.setText(txt)

    def _on_telemetry_sample(self, values: dict | None) -> None:
        """Telemetria do jogo para a prévia "Ao vivo" do editor (antes só chegava ao ESP32)."""
        self.preview_values.set_telemetry(values)

    def _on_hw(self, msg: dict) -> None:
        self.preview_values.set_prefixed("hw.", msg)
        parts = [f"CPU {msg.get('cpu', '--')}%", f"RAM {msg.get('ram', '--')}%",
                 f"GPU {msg.get('gpu', '--')}%" + (f" {msg['gpu_temp']} °C" if "gpu_temp" in msg else ""),
                 f"Disco {msg.get('disk', '--')}%", f"Rede ↓{msg.get('net_down', '--')} ↑{msg.get('net_up', '--')}",
                 f"Bateria {msg.get('battery', '--')}% {msg.get('power', '')}"]
        self.lbl_hw.setText("  ·  ".join(parts))

    def _on_device_event(self, msg: dict) -> None:
        t = msg.get("type")
        if t == "status":
            self.lbl_dev_status.setText(
                f"ESP32: heap livre {msg.get('heap', 0) / 1024:.0f} KB (mín. {msg.get('heap_min', 0) / 1024:.0f} KB, "
                f"maior bloco {msg.get('heap_block', 0) / 1024:.0f} KB) · tela {msg.get('screen')} · "
                f"quadro {msg.get('frame_us', 0) / 1000:.1f} ms (máx. {msg.get('frame_us_max', 0) / 1000:.1f}) · "
                f"flash {msg.get('fs_used', 0) // 1024}/{msg.get('fs_total', 0) // 1024} KB · "
                f"capas recebidas {msg.get('art_rx')} · cache {msg.get('art_cache_hits')} · "
                f"erros CRC usb/bt {msg.get('crc_err_usb')}/{msg.get('crc_err_bt')} · "
                f"pareados {msg.get('bt_bonded')} · no ar há {msg.get('uptime_s')} s")
        elif t == "ack" and msg.get("ref") == "layout":
            self.editor.on_device_ack(msg)
        elif t == "error":
            self.lbl_dev_status.setText(f"ESP32 informou erro: {msg.get('msg')}")

    def _on_mode(self, mode: str, auto: bool) -> None:
        for w, v in ((self.cb_mode, SCREENS.index(mode)),):
            w.blockSignals(True)
            w.setCurrentIndex(v)
            w.blockSignals(False)
        self.chk_auto.blockSignals(True)
        self.chk_auto.setChecked(auto)
        self.chk_auto.blockSignals(False)
        for a in self.tray_modes.actions():
            a.setChecked(a.data() == mode and not auto)

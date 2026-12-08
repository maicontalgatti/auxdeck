"""Editor visual de layouts (sem recompilar o firmware).

Recursos: galeria de modelos (embutidos + "Meus modelos"), desfazer/refazer, copiar/colar entre telas,
ímã (bordas/centros + grade), alinhamento na tela, seletor de dados com descrição, propriedades por
tipo de elemento e prévia com dados reais, de exemplo ou de corrida simulada.
"""

from __future__ import annotations

import json
import time
from typing import Callable

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QColorDialog, QComboBox,
                               QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListView, QListWidget,
                               QListWidgetItem, QMenu, QMessageBox, QPushButton, QScrollArea, QSpinBox,
                               QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from .canvas import LayoutCanvas, pil_to_qpixmap
from .model import (ALIGNS, KEY_GROUPS, KNOWN_KEYS, MAX_LAYOUT_BYTES, MAX_WIDGETS, SCREEN_H, SCREEN_LABELS,
                    SCREEN_W, SCREENS, WIDGET_LABELS, WIDGET_TYPES, LayoutError, clone, new_widget,
                    validate_layout)
from .presets import Preset, all_presets, delete_user_preset, sample_art, sample_values, save_user_preset
from .render import PreviewRenderer, SimValues

TYPE_LABELS = WIDGET_LABELS
FONT_LABELS = {1: "1 — pequena (13 px)", 2: "2 — normal (16 px)", 3: "3 — título (21 px)",
               4: "4 — grande (30 px)", 5: "5 — relógio (52 px)", 6: "6 — gigante, só números (88 px)"}
CLIP_MARK = "esp32-companion-widget"
HISTORY_MAX = 100
MARGIN = 8

# Quais propriedades cada tipo usa (o resto fica escondido) e rótulos específicos.
COMMON = {"id", "type", "x", "y", "w", "h", "visible"}
PROPS = {
    "text": {"font", "color", "bg", "bind", "text", "placeholder", "align", "scroll"},
    "artwork": {"radius"},
    "progress": {"color", "color2", "bg", "bind", "max", "warn"},
    "bar": {"color", "color2", "bg", "bind", "max", "warn", "radius"},
    "rect": {"color", "radius"},
    "link": {"color", "bg"},
    "play": {"color", "color2", "bg"},
    "eq": {"color", "color2", "bg"},
    "pulse": {"color", "bg"},
    "tile": {"font", "color", "color2", "bg", "bind", "text", "placeholder", "align", "label", "warn", "low",
             "radius"},
    "gauge": {"font", "color", "color2", "bg", "bind", "text", "label", "max", "warn", "radius"},
    "shift": {"color", "color2", "bg", "bind", "max", "low", "warn", "n", "radius"},
}
LABELS = {
    "default": {"color": "Cor", "color2": "Cor 2 / trilho", "bg": "Fundo", "radius": "Raio", "warn": "Alerta ≥",
                "low": "Alerta <", "max": "Máximo", "text": "Texto/modelo", "label": "Rótulo", "n": "Segmentos"},
    "tile": {"color": "Cor do valor", "color2": "Cor do alarme", "bg": "Fundo do quadro", "warn": "Alarme ≥",
             "low": "Alarme <"},
    "gauge": {"color2": "Cor do trilho", "radius": "Espessura", "text": "Texto no centro"},
    "shift": {"color": "Cor do corte (pisca)", "color2": "LED apagado", "low": "Acende a partir de",
              "warn": "Pisca a partir de"},
    "play": {"color2": "Cor pausado"},
    "eq": {"color2": "Cor parado"},
}


class ColorButton(QPushButton):
    def __init__(self, on_change: Callable[[str | None], None], allow_none: bool = False):
        super().__init__()
        self._on_change = on_change
        self._allow_none = allow_none
        self.value: str | None = None
        self.clicked.connect(self._pick)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda _p: self._clear())

    def set_value(self, v: str | None) -> None:
        self.value = v
        if v:
            fg = "#000" if QColor(v).lightness() > 140 else "#fff"
            self.setStyleSheet(f"background:{v}; color:{fg}; border:1px solid #555; padding:3px;")
            self.setText(v.upper())
        else:
            self.setStyleSheet("")
            self.setText("(padrão)")

    def _pick(self) -> None:
        c = QColorDialog.getColor(QColor(self.value or "#FFFFFF"), self, "Cor")
        if c.isValid():
            self.set_value(c.name().upper())
            self._on_change(self.value)

    def _clear(self) -> None:
        if self._allow_none:
            self.set_value(None)
            self._on_change(None)


# --- seletor de dados ----------------------------------------------------------------------
class KeyPicker(QDialog):
    """Lista todas as chaves por grupo, com descrição, busca e o valor atual na prévia."""

    def __init__(self, values: SimValues, parent=None, numeric_only: bool = False):
        super().__init__(parent)
        self.setWindowTitle("Escolher dado")
        self.resize(560, 520)
        self.key: str | None = None
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar (ex.: óleo, rpm, cpu, pneu)…")
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Chave", "O que é", "Agora"])
        self.tree.setColumnWidth(0, 170)
        self.tree.setColumnWidth(1, 250)
        for group, keys in KEY_GROUPS.items():
            g = QTreeWidgetItem([group])
            g.setFlags(Qt.ItemFlag.ItemIsEnabled)
            for k, desc in keys.items():
                cur = values.str(k)
                it = QTreeWidgetItem([k, desc, cur if cur is not None else ""])
                it.setData(0, Qt.ItemDataRole.UserRole, k)
                g.addChild(it)
            self.tree.addTopLevelItem(g)
        self.tree.expandAll()
        self.search.textChanged.connect(self._filter)
        self.tree.itemDoubleClicked.connect(lambda it, _c: self._accept_item(it))
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(lambda: self._accept_item(self.tree.currentItem()))
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(self.search)
        lay.addWidget(self.tree, 1)
        if numeric_only:
            lay.addWidget(QLabel("Barras, arcos, LEDs e alarmes precisam de um dado numérico."))
        lay.addWidget(bb)
        self.search.setFocus()

    def _filter(self, text: str) -> None:
        import unicodedata

        def norm(s: str) -> str:
            return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")

        q = norm(text.strip())
        for i in range(self.tree.topLevelItemCount()):
            g = self.tree.topLevelItem(i)
            any_vis = False
            for j in range(g.childCount()):
                c = g.child(j)
                vis = not q or q in norm(c.text(0) + " " + c.text(1) + " " + g.text(0))
                c.setHidden(not vis)
                any_vis |= vis
            g.setHidden(not any_vis)

    def _accept_item(self, it) -> None:
        k = it.data(0, Qt.ItemDataRole.UserRole) if it else None
        if k:
            self.key = k
            self.accept()


# --- galeria de modelos ----------------------------------------------------------------------
class PresetGallery(QDialog):
    def __init__(self, screen: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Modelos prontos")
        self.resize(980, 640)
        self.chosen: Preset | None = None
        self._renderer = PreviewRenderer()
        self._values = sample_values()
        self._art = sample_art()
        self._thumbs: dict[str, QIcon] = {}

        self.filter = QComboBox()
        self.filter.addItem("Todas as telas", None)
        for s in SCREENS:
            self.filter.addItem(SCREEN_LABELS[s], s)
        self.filter.setCurrentIndex(SCREENS.index(screen) + 1)
        self.only_mine = QCheckBox("Só meus modelos")
        self.list = QListWidget()
        self.list.setViewMode(QListView.ViewMode.IconMode)
        self.list.setIconSize(QSize(256, 192))
        self.list.setGridSize(QSize(280, 232))
        self.list.setResizeMode(QListView.ResizeMode.Adjust)
        self.list.setMovement(QListView.Movement.Static)
        self.list.setWordWrap(True)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.desc = QLabel()
        self.desc.setWordWrap(True)
        self.desc.setMinimumHeight(40)

        self.b_apply = QPushButton("Usar este modelo")
        self.b_apply.setDefault(True)
        self.b_delete = QPushButton("Apagar (meus)")
        b_import = QPushButton("Importar arquivo…")
        b_open = QPushButton("Abrir pasta dos meus modelos")
        b_close = QPushButton("Fechar")
        self.b_apply.clicked.connect(self._apply)
        self.b_delete.clicked.connect(self._delete)
        b_import.clicked.connect(self._import)
        b_open.clicked.connect(self._open_dir)
        b_close.clicked.connect(self.reject)
        self.list.itemDoubleClicked.connect(lambda _i: self._apply())
        self.list.currentItemChanged.connect(lambda *_: self._sel_changed())
        self.filter.currentIndexChanged.connect(lambda _i: self._fill())
        self.only_mine.toggled.connect(lambda _v: self._fill())

        top = QHBoxLayout()
        top.addWidget(QLabel("Tela:"))
        top.addWidget(self.filter)
        top.addWidget(self.only_mine)
        top.addStretch(1)
        btns = QHBoxLayout()
        for b in (b_import, b_open, self.b_delete):
            btns.addWidget(b)
        btns.addStretch(1)
        btns.addWidget(self.b_apply)
        btns.addWidget(b_close)
        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(self.list, 1)
        lay.addWidget(self.desc)
        lay.addLayout(btns)
        self._fill()

    def _icon(self, p: Preset) -> QIcon:
        key = f"{p.builtin}:{p.id}"
        if key not in self._thumbs:
            img = self._renderer.render(p.layout, self._values, self._art, now=time.monotonic() + 0.9)
            self._thumbs[key] = QIcon(pil_to_qpixmap(img.resize((256, 192))))
        return self._thumbs[key]

    def _fill(self) -> None:
        self.list.clear()
        screen = self.filter.currentData()
        for p in all_presets():
            if (screen and p.screen != screen) or (self.only_mine.isChecked() and p.builtin):
                continue
            label = p.name if p.builtin else f"★ {p.name}"
            if not screen:
                label += f"\n({SCREEN_LABELS.get(p.screen, p.screen)})"
            it = QListWidgetItem(self._icon(p), label)
            it.setData(Qt.ItemDataRole.UserRole, p)
            it.setToolTip(p.description)
            self.list.addItem(it)
        if self.list.count():
            self.list.setCurrentRow(0)
        self._sel_changed()

    def _cur(self) -> Preset | None:
        it = self.list.currentItem()
        return it.data(Qt.ItemDataRole.UserRole) if it else None

    def _sel_changed(self) -> None:
        p = self._cur()
        self.b_apply.setEnabled(p is not None)
        self.b_delete.setEnabled(p is not None and not p.builtin)
        if p:
            n = len(p.layout["widgets"])
            origin = "modelo embutido" if p.builtin else "meu modelo"
            self.desc.setText(f"<b>{p.name}</b> — {SCREEN_LABELS.get(p.screen, p.screen)} · {n} elementos · "
                              f"{origin}<br>{p.description}")
        else:
            self.desc.setText("Nenhum modelo para este filtro.")

    def _apply(self) -> None:
        self.chosen = self._cur()
        if self.chosen:
            self.accept()

    def _delete(self) -> None:
        p = self._cur()
        if p and not p.builtin and QMessageBox.question(self, "Apagar", f"Apagar o modelo '{p.name}'?") \
                == QMessageBox.StandardButton.Yes:
            delete_user_preset(p)
            self._fill()

    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Importar modelo ou layout", "", "JSON (*.json)")
        if not path:
            return
        try:
            data = json.loads(open(path, encoding="utf-8").read())
            layout = data.get("layout", data)
            validate_layout(layout)
            name = data.get("name") or path.replace("\\", "/").rsplit("/", 1)[-1].rsplit(".", 1)[0]
            save_user_preset(name, layout, data.get("description", "Importado"))
        except (OSError, ValueError, AttributeError, LayoutError) as exc:
            QMessageBox.warning(self, "Importar", f"Arquivo inválido:\n{exc}")
            return
        self.only_mine.setChecked(True)
        self._fill()

    def _open_dir(self) -> None:
        import os

        from .presets import user_presets_dir
        os.startfile(str(user_presets_dir()))  # noqa: S606 — abre o Explorer na pasta do usuário


# --- editor ----------------------------------------------------------------------------------
class LayoutEditor(QWidget):
    def __init__(self, layouts: dict[str, dict], values: SimValues,
                 on_save: Callable[[dict], None], on_send: Callable[[dict], bool],
                 on_reset: Callable[[str], dict], on_device_reset: Callable[[str], bool],
                 parent=None):
        super().__init__(parent)
        self.layouts = {k: clone(v) for k, v in layouts.items()}
        self.on_save, self.on_send, self.on_reset, self.on_device_reset = on_save, on_send, on_reset, on_device_reset
        self.screen = "spotify"
        self._loading = False
        self._undo: dict[str, list[str]] = {s: [] for s in SCREENS}
        self._redo: dict[str, list[str]] = {s: [] for s in SCREENS}
        self._last_tag: tuple[str, float] | None = None
        self._saved: dict[str, str] = {s: self._dump(s) for s in self.layouts}

        # dados da prévia: reais (do PC) / exemplo / corrida simulada
        self.real_values = values
        self.real_artwork = None
        self.sample_values = sample_values()
        self._sim = None
        self._sim_timer = QTimer(self)
        self._sim_timer.timeout.connect(self._sim_tick)

        self.canvas = LayoutCanvas(values, editable=True)
        self.canvas.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.canvas.selected.connect(self._select)
        self.canvas.geometry_changed.connect(lambda _i: (self._load_props(), self._validate()))
        self.canvas.edit_started.connect(lambda: self._checkpoint())
        self.canvas.grid = 4

        self._build_toolbar()
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self._select_from_list)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(lambda p: self._context_menu(self.list.mapToGlobal(p)))
        self.canvas.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.canvas.customContextMenuRequested.connect(lambda p: self._context_menu(self.canvas.mapToGlobal(p)))
        self.form = QFormLayout()
        self._rows: dict[str, QWidget] = {}
        self._build_props()
        props = QWidget()
        props.setLayout(self.form)
        scroll = QScrollArea()
        scroll.setWidget(props)
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(330)

        right = QVBoxLayout()
        right.addWidget(QLabel("Elementos (de baixo para cima na ordem de desenho)"))
        right.addWidget(self.list, 2)
        right.addWidget(QLabel("Propriedades"))
        right.addWidget(scroll, 3)

        self.msg = QLabel()
        self.msg.setWordWrap(True)
        bottom = QHBoxLayout()
        for text, fn in (("Importar…", self._import), ("Exportar…", self._export),
                         ("Restaurar padrão", self._reset)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            bottom.addWidget(b)
        bottom.addStretch(1)
        for text, fn, primary in (("Salvar", self._save, False), ("Salvar e enviar ao ESP32", self._send, True),
                                  ("Restaurar no ESP32", self._device_reset, False)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            if primary:
                b.setStyleSheet("font-weight:bold")
            bottom.addWidget(b)

        left = QVBoxLayout()
        left.addWidget(self.canvas, 0, Qt.AlignmentFlag.AlignTop)
        left.addLayout(self.view_row)
        hint = QLabel("Arraste para mover · alça verde redimensiona · ímã encaixa em bordas/centros (linha rosa; "
                      "segure Alt para soltar livre) · setas = 1 px, Shift+setas = 10 px · Ctrl+Z/Ctrl+Y desfazer/"
                      "refazer · Ctrl+C/V copiar e colar (entre telas também) · Ctrl+D duplicar · Del remover · "
                      "botão direito = mais opções")
        hint.setStyleSheet("color:#888")
        hint.setWordWrap(True)
        hint.setMaximumWidth(SCREEN_W * 2 + 2)
        left.addWidget(hint)
        left.addWidget(self.msg)
        left.addStretch(1)
        main = QHBoxLayout()
        main.addLayout(left, 0)
        main.addLayout(right, 1)
        outer = QVBoxLayout(self)
        outer.addLayout(self.top1)
        outer.addLayout(self.top2)
        outer.addLayout(main, 1)
        outer.addLayout(bottom)

        for seq, fn in ((QKeySequence.StandardKey.Undo, self.undo), (QKeySequence.StandardKey.Redo, self.redo),
                        ("Ctrl+Shift+Z", self.redo), (QKeySequence.StandardKey.Copy, self._copy),
                        (QKeySequence.StandardKey.Paste, self._paste), ("Ctrl+D", self._duplicate),
                        (QKeySequence.StandardKey.Delete, self._remove), ("Ctrl+S", self._save),
                        ("PgUp", lambda: self._move(1)), ("PgDown", lambda: self._move(-1))):
            sc = QShortcut(QKeySequence(seq), self)
            sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            sc.activated.connect(fn)
        self._switch("spotify")

    # -- barra de ferramentas ------------------------------------------------------------------
    def _tool(self, text: str, fn=None, tip: str = "", menu: QMenu | None = None) -> QToolButton:
        b = QToolButton()
        b.setText(text)
        b.setToolTip(tip)
        b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        if fn:
            b.clicked.connect(fn)
        if menu:
            b.setMenu(menu)
            b.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        return b

    def _build_toolbar(self) -> None:
        self.screen_box = QComboBox()
        for s in SCREENS:
            self.screen_box.addItem(SCREEN_LABELS[s], s)
        self.screen_box.currentIndexChanged.connect(lambda _i: self._switch(self.screen_box.currentData()))
        gallery = QPushButton("🎨 Modelos prontos…")
        gallery.setStyleSheet("font-weight:bold")
        gallery.clicked.connect(self._open_gallery)
        save_tpl = QPushButton("Salvar como modelo…")
        save_tpl.clicked.connect(self._save_as_preset)

        add_menu = QMenu(self)
        groups = (("Texto e formas", ("text", "rect")),
                  ("Painel de corrida / injeção", ("tile", "gauge", "shift")),
                  ("Barras", ("bar", "progress")),
                  ("Música e ícones", ("artwork", "play", "eq", "link", "pulse")))
        for title, types in groups:
            sec = add_menu.addSection(title)
            sec.setEnabled(False)
            for t in types:
                add_menu.addAction(TYPE_LABELS[t], lambda t=t: self._add(t))

        align_menu = QMenu(self)
        for text, fn in (("Encostar à esquerda", lambda w: w.update(x=MARGIN)),
                         ("Centralizar na horizontal", lambda w: w.update(x=(SCREEN_W - w["w"]) // 2)),
                         ("Encostar à direita", lambda w: w.update(x=SCREEN_W - MARGIN - w["w"])),
                         (None, None),
                         ("Encostar no topo", lambda w: w.update(y=MARGIN)),
                         ("Centralizar na vertical", lambda w: w.update(y=(SCREEN_H - w["h"]) // 2)),
                         ("Encostar embaixo", lambda w: w.update(y=SCREEN_H - MARGIN - w["h"])),
                         (None, None),
                         ("Largura total (com margem)", lambda w: w.update(x=MARGIN, w=SCREEN_W - 2 * MARGIN)),
                         ("Tela inteira", lambda w: w.update(x=0, y=0, w=SCREEN_W, h=SCREEN_H)),
                         ("Arredondar posição na grade", self._round_to_grid)):
            if text is None:
                align_menu.addSeparator()
            else:
                align_menu.addAction(text, lambda fn=fn: self._geom(fn))

        self.grid_box = QComboBox()
        for label, g in (("Grade: livre", 0), ("Grade: 2 px", 2), ("Grade: 4 px", 4), ("Grade: 8 px", 8),
                         ("Grade: 16 px", 16)):
            self.grid_box.addItem(label, g)
        self.grid_box.setCurrentIndex(2)
        self.grid_box.currentIndexChanged.connect(lambda _i: self._set_grid())
        self.snap_chk = QCheckBox("Ímã")
        self.snap_chk.setChecked(True)
        self.snap_chk.setToolTip("Encaixa nas bordas e centros dos outros elementos e da tela")
        self.snap_chk.toggled.connect(lambda v: setattr(self.canvas, "snap_edges", bool(v)))
        self.outline_chk = QCheckBox("Contornos")
        self.outline_chk.setChecked(True)
        self.outline_chk.toggled.connect(lambda v: (setattr(self.canvas, "show_outlines", bool(v)),
                                                    self.canvas.update()))
        self.data_box = QComboBox()
        self.data_box.addItem("Prévia: dados reais do PC", "real")
        self.data_box.addItem("Prévia: dados de exemplo", "sample")
        self.data_box.addItem("Prévia: corrida simulada", "race")
        self.data_box.currentIndexChanged.connect(lambda _i: self._set_data_mode())

        self.top1 = QHBoxLayout()
        self.top1.addWidget(QLabel("Tela:"))
        self.top1.addWidget(self.screen_box)
        self.top1.addWidget(gallery)
        self.top1.addWidget(save_tpl)
        self.top1.addStretch(1)
        self.top1.addWidget(self.data_box)

        self.top2 = QHBoxLayout()
        self.b_undo = self._tool("↶ Desfazer", self.undo, "Ctrl+Z")
        self.b_redo = self._tool("↷ Refazer", self.redo, "Ctrl+Y")
        for b in (self._tool("＋ Adicionar", menu=add_menu, tip="Novo elemento"), self.b_undo, self.b_redo,
                  self._tool("Copiar", self._copy, "Ctrl+C"), self._tool("Colar", self._paste, "Ctrl+V"),
                  self._tool("Duplicar", self._duplicate, "Ctrl+D"), self._tool("Remover", self._remove, "Del"),
                  self._tool("▲ Frente", lambda: self._move(1), "Desenhar por cima (PgUp)"),
                  self._tool("▼ Trás", lambda: self._move(-1), "Desenhar por baixo (PgDown)"),
                  self._tool("Alinhar ▾", menu=align_menu)):
            self.top2.addWidget(b)
        self.top2.addStretch(1)
        self.view_row = QHBoxLayout()
        self.view_row.addWidget(self.grid_box)
        self.view_row.addWidget(self.snap_chk)
        self.view_row.addWidget(self.outline_chk)
        self.view_row.addStretch(1)

    # -- propriedades ----------------------------------------------------------------------------
    def _build_props(self) -> None:
        self.p_id = QLineEdit()
        self.p_id.setMaxLength(15)
        self.p_type = QLabel()
        self.p_x, self.p_y, self.p_w, self.p_h = (QSpinBox() for _ in range(4))
        for sb, mx in ((self.p_x, SCREEN_W - 1), (self.p_y, SCREEN_H - 1), (self.p_w, SCREEN_W), (self.p_h, SCREEN_H)):
            sb.setRange(0 if sb in (self.p_x, self.p_y) else 1, mx)
        pos = QHBoxLayout()
        for lbl, sb in (("X", self.p_x), ("Y", self.p_y)):
            pos.addWidget(QLabel(lbl))
            pos.addWidget(sb, 1)
        size = QHBoxLayout()
        for lbl, sb in (("L", self.p_w), ("A", self.p_h)):
            size.addWidget(QLabel(lbl))
            size.addWidget(sb, 1)
        self.p_font = QComboBox()
        for k, v in FONT_LABELS.items():
            self.p_font.addItem(v, k)
        self.p_color = ColorButton(lambda v: self._set("color", v))
        self.p_color2 = ColorButton(lambda v: self._set("color2", v), allow_none=True)
        self.p_bg = ColorButton(lambda v: self._set("bg", v), allow_none=True)
        self.p_bind = QComboBox()
        self.p_bind.setEditable(True)
        self.p_bind.addItem("")
        for k, desc in KNOWN_KEYS.items():
            self.p_bind.addItem(k)
            self.p_bind.setItemData(self.p_bind.count() - 1, desc, Qt.ItemDataRole.ToolTipRole)
        b_pick = QPushButton("…")
        b_pick.setToolTip("Escolher dado da lista (com descrição)")
        b_pick.setFixedWidth(28)
        b_pick.clicked.connect(self._pick_bind)
        self.bind_desc = QLabel()
        self.bind_desc.setStyleSheet("color:#888")
        bind_row = QHBoxLayout()
        bind_row.addWidget(self.p_bind, 1)
        bind_row.addWidget(b_pick)
        self.p_text = QLineEdit()
        self.p_text.setPlaceholderText("ex.: CPU {hw.cpu}%  (vazio = usa o dado)")
        b_ins = QPushButton("+{…}")
        b_ins.setToolTip("Inserir um dado no texto")
        b_ins.setFixedWidth(40)
        b_ins.clicked.connect(self._insert_key)
        text_row = QHBoxLayout()
        text_row.addWidget(self.p_text, 1)
        text_row.addWidget(b_ins)
        self.p_placeholder = QLineEdit()
        self.p_placeholder.setPlaceholderText("mostrado quando o dado não existe")
        self.p_label = QLineEdit()
        self.p_label.setMaxLength(23)
        self.p_label.setPlaceholderText("ex.: ÁGUA °C")
        self.p_align = QComboBox()
        for a, lbl in zip(ALIGNS, ("esquerda", "centro", "direita")):
            self.p_align.addItem(lbl, a)
        self.p_scroll = QCheckBox("rolar texto longo")
        self.p_visible = QCheckBox("visível")

        def num(lo, hi, special=None, dec=1):
            sb = QDoubleSpinBox()
            sb.setRange(lo, hi)
            sb.setDecimals(dec)
            if special:
                sb.setSpecialValueText(special)
            return sb

        self.p_max = num(0.01, 100000, dec=2)
        self.p_warn = num(-1, 100000, "(sem)")
        self.p_low = num(-1, 100000, "(sem)")
        self.p_radius = QSpinBox()
        self.p_radius.setRange(0, 60)
        self.p_n = QSpinBox()
        self.p_n.setRange(1, 24)

        def wrap(layout) -> QWidget:
            w = QWidget()
            layout.setContentsMargins(0, 0, 0, 0)
            w.setLayout(layout)
            return w

        rows = [("id", "Id", self.p_id), ("type", "Tipo", self.p_type), ("x", "Posição", wrap(pos)),
                ("y", "Tamanho", wrap(size)), ("bind", "Dado (bind)", wrap(bind_row)),
                ("bind_desc", "", self.bind_desc), ("text", "Texto/modelo", wrap(text_row)),
                ("label", "Rótulo", self.p_label), ("placeholder", "Se vazio", self.p_placeholder),
                ("font", "Fonte", self.p_font), ("align", "Alinhamento", self.p_align),
                ("color", "Cor", self.p_color), ("color2", "Cor 2", self.p_color2), ("bg", "Fundo", self.p_bg),
                ("max", "Máximo", self.p_max), ("low", "Alerta <", self.p_low), ("warn", "Alerta ≥", self.p_warn),
                ("n", "Segmentos", self.p_n), ("radius", "Raio", self.p_radius), ("scroll", "", self.p_scroll),
                ("visible", "", self.p_visible)]
        for key, label, w in rows:
            self.form.addRow(label, w)
            self._rows[key] = w

        self.p_id.textEdited.connect(lambda v: self._set("id", v, refresh_list=True, tag="id"))
        for key, sb in (("x", self.p_x), ("y", self.p_y), ("w", self.p_w), ("h", self.p_h),
                        ("radius", self.p_radius), ("n", self.p_n)):
            sb.valueChanged.connect(lambda v, key=key: self._set(key, int(v), tag=key))
        self.p_font.currentIndexChanged.connect(lambda _i: self._set("font", self.p_font.currentData()))
        self.p_bind.currentTextChanged.connect(lambda v: self._set("bind", v.strip() or None, refresh_list=True,
                                                                   tag="bind"))
        self.p_text.textEdited.connect(lambda v: self._set("text", v or None, refresh_list=True, tag="text"))
        self.p_label.textEdited.connect(lambda v: self._set("label", v or None, tag="label"))
        self.p_placeholder.textEdited.connect(lambda v: self._set("placeholder", v or None, tag="ph"))
        self.p_align.currentIndexChanged.connect(lambda _i: self._set("align", self.p_align.currentData()))
        self.p_scroll.toggled.connect(lambda v: self._set("scroll", True if v else None))
        self.p_visible.toggled.connect(lambda v: self._set("visible", None if v else False, refresh_list=True))
        self.p_max.valueChanged.connect(lambda v: self._set("max", int(v) if float(v).is_integer() else float(v),
                                                            tag="max"))
        self.p_warn.valueChanged.connect(lambda v: self._set("warn", None if v < 0 else self._num(v), tag="warn"))
        self.p_low.valueChanged.connect(lambda v: self._set("low", None if v < 0 else self._num(v), tag="low"))

    @staticmethod
    def _num(v: float):
        return int(v) if float(v).is_integer() else round(float(v), 2)

    def _apply_visibility(self, w: dict | None) -> None:
        keys = COMMON | PROPS.get(w["type"], set()) if w else set(self._rows)
        if w and "bind" in keys:
            keys = keys | {"bind_desc"}
        labels = {**LABELS["default"], **(LABELS.get(w["type"], {}) if w else {})}
        for key, field in self._rows.items():
            self.form.setRowVisible(field, key in keys or key in ("id", "type", "x", "y"))
            if key in labels:
                lbl = self.form.labelForField(field)
                if lbl:
                    lbl.setText(labels[key])

    @property
    def layout(self) -> dict:
        return self.layouts[self.screen]

    def _cur(self) -> dict | None:
        ws = self.layout["widgets"]
        return ws[self.canvas.sel] if 0 <= self.canvas.sel < len(ws) else None

    def _set(self, key: str, value, refresh_list: bool = False, tag: str | None = None) -> None:
        if self._loading:
            return
        w = self._cur()
        if w is None:
            return
        if w.get(key) == value or (value is None and key not in w):
            return
        self._checkpoint(f"{self.canvas.sel}:{tag}" if tag else None)
        if value is None or value == "":
            w.pop(key, None)
        else:
            w[key] = value
        if key in ("x", "y", "w", "h"):  # mantém dentro da tela
            w["w"] = min(w["w"], SCREEN_W - w["x"])
            w["h"] = min(w["h"], SCREEN_H - w["y"])
        if key == "bind":
            self.bind_desc.setText(KNOWN_KEYS.get(value or "", ""))
        if refresh_list:
            self._refresh_list(keep=True)
        self.canvas.update()
        self._validate()

    def _load_props(self) -> None:
        w = self._cur()
        self._loading = True
        try:
            self._apply_visibility(w)
            for field in self._rows.values():
                field.setEnabled(w is not None)
            if not w:
                self.p_type.setText("(nada selecionado — clique num elemento)")
                return
            self.p_id.setText(w.get("id", ""))
            self.p_type.setText(TYPE_LABELS.get(w["type"], w["type"]))
            self.p_x.setValue(w["x"])
            self.p_y.setValue(w["y"])
            self.p_w.setValue(w["w"])
            self.p_h.setValue(w["h"])
            self.p_font.setCurrentIndex(max(0, w.get("font", 2) - 1))
            self.p_color.set_value(w.get("color"))
            self.p_color2.set_value(w.get("color2"))
            self.p_bg.set_value(w.get("bg"))
            self.p_bind.setCurrentText(w.get("bind", ""))
            self.bind_desc.setText(KNOWN_KEYS.get(w.get("bind", ""), ""))
            self.p_text.setText(w.get("text", ""))
            self.p_label.setText(w.get("label", ""))
            self.p_placeholder.setText(w.get("placeholder", ""))
            self.p_align.setCurrentIndex(max(0, ALIGNS.index(w.get("align", "left"))))
            self.p_scroll.setChecked(bool(w.get("scroll", False)))
            self.p_visible.setChecked(bool(w.get("visible", True)))
            self.p_max.setValue(float(w.get("max", 100)))
            self.p_warn.setValue(float(w.get("warn", -1)))
            self.p_low.setValue(float(w["low"]) if w.get("low") is not None else -1)
            self.p_radius.setValue(int(w.get("radius", 0)))
            self.p_n.setValue(int(w.get("n", 10)))
        finally:
            self._loading = False

    def _pick_bind(self) -> None:
        w = self._cur()
        if not w:
            return
        dlg = KeyPicker(self.canvas.values, self, numeric_only=w["type"] in ("bar", "progress", "gauge", "shift"))
        if dlg.exec() and dlg.key:
            self.p_bind.setCurrentText(dlg.key)

    def _insert_key(self) -> None:
        if not self._cur():
            return
        dlg = KeyPicker(self.canvas.values, self)
        if dlg.exec() and dlg.key:
            self.p_text.insert("{" + dlg.key + "}")
            self._set("text", self.p_text.text() or None, refresh_list=True)

    # -- desfazer / refazer ---------------------------------------------------------------------
    def _dump(self, screen: str | None = None) -> str:
        return json.dumps(self.layouts[screen or self.screen], ensure_ascii=False, sort_keys=True)

    def _checkpoint(self, tag: str | None = None) -> None:
        """Guarda o estado atual antes de uma alteração. Edições seguidas no mesmo campo viram um passo só."""
        now = time.monotonic()
        if tag and self._last_tag and self._last_tag[0] == f"{self.screen}:{tag}" and now - self._last_tag[1] < 1.5:
            self._last_tag = (self._last_tag[0], now)
            return
        self._last_tag = (f"{self.screen}:{tag}", now) if tag else None
        st = self._undo[self.screen]
        snap = self._dump()
        if not st or st[-1] != snap:
            st.append(snap)
            del st[:-HISTORY_MAX]
        self._redo[self.screen].clear()
        self._update_history_buttons()

    def _restore(self, snap: str) -> None:
        sel = self.canvas.sel
        self.layouts[self.screen] = json.loads(snap)
        self.canvas.set_layout(self.layout)
        self.canvas.sel = sel if sel < len(self.layout["widgets"]) else -1
        self._last_tag = None
        self._refresh_list(keep=True)
        self._load_props()
        self.canvas.update()
        self._validate()
        self._update_history_buttons()

    def undo(self) -> None:
        st = self._undo[self.screen]
        if st:
            self._redo[self.screen].append(self._dump())
            self._restore(st.pop())

    def redo(self) -> None:
        st = self._redo[self.screen]
        if st:
            self._undo[self.screen].append(self._dump())
            self._restore(st.pop())

    def _update_history_buttons(self) -> None:
        self.b_undo.setEnabled(bool(self._undo[self.screen]))
        self.b_redo.setEnabled(bool(self._redo[self.screen]))

    # -- lista ---------------------------------------------------------------------------------
    def _refresh_list(self, keep: bool = False) -> None:
        row = self.canvas.sel
        self.list.blockSignals(True)
        self.list.clear()
        for w in self.layout["widgets"]:
            label = f"{w.get('id') or '(sem id)'} — {TYPE_LABELS.get(w['type'], w['type'])}"
            detail = w.get("label") or w.get("text") or w.get("bind")
            if detail:
                label += f"  [{detail}]"
            it = QListWidgetItem(label)
            if not w.get("visible", True):
                it.setForeground(QColor("#777"))
            self.list.addItem(it)
        self.list.setCurrentRow(row if keep else -1)
        self.list.blockSignals(False)

    def _select(self, idx: int) -> None:
        self.list.blockSignals(True)
        self.list.setCurrentRow(idx)
        self.list.blockSignals(False)
        self._load_props()

    def _select_from_list(self, idx: int) -> None:
        self.canvas.set_selected(idx)
        self._load_props()

    def _switch(self, screen: str) -> None:
        self.screen = screen
        if self.screen_box.currentData() != screen:
            self.screen_box.blockSignals(True)
            self.screen_box.setCurrentIndex(SCREENS.index(screen))
            self.screen_box.blockSignals(False)
        self.canvas.sel = -1
        self.canvas.set_layout(self.layout)
        self._last_tag = None
        self._refresh_list()
        self._load_props()
        self._validate()
        self._update_history_buttons()
        # telemetria sem jogo aberto: prévia com corrida simulada para não ficar tudo "--"
        if screen == "telemetry" and self.data_box.currentData() == "real" and \
                not any(k.startswith("tel.") for k in self.real_values.store):
            self.data_box.setCurrentIndex(2)

    # -- prévia --------------------------------------------------------------------------------
    def _set_data_mode(self) -> None:
        mode = self.data_box.currentData()
        self.canvas.values = self.real_values if mode == "real" else self.sample_values
        self.canvas.artwork = self.real_artwork if mode == "real" else sample_art()
        if mode == "race":
            from ..games.race_sim import SimulatorAdapter
            if self._sim is None:
                self._sim = SimulatorAdapter(seed=7)
            self._sim_timer.start(66)
        else:
            self._sim_timer.stop()
            if mode == "sample":
                self.sample_values = sample_values()
                self.canvas.values = self.sample_values
        self.canvas.update()

    def set_artwork(self, img) -> None:
        """Capa real (do PC); só aparece na prévia com dados reais."""
        self.real_artwork = img
        if self.data_box.currentData() == "real":
            self.canvas.artwork = img

    def _sim_tick(self) -> None:
        from ..games.service import frame_to_values
        f = self._sim.step(0.066)
        self.sample_values.set_prefixed("tel.", frame_to_values(f))

    def _set_grid(self) -> None:
        self.canvas.grid = self.grid_box.currentData()
        self.canvas.update()

    # -- edição --------------------------------------------------------------------------------
    def _unique_id(self, base: str) -> str:
        ids = {x.get("id") for x in self.layout["widgets"]}
        base = (base or "item")[:12]
        if base not in ids:
            return base
        n = 2
        while f"{base}{n}" in ids:
            n += 1
        return f"{base}{n}"

    def _insert(self, w: dict) -> bool:
        ws = self.layout["widgets"]
        if len(ws) >= MAX_WIDGETS:
            self.msg.setStyleSheet("color:#E22134")
            self.msg.setText(f"Limite de {MAX_WIDGETS} elementos por tela atingido.")
            return False
        self._checkpoint()
        w["id"] = self._unique_id(w.get("id", w["type"]))
        w["w"] = min(w["w"], SCREEN_W)
        w["h"] = min(w["h"], SCREEN_H)
        w["x"] = max(0, min(w["x"], SCREEN_W - w["w"]))
        w["y"] = max(0, min(w["y"], SCREEN_H - w["h"]))
        ws.append(w)
        self.canvas.sel = len(ws) - 1
        self._refresh_list(keep=True)
        self._load_props()
        self.canvas.update()
        self._validate()
        return True

    def _add(self, wtype: str) -> None:
        self._insert(new_widget(wtype))

    def _duplicate(self) -> None:
        w = self._cur()
        if w:
            c = clone(w)
            c["x"] += 8
            c["y"] += 8
            self._insert(c)

    def _copy(self) -> None:
        w = self._cur()
        if w:
            QApplication.clipboard().setText(json.dumps({CLIP_MARK: w}, ensure_ascii=False))
            self.msg.setStyleSheet("color:#888")
            self.msg.setText(f"'{w.get('id')}' copiado — Ctrl+V cola nesta ou em outra tela")

    def _paste(self) -> None:
        try:
            data = json.loads(QApplication.clipboard().text())
            w = data[CLIP_MARK]
            assert isinstance(w, dict) and w.get("type") in WIDGET_TYPES
        except (ValueError, KeyError, TypeError, AssertionError):
            return
        w = clone(w)
        if any(o.get("id") == w.get("id") and o["x"] == w["x"] and o["y"] == w["y"] for o in self.layout["widgets"]):
            w["x"] += 8
            w["y"] += 8
        self._insert(w)

    def _remove(self) -> None:
        if self._cur() is not None:
            self._checkpoint()
            del self.layout["widgets"][self.canvas.sel]
            self.canvas.sel = -1
            self._refresh_list()
            self._load_props()
            self.canvas.update()
            self._validate()

    def _move(self, d: int) -> None:
        ws, i = self.layout["widgets"], self.canvas.sel
        j = i + d
        if 0 <= i < len(ws) and 0 <= j < len(ws):
            self._checkpoint()
            ws[i], ws[j] = ws[j], ws[i]
            self.canvas.sel = j
            self._refresh_list(keep=True)
            self.canvas.update()

    def _geom(self, fn) -> None:
        w = self._cur()
        if not w:
            return
        self._checkpoint()
        fn(w)
        w["x"] = max(0, min(w["x"], SCREEN_W - 1))
        w["y"] = max(0, min(w["y"], SCREEN_H - 1))
        w["w"] = max(1, min(w["w"], SCREEN_W - w["x"]))
        w["h"] = max(1, min(w["h"], SCREEN_H - w["y"]))
        self._load_props()
        self.canvas.update()
        self._validate()

    def _round_to_grid(self, w: dict) -> None:
        g = self.canvas.grid or 4
        for k in ("x", "y", "w", "h"):
            w[k] = max(1 if k in ("w", "h") else 0, int(round(w[k] / g) * g))

    def _context_menu(self, pos) -> None:
        m = QMenu(self)
        has = self._cur() is not None
        for text, fn, need in (("Copiar", self._copy, True), ("Colar", self._paste, False),
                               ("Duplicar", self._duplicate, True), ("Remover", self._remove, True),
                               (None, None, False),
                               ("Trazer para frente", lambda: self._move(1), True),
                               ("Enviar para trás", lambda: self._move(-1), True),
                               ("Mostrar/ocultar", lambda: self.p_visible.toggle(), True),
                               (None, None, False),
                               ("Desfazer", self.undo, False), ("Refazer", self.redo, False)):
            if text is None:
                m.addSeparator()
            else:
                a = m.addAction(text, fn)
                a.setEnabled(has or not need)
        m.exec(pos)

    def _validate(self) -> bool:
        try:
            validate_layout(self.layout)
            size = len(json.dumps(self.layout, ensure_ascii=False, separators=(",", ":")).encode())
            dirty = self._dump() != self._saved.get(self.screen)
            self.msg.setStyleSheet("color:#1DB954")
            self.msg.setText(f"Layout válido · {len(self.layout['widgets'])}/{MAX_WIDGETS} elementos · "
                             f"{size} de {MAX_LAYOUT_BYTES} bytes" + (" · não salvo" if dirty else ""))
            return True
        except LayoutError as exc:
            self.msg.setStyleSheet("color:#E22134")
            self.msg.setText(f"Inválido: {exc}")
            return False

    # -- modelos -------------------------------------------------------------------------------
    def _open_gallery(self) -> None:
        dlg = PresetGallery(self.screen, self)
        if not dlg.exec() or not dlg.chosen:
            return
        p = dlg.chosen
        if p.screen != self.screen:
            self._switch(p.screen)
        self._checkpoint()
        self.layouts[p.screen] = clone(p.layout)
        self._switch(p.screen)
        self._undo_hint(f"Modelo '{p.name}' aplicado na tela {SCREEN_LABELS[p.screen]}")

    def _undo_hint(self, text: str) -> None:
        self._validate()
        self.msg.setText(self.msg.text() + f" · {text} (Ctrl+Z desfaz; 'Salvar e enviar' grava no ESP32)")

    def _save_as_preset(self) -> None:
        if not self._validate():
            return
        name, ok = QInputDialog.getText(self, "Salvar como modelo", "Nome do modelo:")
        if not ok or not name.strip():
            return
        desc, _ = QInputDialog.getText(self, "Salvar como modelo", "Descrição (opcional):")
        p = save_user_preset(name.strip(), self.layout, desc.strip())
        self.msg.setStyleSheet("color:#1DB954")
        self.msg.setText(f"Modelo '{p.name}' salvo em Meus modelos ({p.path})")

    # -- arquivos e dispositivo ----------------------------------------------------------------
    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Importar layout", "", "Layout (*.json)")
        if not path:
            return
        try:
            data = json.loads(open(path, encoding="utf-8").read())
            data = data.get("layout", data)  # aceita também arquivos de modelo
            validate_layout(data)
        except (ValueError, AttributeError, LayoutError) as exc:
            QMessageBox.warning(self, "Importar", f"Arquivo inválido:\n{exc}")
            return
        self._switch(data["screen"])
        self._checkpoint()
        self.layouts[data["screen"]] = data
        self._switch(data["screen"])
        self._undo_hint("Layout importado")

    def _export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Exportar layout", f"{self.screen}.json", "Layout (*.json)")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.layout, f, ensure_ascii=False, indent=1)

    def _reset(self) -> None:
        if QMessageBox.question(self, "Restaurar", "Voltar esta tela ao layout padrão? (Ctrl+Z desfaz)") \
                == QMessageBox.StandardButton.Yes:
            self._checkpoint()
            self.layouts[self.screen] = clone(self.on_reset(self.screen))
            self._switch(self.screen)

    def _save(self) -> bool:
        if not self._validate():
            return False
        self.on_save(clone(self.layout))
        self._saved[self.screen] = self._dump()
        self._validate()
        return True

    def _send(self) -> None:
        if self._save():
            ok = self.on_send(clone(self.layout))
            self.msg.setText(self.msg.text() + (" · enviado ao ESP32" if ok else " · ESP32 desconectado"))

    def _device_reset(self) -> None:
        ok = self.on_device_reset(self.screen)
        self.msg.setText("ESP32 voltará ao layout embutido desta tela" if ok else "ESP32 desconectado")

    def on_device_ack(self, msg: dict) -> None:
        if msg.get("ok"):
            self.msg.setStyleSheet("color:#1DB954")
            self.msg.setText(f"ESP32 gravou o layout '{msg.get('screen')}' na flash")
        else:
            self.msg.setStyleSheet("color:#E22134")
            self.msg.setText(f"ESP32 recusou o layout: {msg.get('err')}")

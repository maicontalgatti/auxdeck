"""Editor visual de layouts (sem recompilar o firmware).

Recursos: galeria de modelos (embutidos + "Meus modelos"), desfazer/refazer, copiar/colar entre telas,
ímã (bordas/centros + grade), alinhamento na tela, seletor de dados com descrição, propriedades por
tipo de elemento e prévia com dados reais, de exemplo ou de corrida simulada.
"""

from __future__ import annotations

import json
import time
from typing import Callable

from PySide6.QtCore import QMimeData, QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox,
                               QDialog, QDialogButtonBox, QFileDialog,
                               QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListView, QListWidget,
                               QListWidgetItem, QMenu, QMessageBox, QPushButton, QScrollArea,
                               QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from .canvas import DRAG_MIME, LayoutCanvas, pil_to_qpixmap
from .library import GROUPS as LIB_GROUPS
from .library import LIBRARY, LIBRARY_BY_KEY
from .model import (KEY_GROUPS, MAX_LAYOUT_BYTES, MAX_WIDGETS, SCREEN_LABELS, SCREENS,
                    WIDGET_LABELS, WIDGET_TYPES, LayoutError, clone, device_layout, new_widget, screen_size,
                    validate_layout)
from .presets import Preset, all_presets, delete_user_preset, sample_art, sample_values, save_user_preset
from .props_panel import PropertiesPanel
from .render import PreviewRenderer, SimValues

TYPE_LABELS = WIDGET_LABELS
CLIP_MARK = "esp32-companion-widget"
HISTORY_MAX = 100
MARGIN = 8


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
class ComponentTree(QTreeWidget):
    """Biblioteca de componentes: arraste para a tela ou dê duplo clique."""

    def __init__(self, on_add):
        super().__init__()
        self.setHeaderHidden(True)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.setIndentation(10)
        self.setToolTip("Arraste para a tela ou dê duplo clique")
        for g in LIB_GROUPS + ["Este projeto"]:
            top = QTreeWidgetItem([g])
            f = top.font(0)
            f.setBold(True)
            top.setFont(0, f)
            top.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.addTopLevelItem(top)
            if g == "Este projeto":
                items = [(f"type:{t}", WIDGET_LABELS[t]) for t in
                         ("tile", "gauge", "shift", "bar", "progress", "artwork", "play", "eq", "link", "pulse")]
            else:
                items = [(i.key, i.label) for i in LIBRARY if i.group == g]
            for key, label in items:
                it = QTreeWidgetItem([label])
                it.setData(0, Qt.ItemDataRole.UserRole, key)
                it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsDragEnabled)
                top.addChild(it)
            top.setExpanded(g != "Este projeto")
        self.itemDoubleClicked.connect(lambda it, _c: it.data(0, Qt.ItemDataRole.UserRole) and
                                       on_add(it.data(0, Qt.ItemDataRole.UserRole), 20, 20))

    def mimeData(self, items):
        md = QMimeData()
        key = items[0].data(0, Qt.ItemDataRole.UserRole) if items else None
        if key:
            md.setData(DRAG_MIME, key.encode())
        return md

    def mimeTypes(self):
        return [DRAG_MIME]


class LayerRow(QWidget):
    """Linha da lista de camadas: nome + ▲ ▼ ●/◌ 🔒/🔓 (como no Studio)."""

    def __init__(self, w: dict, on_up, on_down, on_hide, on_lock):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 0, 2, 0)
        lay.setSpacing(1)
        name = QLabel(w.get("name") or w.get("id") or w["type"])
        name.setToolTip(f"{w.get('id', '')} — {WIDGET_LABELS.get(w['type'], w['type'])}")
        if not w.get("visible", True):
            name.setStyleSheet("color:#777")
        lay.addWidget(name, 1)
        for text, tip, fn in (("▲", "Trazer para frente", on_up), ("▼", "Enviar para trás", on_down),
                              ("◌" if not w.get("visible", True) else "●",
                               "Mostrar" if not w.get("visible", True) else "Ocultar", on_hide),
                              ("🔒" if w.get("lock") else "🔓", "Destravar" if w.get("lock") else "Travar", on_lock)):
            b = QToolButton()
            b.setText(text)
            b.setToolTip(tip)
            b.setAutoRaise(True)
            b.setFixedSize(22, 20)
            b.clicked.connect(fn)
            lay.addWidget(b)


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

        # dados da prévia: reais (do PC) / exemplo / corrida simulada / sem dados
        self.real_values = values
        self.real_artwork = None
        self.sample_values = sample_values()
        self._sim = None
        self._sim_timer = QTimer(self)
        self._sim_timer.timeout.connect(self._sim_tick)

        self.canvas = LayoutCanvas(values, editable=True)
        self.canvas.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.canvas.selection_changed.connect(self._selection_changed)
        self.canvas.geometry_changed.connect(lambda _i: (self._geom_debounce.start(), self._validate()))
        self._geom_debounce = QTimer(self)
        self._geom_debounce.setSingleShot(True)
        self._geom_debounce.setInterval(150)
        self._geom_debounce.timeout.connect(self._load_props)
        self.canvas.edit_started.connect(lambda: self._checkpoint())
        self.canvas.item_dropped.connect(self._add_item)

        self._build_toolbar()

        # esquerda: Componentes + Camadas
        self.components = ComponentTree(self._add_item)
        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list.itemSelectionChanged.connect(self._select_from_list)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(lambda p: self._context_menu(self.list.mapToGlobal(p)))
        left = QVBoxLayout()
        h = QLabel("<b>Componentes</b>")
        left.addWidget(h)
        left.addWidget(self.components, 3)
        left.addWidget(QLabel("<b>Camadas</b>"))
        left.addWidget(self.list, 2)
        left_w = QWidget()
        left_w.setLayout(left)
        left_w.setFixedWidth(240)

        # centro: tela + status + envio
        self.canvas.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.canvas.customContextMenuRequested.connect(lambda p: self._context_menu(self.canvas.mapToGlobal(p)))
        canvas_scroll = QScrollArea()
        canvas_scroll.setWidget(self.canvas)
        canvas_scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        canvas_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.msg = QLabel()
        self.msg.setWordWrap(True)
        send = QHBoxLayout()
        send.addWidget(QLabel("Enviar ao painel:"))
        for text, fn, primary in (("Salvar e enviar ao ESP32", self._send, True),
                                  ("Restaurar padrão", self._reset, False),
                                  ("Restaurar no ESP32", self._device_reset, False)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            if primary:
                b.setStyleSheet("font-weight:bold")
            send.addWidget(b)
        send.addStretch(1)
        hint = QLabel("Arraste para mover · alças redimensionam · Shift+clique ou arrastar no vazio seleciona vários · "
                      "guia rosa = encaixe (Alt = livre) · setas 1 px, Shift 10 px · Ctrl+Z/Y · Ctrl+C/V · Ctrl+D · "
                      "Ctrl+A · Del · Esc · botão direito = mais opções")
        hint.setStyleSheet("color:#888")
        hint.setWordWrap(True)
        center = QVBoxLayout()
        center.addWidget(canvas_scroll, 1)
        center.addWidget(self.msg)
        center.addLayout(send)
        center.addWidget(hint)

        # direita: propriedades
        self.panel = PropertiesPanel(self._patch, self._patch_layout, lambda: self.canvas.values)
        scroll = QScrollArea()
        scroll.setWidget(self.panel)
        scroll.setWidgetResizable(True)
        scroll.setFixedWidth(400)
        self.props_scroll = scroll

        main = QHBoxLayout()
        main.addWidget(left_w)
        main.addLayout(center, 1)
        main.addWidget(scroll)
        outer = QVBoxLayout(self)
        outer.addLayout(self.top1)
        outer.addLayout(self.top2)
        outer.addLayout(main, 1)

        for seq, fn in ((QKeySequence.StandardKey.Undo, self.undo), (QKeySequence.StandardKey.Redo, self.redo),
                        ("Ctrl+Shift+Z", self.redo), (QKeySequence.StandardKey.Copy, self._copy),
                        (QKeySequence.StandardKey.Paste, self._paste), ("Ctrl+D", self._duplicate),
                        (QKeySequence.StandardKey.Delete, self._remove), ("Backspace", self._remove),
                        ("Ctrl+S", self._save), ("PgUp", lambda: self._move(1)), ("PgDown", lambda: self._move(-1)),
                        (QKeySequence.StandardKey.SelectAll, self._select_all)):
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
        self.doc_name = QLabel()
        self.doc_name.setStyleSheet("font-weight:bold; font-size:14px; padding-right:8px")
        self.screen_box = QComboBox()
        for s in SCREENS:
            self.screen_box.addItem(SCREEN_LABELS[s], s)
        self.screen_box.currentIndexChanged.connect(lambda _i: self._switch(self.screen_box.currentData()))

        self.top1 = QHBoxLayout()
        self.top1.addWidget(self.doc_name)
        self.top1.addWidget(QLabel("Tela:"))
        self.top1.addWidget(self.screen_box)
        self.b_undo = self._tool("↶", self.undo, "Desfazer (Ctrl+Z)")
        self.b_redo = self._tool("↷", self.redo, "Refazer (Ctrl+Y)")
        self.b_dup = self._tool("Duplicar", self._duplicate, "Ctrl+D")
        self.b_del = self._tool("Excluir", self._remove, "Delete")
        items = [self._tool("Novo", self._new, "Tela em branco"), self._tool("Salvar", self._save, "Ctrl+S"),
                 self._tool("Salvar como", self._save_as_preset, "Guarda em Meus modelos"),
                 self._tool("Importar", self._import), self._tool("Exportar", self._export), None,
                 self.b_undo, self.b_redo, self.b_dup, self.b_del, None]
        self.align_btns = []
        for mode, icon, tip in (("left", "⇤", "Alinhar à esquerda"), ("hcenter", "↔", "Centralizar na horizontal"),
                                ("right", "⇥", "Alinhar à direita"), ("top", "⤒", "Alinhar no topo"),
                                ("vcenter", "↕", "Centralizar na vertical"), ("bottom", "⤓", "Alinhar embaixo")):
            b = self._tool(icon, lambda _c=False, m=mode: self._align(m),
                           tip + " (um: na tela · vários: entre si)")
            self.align_btns.append(b)
            items.append(b)
        items.append(None)
        for it in items:
            if it is None:
                sep = QLabel("│")
                sep.setStyleSheet("color:#555")
                self.top1.addWidget(sep)
            else:
                self.top1.addWidget(it)
        self.zoom_box = QComboBox()
        for z in (1, 1.5, 2, 2.5, 3, 4):
            self.zoom_box.addItem(f"{int(z * 100)}%", z)
        self.zoom_box.setCurrentIndex(2)
        self.zoom_box.currentIndexChanged.connect(lambda _i: self.canvas.set_zoom(self.zoom_box.currentData()))
        self.top1.addWidget(QLabel("Zoom"))
        self.top1.addWidget(self.zoom_box)
        self.grid_chk = QCheckBox("Grade")
        self.grid_chk.setChecked(True)
        self.grid_chk.toggled.connect(lambda v: (setattr(self.canvas, "show_grid", bool(v)), self.canvas.update()))
        self.grid_box = QComboBox()
        for g in (2, 4, 5, 8, 10, 16):
            self.grid_box.addItem(f"{g}px", g)
        self.grid_box.setCurrentIndex(3)
        self.grid_box.currentIndexChanged.connect(lambda _i: self._set_grid())
        self.snap_chk = QCheckBox("Encaixar")
        self.snap_chk.setChecked(True)
        self.snap_chk.setToolTip("Arredonda posição e tamanho na grade (bordas/centros sempre encaixam; Alt = livre)")
        self.snap_chk.toggled.connect(lambda v: setattr(self.canvas, "snap_grid", bool(v)))
        self.data_box = QComboBox()
        self.data_box.addItem("Valores de teste", "sample")
        self.data_box.addItem("Ao vivo (dados do PC/jogo)", "real")
        self.data_box.addItem("Corrida simulada", "race")
        self.data_box.addItem("Sem dados", "none")
        self.data_box.setCurrentIndex(1)
        self.data_box.currentIndexChanged.connect(lambda _i: self._set_data_mode())
        for w in (self.grid_chk, self.grid_box, self.snap_chk, QLabel("Dados"), self.data_box):
            self.top1.addWidget(w)
        self.top1.addStretch(1)

        # segunda linha: recursos deste projeto
        add_menu = QMenu(self)
        for t in WIDGET_TYPES:
            add_menu.addAction(WIDGET_LABELS[t], lambda t=t: self._add(t))
        more_align = QMenu(self)
        for text, mode in (("Largura total (com margem)", "fullw"), ("Tela inteira", "full"),
                           ("Arredondar posição na grade", "grid")):
            more_align.addAction(text, lambda mode=mode: self._align(mode))
        gallery = QPushButton("🎨 Modelos prontos…")
        gallery.setStyleSheet("font-weight:bold")
        gallery.clicked.connect(self._open_gallery)
        self.outline_chk = QCheckBox("Contornos")
        self.outline_chk.setChecked(True)
        self.outline_chk.toggled.connect(lambda v: (setattr(self.canvas, "show_outlines", bool(v)),
                                                    self.canvas.update()))
        self.top2 = QHBoxLayout()
        for b in (gallery, self._tool("＋ Elemento ▾", menu=add_menu, tip="Elemento primitivo"),
                  self._tool("Copiar", self._copy, "Ctrl+C"), self._tool("Colar", self._paste, "Ctrl+V"),
                  self._tool("▲ Frente", lambda: self._move(1), "PgUp"),
                  self._tool("▼ Trás", lambda: self._move(-1), "PgDown"),
                  self._tool("Mais alinhamentos ▾", menu=more_align), self.outline_chk):
            self.top2.addWidget(b)
        self.top2.addStretch(1)

    def _update_doc_name(self) -> None:
        dirty = self._dump() != self._saved.get(self.screen)
        name = self.layout.get("name") or SCREEN_LABELS[self.screen]
        self.doc_name.setText(name + (" •" if dirty else ""))
        has = bool(self.canvas.selection())
        for b in [self.b_dup, self.b_del] + self.align_btns:
            b.setEnabled(has)

    def _new(self) -> None:
        self._checkpoint()
        self.layouts[self.screen] = {"v": 1, "screen": self.screen, "bg": "#000000", "widgets": []}
        self.canvas.set_selection([])
        self.canvas.set_layout(self.layout)
        self._refresh_list()
        self._load_props()
        self._validate()

    def _add_item(self, key: str, x: int = 20, y: int = 20) -> None:
        """Adiciona um componente da biblioteca (ou um elemento primitivo `type:<tipo>`)."""
        if key.startswith("type:"):
            w = new_widget(key[5:])
            w["x"], w["y"] = x, y
            self._insert(w)
            return
        item = LIBRARY_BY_KEY.get(key)
        if item:
            sw, sh = self._dims()
            self._insert(*item.make(int(x), int(y), sw, sh))

    # -- propriedades (painel do ShiftLight) ------------------------------------------------------
    @property
    def layout(self) -> dict:
        return self.layouts[self.screen]

    def _dims(self) -> tuple[int, int]:
        return screen_size(self.layout)

    def _cur(self) -> dict | None:
        ws = self.layout["widgets"]
        return ws[self.canvas.sel] if 0 <= self.canvas.sel < len(ws) else None

    def _selected(self) -> list[dict]:
        ws = self.layout["widgets"]
        return [ws[i] for i in self.canvas.selection()]

    def _clamp(self, w: dict) -> None:
        sw, sh = self._dims()
        w["w"] = max(1, min(w["w"], sw))
        w["h"] = max(1, min(w["h"], sh))
        w["x"] = max(0, min(w["x"], sw - w["w"]))
        w["y"] = max(0, min(w["y"], sh - w["h"]))

    def _patch(self, changes: dict, tag: str | None = None) -> None:
        """Aplica `changes` a todos os selecionados (None = remove a chave). Um passo de desfazer."""
        ws = self._selected()
        if not ws or all((w.get(k) == v) if v is not None else (k not in w) for w in ws for k, v in changes.items()):
            return
        self._checkpoint(f"{self.canvas.selection()}:{tag}" if tag else None)
        for w in ws:
            for k, v in changes.items():
                if v is None:
                    w.pop(k, None)
                else:
                    w[k] = clone(v) if isinstance(v, (list, dict)) else v
            if {"x", "y", "w", "h"} & changes.keys():
                self._clamp(w)
        if {"id", "name", "bind", "text", "label", "visible", "lock"} & changes.keys():
            self._refresh_list(keep=True)
        self.canvas.update()
        self._validate()

    def _patch_layout(self, changes: dict, tag: str | None = None) -> None:
        L = self.layout
        if all((L.get(k) == v) if v is not None else (k not in L) for k, v in changes.items()):
            return
        self._checkpoint(f"layout:{tag}" if tag else None)
        for k, v in changes.items():
            if v is None:
                L.pop(k, None)
            else:
                L[k] = v
        if "orient" in changes:  # elementos que sobram ficam dentro da nova área
            for w in L["widgets"]:
                self._clamp(w)
            self.canvas.set_layout(L)
        self.canvas.update()
        self._validate()

    def _load_props(self) -> None:
        bar = self.props_scroll.verticalScrollBar()
        pos = bar.value()
        self.panel.set_context(self.layout, self._selected())
        QTimer.singleShot(0, lambda: bar.setValue(pos))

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
        sel, primary = self.canvas.selection(), self.canvas.sel
        self.layouts[self.screen] = json.loads(snap)
        self.canvas.set_layout(self.layout)
        n = len(self.layout["widgets"])
        self.canvas.set_selection([i for i in sel if i < n], primary if primary < n else None)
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
        """Camadas: a de cima (desenhada por último) primeiro, como no Studio."""
        self.list.blockSignals(True)
        self.list.clear()
        ws = self.layout["widgets"]
        for i in range(len(ws) - 1, -1, -1):
            w = ws[i]
            it = QListWidgetItem()
            it.setData(Qt.ItemDataRole.UserRole, i)
            it.setSizeHint(QSize(0, 24))
            self.list.addItem(it)
            self.list.setItemWidget(it, LayerRow(w, lambda _c=False, i=i: self._reorder(i, 1),
                                                 lambda _c=False, i=i: self._reorder(i, -1),
                                                 lambda _c=False, i=i: self._toggle_at(i, "visible"),
                                                 lambda _c=False, i=i: self._toggle_at(i, "lock")))
        self._sync_list_selection()
        self.list.blockSignals(False)
        self._update_doc_name()

    def _row_of(self, idx: int) -> int:
        return len(self.layout["widgets"]) - 1 - idx

    def _sync_list_selection(self) -> None:
        self.list.blockSignals(True)
        self.list.clearSelection()
        for i in self.canvas.selection():
            r = self._row_of(i)
            if 0 <= r < self.list.count():
                self.list.item(r).setSelected(True)
        if 0 <= self.canvas.sel < len(self.layout["widgets"]):
            self.list.setCurrentRow(self._row_of(self.canvas.sel), self.list.selectionModel().SelectionFlag.NoUpdate)
        self.list.blockSignals(False)

    def _selection_changed(self) -> None:
        self._sync_list_selection()
        self._load_props()
        self._update_doc_name()

    def _select_from_list(self) -> None:
        idxs = sorted(it.data(Qt.ItemDataRole.UserRole) for it in self.list.selectedItems())
        cur = self.list.currentItem()
        cur_i = cur.data(Qt.ItemDataRole.UserRole) if cur is not None else None
        self.canvas.set_selection(idxs, cur_i if cur_i in idxs else None)
        self._load_props()
        self._update_doc_name()

    def _select_all(self) -> None:
        self.canvas.set_selection([i for i, w in enumerate(self.layout["widgets"]) if not w.get("lock")])
        self._selection_changed()

    def _switch(self, screen: str) -> None:
        self.screen = screen
        if self.screen_box.currentData() != screen:
            self.screen_box.blockSignals(True)
            self.screen_box.setCurrentIndex(SCREENS.index(screen))
            self.screen_box.blockSignals(False)
        self.canvas.set_selection([])
        self.canvas.set_layout(self.layout)
        self._last_tag = None
        self._refresh_list()
        self._load_props()
        self._validate()
        self._update_history_buttons()
        # telemetria sem jogo aberto: prévia com corrida simulada para não ficar tudo "--"
        if screen == "telemetry" and self.data_box.currentData() == "real" and \
                not any(k.startswith("tel.") for k in self.real_values.store):
            self.data_box.setCurrentIndex(self.data_box.findData("race"))

    # -- prévia --------------------------------------------------------------------------------
    def _set_data_mode(self) -> None:
        mode = self.data_box.currentData()
        self.canvas.no_data = mode == "none"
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

    def _insert(self, *items: dict) -> bool:
        ws = self.layout["widgets"]
        if len(ws) + len(items) > MAX_WIDGETS:
            self.msg.setStyleSheet("color:#E22134")
            self.msg.setText(f"Limite de {MAX_WIDGETS} elementos por tela atingido.")
            return False
        self._checkpoint()
        new = []
        for w in items:
            w["id"] = self._unique_id(w.get("id", w["type"]))
            self._clamp(w)
            ws.append(w)
            new.append(len(ws) - 1)
        self.canvas.set_selection(new)
        self._refresh_list(keep=True)
        self._load_props()
        self.canvas.update()
        self._validate()
        return True

    def _add(self, wtype: str) -> None:
        self._insert(new_widget(wtype))

    def _duplicate(self) -> None:
        items = [clone(w) for w in self._selected()]
        for c in items:
            c["x"] += 8
            c["y"] += 8
            c["name"] = f"{c.get('name') or c.get('id') or c['type']} (cópia)"[:60]
        if items:
            self._insert(*items)

    def _copy(self) -> None:
        items = self._selected()
        if items:
            QApplication.clipboard().setText(json.dumps({CLIP_MARK: items}, ensure_ascii=False))
            self.msg.setStyleSheet("color:#888")
            names = ", ".join(f"'{w.get('id')}'" for w in items[:4]) + ("…" if len(items) > 4 else "")
            self.msg.setText(f"{names} copiado(s) — Ctrl+V cola nesta ou em outra tela")

    def _paste(self) -> None:
        try:
            data = json.loads(QApplication.clipboard().text())
            items = data[CLIP_MARK]
            items = items if isinstance(items, list) else [items]
            assert items and all(isinstance(w, dict) and w.get("type") in WIDGET_TYPES for w in items)
        except (ValueError, KeyError, TypeError, AssertionError):
            return
        items = [clone(w) for w in items]
        ws = self.layout["widgets"]
        if any(o.get("id") == w.get("id") and o["x"] == w["x"] and o["y"] == w["y"] for w in items for o in ws):
            for w in items:
                w["x"] += 8
                w["y"] += 8
        self._insert(*items)

    def _remove(self) -> None:
        sel = self.canvas.selection()
        if sel:
            self._checkpoint()
            for i in reversed(sel):
                del self.layout["widgets"][i]
            self.canvas.set_selection([])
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
            self.canvas.set_selection([j])
            self._refresh_list(keep=True)
            self.canvas.update()

    def _align(self, mode: str) -> None:
        """Como no ShiftLight: 1 elemento alinha na tela; vários alinham entre si (caixa da seleção)."""
        sel = [w for w in self._selected() if not w.get("lock")]
        if not sel:
            return
        sw, sh = self._dims()
        self._checkpoint()
        single = len(sel) == 1
        min_x = 0 if single else min(w["x"] for w in sel)
        max_x = sw if single else max(w["x"] + w["w"] for w in sel)
        min_y = 0 if single else min(w["y"] for w in sel)
        max_y = sh if single else max(w["y"] + w["h"] for w in sel)
        g = self.canvas.grid or 4
        for w in sel:
            if mode == "left":
                w["x"] = min_x
            elif mode == "right":
                w["x"] = max_x - w["w"]
            elif mode == "hcenter":
                w["x"] = round((min_x + max_x - w["w"]) / 2)
            elif mode == "top":
                w["y"] = min_y
            elif mode == "bottom":
                w["y"] = max_y - w["h"]
            elif mode == "vcenter":
                w["y"] = round((min_y + max_y - w["h"]) / 2)
            elif mode == "fullw":
                w.update(x=MARGIN, w=sw - 2 * MARGIN)
            elif mode == "full":
                w.update(x=0, y=0, w=sw, h=sh)
            elif mode == "grid":
                for k in ("x", "y", "w", "h"):
                    w[k] = max(1 if k in ("w", "h") else 0, int(round(w[k] / g) * g))
            self._clamp(w)
        self._load_props()
        self.canvas.update()
        self._validate()

    def _reorder(self, i: int, d: int) -> None:
        ws = self.layout["widgets"]
        j = i + d
        if 0 <= i < len(ws) and 0 <= j < len(ws):
            self._checkpoint()
            sel = self.canvas.selection()
            ws[i], ws[j] = ws[j], ws[i]
            swap = {i: j, j: i}
            self.canvas.set_selection([swap.get(k, k) for k in sel], swap.get(self.canvas.sel, self.canvas.sel))
            self._refresh_list(keep=True)
            self.canvas.update()

    def _toggle_at(self, i: int, key: str) -> None:
        ws = self.layout["widgets"]
        if not 0 <= i < len(ws):
            return
        self._checkpoint()
        w = ws[i]
        if key == "visible":
            if w.get("visible", True):
                w["visible"] = False
            else:
                w.pop("visible", None)
        elif w.get("lock"):
            w.pop("lock", None)
        else:
            w["lock"] = True
        self._refresh_list(keep=True)
        self._load_props()
        self.canvas.update()
        self._validate()

    def _toggle(self, key: str) -> None:
        ws = self._selected()
        if not ws:
            return
        if key == "visible":
            on = not ws[0].get("visible", True)
            self._patch({"visible": None if on else False})
        else:
            self._patch({key: None if ws[0].get(key) else True})
        self._load_props()

    def _context_menu(self, pos) -> None:
        m = QMenu(self)
        has = bool(self.canvas.selection())
        for text, fn, need in (("Copiar", self._copy, True), ("Colar", self._paste, False),
                               ("Duplicar", self._duplicate, True), ("Remover", self._remove, True),
                               (None, None, False),
                               ("Trazer para frente", lambda: self._move(1), True),
                               ("Enviar para trás", lambda: self._move(-1), True),
                               ("Mostrar / ocultar", lambda: self._toggle("visible"), True),
                               ("Travar / destravar", lambda: self._toggle("lock"), True),
                               (None, None, False),
                               ("Selecionar tudo", self._select_all, False),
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
            size = len(json.dumps(device_layout(self.layout), ensure_ascii=False, separators=(",", ":")).encode())
            dirty = self._dump() != self._saved.get(self.screen)
            self.msg.setStyleSheet("color:#1DB954")
            self.msg.setText(f"✓ válido · {size} de {MAX_LAYOUT_BYTES} bytes · {len(self.layout['widgets'])}/"
                             f"{MAX_WIDGETS} componentes" + (" · não salvo" if dirty else ""))
            ok = True
        except LayoutError as exc:
            self.msg.setStyleSheet("color:#E22134")
            self.msg.setText(f"⚠ {exc}")
            ok = False
        self._update_doc_name()
        return ok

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

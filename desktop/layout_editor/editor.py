"""Editor visual de layouts (sem recompilar o firmware)."""

from __future__ import annotations

import json
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMenu, QMessageBox, QPushButton, QSpinBox,
                               QVBoxLayout, QWidget)

from .canvas import LayoutCanvas
from .model import (ALIGNS, KNOWN_KEYS, SCREEN_H, SCREEN_LABELS, SCREEN_W, SCREENS, WIDGET_TYPES,
                    LayoutError, clone, new_widget, validate_layout)
from .render import SimValues

TYPE_LABELS = {"text": "Texto", "artwork": "Capa do álbum", "progress": "Barra de progresso",
               "bar": "Barra de valor", "rect": "Retângulo", "link": "Ícone de conexão",
               "play": "Ícone tocar/pausar", "eq": "Equalizador animado", "pulse": "Pulso (animação)"}
FONT_LABELS = {1: "1 — pequena (13 px)", 2: "2 — normal (16 px)", 3: "3 — título (21 px)",
               4: "4 — grande (30 px)", 5: "5 — relógio (52 px)", 6: "6 — gigante, só números (88 px)"}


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

        self.canvas = LayoutCanvas(values, editable=True)
        self.canvas.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.canvas.selected.connect(self._select)
        self.canvas.geometry_changed.connect(lambda _i: (self._load_props(), self._validate()))

        # barra superior
        self.screen_box = QComboBox()
        for s in SCREENS:
            self.screen_box.addItem(SCREEN_LABELS[s], s)
        self.screen_box.currentIndexChanged.connect(lambda _i: self._switch(self.screen_box.currentData()))
        add_btn = QPushButton("Adicionar ▾")
        menu = QMenu(add_btn)
        for t in WIDGET_TYPES:
            menu.addAction(TYPE_LABELS[t], lambda t=t: self._add(t))
        add_btn.setMenu(menu)
        top = QHBoxLayout()
        top.addWidget(QLabel("Tela:"))
        top.addWidget(self.screen_box)
        top.addWidget(add_btn)
        for text, fn in (("Duplicar", self._duplicate), ("Remover", self._remove), ("▲", lambda: self._move(-1)),
                         ("▼", lambda: self._move(1))):
            b = QPushButton(text)
            b.clicked.connect(fn)
            top.addWidget(b)
        top.addStretch(1)

        # lista + propriedades
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self._select_from_list)
        self.form = QFormLayout()
        self._build_props()
        props = QWidget()
        props.setLayout(self.form)
        right = QVBoxLayout()
        right.addWidget(QLabel("Elementos (ordem de desenho)"))
        right.addWidget(self.list, 1)
        right.addWidget(props)

        # ações
        self.msg = QLabel()
        self.msg.setWordWrap(True)
        bottom = QHBoxLayout()
        for text, fn in (("Importar…", self._import), ("Exportar…", self._export),
                         ("Restaurar padrão", self._reset), ("Salvar", self._save),
                         ("Salvar e enviar ao ESP32", self._send),
                         ("Restaurar no ESP32", self._device_reset)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            bottom.addWidget(b)
        bottom.addStretch(1)

        left = QVBoxLayout()
        left.addLayout(top)
        left.addWidget(self.canvas, 0, Qt.AlignmentFlag.AlignTop)
        hint = QLabel("Clique para selecionar · arraste para mover · alça verde redimensiona · "
                      "setas movem 1 px (Shift = 10 px) · clique direito na cor volta ao padrão")
        hint.setStyleSheet("color:#888")
        hint.setWordWrap(True)
        left.addWidget(hint)
        left.addWidget(self.msg)
        left.addStretch(1)
        main = QHBoxLayout()
        main.addLayout(left, 0)
        main.addLayout(right, 1)
        outer = QVBoxLayout(self)
        outer.addLayout(main, 1)
        outer.addLayout(bottom)
        self._switch("spotify")

    # -- propriedades -------------------------------------------------------------
    def _build_props(self) -> None:
        self.p_id = QLineEdit()
        self.p_id.setMaxLength(15)
        self.p_type = QLabel()
        self.p_x, self.p_y, self.p_w, self.p_h = (QSpinBox() for _ in range(4))
        for sb, mx in ((self.p_x, SCREEN_W - 1), (self.p_y, SCREEN_H - 1), (self.p_w, SCREEN_W), (self.p_h, SCREEN_H)):
            sb.setRange(0 if sb in (self.p_x, self.p_y) else 1, mx)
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
        self.p_text = QLineEdit()
        self.p_text.setPlaceholderText("ex.: CPU {hw.cpu}%  (vazio = usa a chave)")
        self.p_placeholder = QLineEdit()
        self.p_align = QComboBox()
        self.p_align.addItems(ALIGNS)
        self.p_scroll = QCheckBox("rolar texto longo")
        self.p_visible = QCheckBox("visível")
        self.p_max = QDoubleSpinBox()
        self.p_max.setRange(0.01, 100000)
        self.p_warn = QDoubleSpinBox()
        self.p_warn.setRange(-1, 100000)
        self.p_warn.setSpecialValueText("(sem alerta)")
        self.p_radius = QSpinBox()
        self.p_radius.setRange(0, 60)

        rows = [("Id", self.p_id), ("Tipo", self.p_type), ("X", self.p_x), ("Y", self.p_y), ("Largura", self.p_w),
                ("Altura", self.p_h), ("Fonte", self.p_font), ("Cor", self.p_color), ("Cor 2 / trilho", self.p_color2),
                ("Fundo", self.p_bg), ("Chave (bind)", self.p_bind), ("Texto/modelo", self.p_text),
                ("Se vazio", self.p_placeholder), ("Alinhamento", self.p_align), ("", self.p_scroll),
                ("", self.p_visible), ("Máximo", self.p_max), ("Alerta ≥", self.p_warn), ("Raio", self.p_radius)]
        for label, w in rows:
            self.form.addRow(label, w)

        self.p_id.textEdited.connect(lambda v: self._set("id", v, refresh_list=True))
        for key, sb in (("x", self.p_x), ("y", self.p_y), ("w", self.p_w), ("h", self.p_h), ("radius", self.p_radius)):
            sb.valueChanged.connect(lambda v, key=key: self._set(key, int(v)))
        self.p_font.currentIndexChanged.connect(lambda _i: self._set("font", self.p_font.currentData()))
        self.p_bind.currentTextChanged.connect(lambda v: self._set("bind", v.strip() or None, refresh_list=True))
        self.p_text.textEdited.connect(lambda v: self._set("text", v or None, refresh_list=True))
        self.p_placeholder.textEdited.connect(lambda v: self._set("placeholder", v or None))
        self.p_align.currentTextChanged.connect(lambda v: self._set("align", v))
        self.p_scroll.toggled.connect(lambda v: self._set("scroll", bool(v)))
        self.p_visible.toggled.connect(lambda v: self._set("visible", bool(v), refresh_list=True))
        self.p_max.valueChanged.connect(lambda v: self._set("max", int(v) if float(v).is_integer() else float(v)))
        self.p_warn.valueChanged.connect(lambda v: self._set("warn", None if v < 0 else v))

    @property
    def layout(self) -> dict:
        return self.layouts[self.screen]

    def _cur(self) -> dict | None:
        ws = self.layout["widgets"]
        return ws[self.canvas.sel] if 0 <= self.canvas.sel < len(ws) else None

    def _set(self, key: str, value, refresh_list: bool = False) -> None:
        if self._loading:
            return
        w = self._cur()
        if w is None:
            return
        if value is None or value == "":
            w.pop(key, None)
        else:
            w[key] = value
        if key in ("x", "y", "w", "h"):  # mantém dentro da tela
            w["w"] = min(w["w"], SCREEN_W - w["x"])
            w["h"] = min(w["h"], SCREEN_H - w["y"])
        if refresh_list:
            self._refresh_list(keep=True)
        self.canvas.update()
        self._validate()

    def _load_props(self) -> None:
        w = self._cur()
        self._loading = True
        try:
            enabled = w is not None
            for i in range(self.form.rowCount()):
                item = self.form.itemAt(i, QFormLayout.ItemRole.FieldRole)
                if item and item.widget():
                    item.widget().setEnabled(enabled)
            if not w:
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
            self.p_text.setText(w.get("text", ""))
            self.p_placeholder.setText(w.get("placeholder", ""))
            self.p_align.setCurrentText(w.get("align", "left"))
            self.p_scroll.setChecked(bool(w.get("scroll", False)))
            self.p_visible.setChecked(bool(w.get("visible", True)))
            self.p_max.setValue(float(w.get("max", 100)))
            self.p_warn.setValue(float(w.get("warn", -1)))
            self.p_radius.setValue(int(w.get("radius", 0)))
        finally:
            self._loading = False

    # -- lista ------------------------------------------------------------------
    def _refresh_list(self, keep: bool = False) -> None:
        row = self.canvas.sel
        self.list.blockSignals(True)
        self.list.clear()
        for w in self.layout["widgets"]:
            label = f"{w.get('id') or '(sem id)'} — {TYPE_LABELS.get(w['type'], w['type'])}"
            detail = w.get("text") or w.get("bind")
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
        self.canvas.sel = -1
        self.canvas.set_layout(self.layout)
        self._refresh_list()
        self._load_props()
        self._validate()

    # -- edição ---------------------------------------------------------------------
    def _add(self, wtype: str) -> None:
        ws = self.layout["widgets"]
        w = new_widget(wtype)
        ids = {x.get("id") for x in ws}
        base, n = w["id"], 2
        while w["id"] in ids:
            w["id"] = f"{base}{n}"
            n += 1
        ws.append(w)
        self.canvas.sel = len(ws) - 1
        self._refresh_list(keep=True)
        self._load_props()
        self.canvas.update()
        self._validate()

    def _duplicate(self) -> None:
        w = self._cur()
        if w:
            c = dict(w)
            c["id"] = (c.get("id") or "copia")[:12] + "_2"
            c["x"] = min(c["x"] + 6, SCREEN_W - c["w"])
            c["y"] = min(c["y"] + 6, SCREEN_H - c["h"])
            self.layout["widgets"].append(c)
            self.canvas.sel = len(self.layout["widgets"]) - 1
            self._refresh_list(keep=True)
            self._load_props()
            self._validate()

    def _remove(self) -> None:
        if self._cur() is not None:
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
            ws[i], ws[j] = ws[j], ws[i]
            self.canvas.sel = j
            self._refresh_list(keep=True)
            self.canvas.update()

    def _validate(self) -> bool:
        try:
            validate_layout(self.layout)
            size = len(json.dumps(self.layout, ensure_ascii=False, separators=(",", ":")).encode())
            self.msg.setStyleSheet("color:#1DB954")
            self.msg.setText(f"Layout válido · {len(self.layout['widgets'])} elementos · {size} de 4096 bytes")
            return True
        except LayoutError as exc:
            self.msg.setStyleSheet("color:#E22134")
            self.msg.setText(f"Inválido: {exc}")
            return False

    # -- arquivos e dispositivo ---------------------------------------------------------
    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Importar layout", "", "Layout (*.json)")
        if not path:
            return
        try:
            data = json.loads(open(path, encoding="utf-8").read())
            validate_layout(data)
        except (ValueError, LayoutError) as exc:
            QMessageBox.warning(self, "Importar", f"Arquivo inválido:\n{exc}")
            return
        self.layouts[data["screen"]] = data
        self.screen_box.setCurrentIndex(SCREENS.index(data["screen"]))
        self._switch(data["screen"])

    def _export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Exportar layout", f"{self.screen}.json", "Layout (*.json)")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.layout, f, ensure_ascii=False, indent=1)

    def _reset(self) -> None:
        if QMessageBox.question(self, "Restaurar", "Descartar as alterações desta tela e voltar ao padrão?") \
                == QMessageBox.StandardButton.Yes:
            self.layouts[self.screen] = clone(self.on_reset(self.screen))
            self._switch(self.screen)

    def _save(self) -> bool:
        if not self._validate():
            return False
        self.on_save(clone(self.layout))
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

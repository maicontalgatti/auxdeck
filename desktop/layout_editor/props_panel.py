"""Painel de customização (igual ao painel de propriedades do Studio do ShiftLight).

Nada selecionado → propriedades da tela (nome, descrição, fundo, orientação).
Vários selecionados → cor aplicada a todos.
Um selecionado → Nome, posição/tamanho e as seções Aparência · Dados · Parâmetros/Shift light ·
Regras de cor / alertas · Condições de visibilidade, mais os campos próprios do elemento.

Toda alteração passa por `patch(dict, tag)` / `patch_layout(dict, tag)` do editor (desfazer/refazer).
Um valor None remove a chave (volta ao padrão).
"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox, QFormLayout, QFrame,
                               QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox,
                               QToolButton, QVBoxLayout, QWidget)

from .model import KEY_GROUPS, KNOWN_KEYS, WIDGET_LABELS, screen_size

FONT_LABELS = {1: "Texto 13 px", 2: "Texto 16 px", 3: "Título 21 px", 4: "Grande 30 px",
               5: "Números 52 px", 7: "Números 64 px (só números)", 6: "Números 88 px (só números)",
               8: "Marcha 140 px (só marcha)"}
OPS = [(">=", "≥"), (">", ">"), ("<=", "≤"), ("<", "<"), ("==", "="), ("!=", "≠"),
       ("available", "disponível"), ("unavailable", "indisponível")]
MODES = [("abs", "valor absoluto"), ("pct_rpm_max", "% do RPM máximo"), ("pct_rpm_shift", "% do RPM de troca")]
GREEN = "#22DD44"


# --- controles básicos (Row, Num, Color, FieldSelect, Sel) ------------------------------
def hint(text: str) -> QLabel:
    lb = QLabel(text)
    lb.setWordWrap(True)
    lb.setStyleSheet("color:#8a93a3; font-size:11px;")
    return lb


class ColorPick(QWidget):
    """Botão de cor; com allow_none mostra a caixa “transparente” (sem cor = padrão)."""

    def __init__(self, value: str | None, on_change: Callable[[str | None], None], allow_none: bool = False,
                 none_default: str = "#1A1E26"):
        super().__init__()
        self._on = on_change
        self._none_default = none_default
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.btn = QPushButton()
        self.btn.setFixedHeight(22)
        self.btn.clicked.connect(self._pick)
        lay.addWidget(self.btn, 1)
        self.none = None
        if allow_none:
            self.none = QCheckBox("transparente")
            self.none.toggled.connect(self._toggle_none)
            lay.addWidget(self.none)
        self._set(value)

    def _set(self, v: str | None) -> None:
        self.value = v
        if self.none is not None:
            self.none.blockSignals(True)
            self.none.setChecked(v is None)
            self.none.blockSignals(False)
        self.btn.setEnabled(v is not None or self.none is None)
        if v:
            fg = "#000" if QColor(v).lightness() > 140 else "#fff"
            self.btn.setStyleSheet(f"background:{v}; color:{fg}; border:1px solid #555;")
            self.btn.setText(v.upper())
        else:
            self.btn.setStyleSheet("")
            self.btn.setText("—" if self.none is not None else "(padrão)")

    def _pick(self) -> None:
        c = QColorDialog.getColor(QColor(self.value or "#FFFFFF"), self, "Cor")
        if c.isValid():
            self._set(c.name().upper())
            self._on(self.value)

    def _toggle_none(self, on: bool) -> None:
        self._set(None if on else self._none_default)
        self._on(self.value)


def num(value, on_change: Callable[[float], None], lo: float = -1e6, hi: float = 1e6, step: float = 1,
        decimals: int = 0) -> QWidget:
    if decimals == 0:
        sb = QSpinBox()
        sb.setRange(int(lo), int(hi))
        sb.setSingleStep(int(step))
        sb.setValue(int(value if value is not None else 0))
        sb.valueChanged.connect(lambda v: on_change(int(v)))
    else:
        sb = QDoubleSpinBox()
        sb.setRange(lo, hi)
        sb.setDecimals(decimals)
        sb.setSingleStep(step)
        sb.setValue(float(value if value is not None else 0))
        sb.valueChanged.connect(lambda v: on_change(round(float(v), decimals)))
    sb.setKeyboardTracking(False)
    return sb


def sel(value, options: list[tuple], on_change: Callable) -> QComboBox:
    cb = QComboBox()
    for v, label in options:
        cb.addItem(label, v)
    i = cb.findData(value)
    cb.setCurrentIndex(i if i >= 0 else 0)
    cb.currentIndexChanged.connect(lambda _i: on_change(cb.currentData()))
    return cb


class FieldSelect(QWidget):
    """Seletor de dado agrupado (Música, Relógio, PC, Motor, Carro, Corrida, Pneus…) + busca “…”."""

    def __init__(self, value: str | None, on_change: Callable[[str | None], None], allow_none: bool = False,
                 values=None, parent_for_dialog: QWidget | None = None):
        super().__init__()
        self._on = on_change
        self._values = values
        self._dlg_parent = parent_for_dialog
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.cb = QComboBox()
        self.cb.setMaxVisibleItems(24)
        bold = QFont()
        bold.setBold(True)
        if allow_none:
            self.cb.addItem("— nenhum —", None)
        if value and value not in KNOWN_KEYS:
            self.cb.addItem(value, value)
        for group, keys in KEY_GROUPS.items():
            self.cb.addItem(group, "__group__")
            gi = self.cb.count() - 1
            self.cb.setItemData(gi, bold, Qt.ItemDataRole.FontRole)
            self.cb.model().item(gi).setEnabled(False)
            for k, desc in keys.items():
                self.cb.addItem(f"   {desc}", k)
                self.cb.setItemData(self.cb.count() - 1, k, Qt.ItemDataRole.ToolTipRole)
        i = self.cb.findData(value)
        self.cb.setCurrentIndex(i if i >= 0 else 0)
        self.cb.currentIndexChanged.connect(lambda _i: self._emit())
        lay.addWidget(self.cb, 1)
        b = QToolButton()
        b.setText("…")
        b.setToolTip("Buscar dado (com descrição e valor atual)")
        b.clicked.connect(self._search)
        lay.addWidget(b)

    def _emit(self) -> None:
        v = self.cb.currentData()
        if v != "__group__":
            self._on(v)

    def _search(self) -> None:
        from .editor import KeyPicker
        dlg = KeyPicker(self._values, self._dlg_parent or self)
        if dlg.exec() and dlg.key:
            i = self.cb.findData(dlg.key)
            if i < 0:
                self.cb.insertItem(0, dlg.key, dlg.key)
                i = 0
            self.cb.setCurrentIndex(i)


class Section(QWidget):
    """<details>: título clicável que abre/fecha o conteúdo."""

    def __init__(self, title: str, open_: bool, store: dict):
        super().__init__()
        self._store, self._key = store, title.split(" (")[0]
        self.btn = QToolButton()
        self.btn.setText(title)
        self.btn.setCheckable(True)
        self.btn.setChecked(store.get(self._key, open_))
        self.btn.setStyleSheet("QToolButton{border:none; font-weight:bold; padding:4px 0;}")
        self.btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.btn.toggled.connect(self._toggle)
        self.body = QWidget()
        self.form = QFormLayout(self.body)
        self.form.setContentsMargins(8, 0, 0, 6)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet("color:#333")
        lay.addWidget(line)
        lay.addWidget(self.btn)
        lay.addWidget(self.body)
        self._toggle(self.btn.isChecked())

    def _toggle(self, on: bool) -> None:
        self._store[self._key] = on
        self.btn.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow)
        self.body.setVisible(on)

    def row(self, label: str, w: QWidget, tip: str = "") -> QWidget:
        if tip:
            w.setToolTip(tip)
        self.form.addRow(label, w)
        if tip and self.form.labelForField(w):
            self.form.labelForField(w).setToolTip(tip)
        return w

    def add(self, w: QWidget) -> QWidget:
        self.form.addRow(w)
        return w


# --- painel ----------------------------------------------------------------------------
class PropertiesPanel(QWidget):
    def __init__(self, patch: Callable[[dict, str | None], None], patch_layout: Callable[[dict, str | None], None],
                 values_getter: Callable[[], object]):
        super().__init__()
        self._patch_cb, self._patch_layout_cb = patch, patch_layout
        self._values = values_getter
        self._open: dict[str, bool] = {}
        self._layout: dict = {}
        self._widgets: list[dict] = []
        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(4, 4, 4, 4)
        self._content: QWidget | None = None

    # alterações -------------------------------------------------------------------------
    def patch(self, changes: dict, tag: str | None = None, rebuild: bool = False) -> None:
        self._patch_cb(changes, tag)
        if rebuild:
            QTimer.singleShot(0, self.rebuild)

    def patch_layout(self, changes: dict, tag: str | None = None, rebuild: bool = False) -> None:
        self._patch_layout_cb(changes, tag)
        if rebuild:
            QTimer.singleShot(0, self.rebuild)

    def set_context(self, layout: dict, widgets: list[dict]) -> None:
        self._layout, self._widgets = layout, widgets
        self.rebuild()

    def rebuild(self) -> None:
        if self._content is not None:
            self._content.setParent(None)
            self._content.deleteLater()
        self._content = QWidget()
        self._v = QVBoxLayout(self._content)
        self._v.setContentsMargins(0, 0, 0, 0)
        if not self._widgets:
            self._build_layout_props()
        elif len(self._widgets) > 1:
            self._build_multi()
        else:
            self._build_widget(self._widgets[0])
        self._v.addStretch(1)
        self._root.addWidget(self._content)
        self._content.adjustSize()
        self.adjustSize()
        self.updateGeometry()

    def _title(self, text: str) -> None:
        t = QLabel(text)
        t.setStyleSheet("font-size:15px; font-weight:bold; padding:2px 0 6px 0;")
        self._v.addWidget(t)

    def _form(self) -> QFormLayout:
        box = QWidget()
        f = QFormLayout(box)
        f.setContentsMargins(0, 0, 0, 0)
        self._v.addWidget(box)
        return f

    def _section(self, title: str, open_: bool) -> Section:
        s = Section(title, open_, self._open)
        self._v.addWidget(s)
        return s

    # nada selecionado: a tela ------------------------------------------------------------
    def _build_layout_props(self) -> None:
        L = self._layout
        self._title("Tela")
        f = self._form()
        name = QLineEdit(L.get("name", ""))
        name.setMaxLength(40)
        name.textEdited.connect(lambda v: self.patch_layout({"name": v or None}, "name"))
        f.addRow("Nome", name)
        desc = QLineEdit(L.get("desc", ""))
        desc.setMaxLength(300)
        desc.textEdited.connect(lambda v: self.patch_layout({"desc": v or None}, "desc"))
        f.addRow("Descrição", desc)
        f.addRow("Fundo", ColorPick(L.get("bg", "#000000"), lambda v: self.patch_layout({"bg": v or "#000000"})))
        f.addRow("Orientação", sel(L.get("orient", "landscape"),
                                   [("landscape", "Paisagem 320×240"), ("portrait", "Retrato 240×320"),
                                    ("landscape_flipped", "Paisagem invertida"),
                                    ("portrait_flipped", "Retrato invertido")],
                                   lambda o: self.patch_layout({"orient": None if o == "landscape" else o},
                                                               rebuild=True)))
        self._v.addWidget(hint("Selecione um componente para editar. Shift+clique ou arraste na área vazia para "
                               "selecionar vários."))

    # vários selecionados ----------------------------------------------------------------
    def _build_multi(self) -> None:
        self._title(f"{len(self._widgets)} componentes")
        f = self._form()
        f.addRow("Cor", ColorPick(self._widgets[0].get("color", "#FFFFFF"),
                                  lambda v: self.patch({"color": v or "#FFFFFF"})))
        self._v.addWidget(hint("Alterações aplicadas a todos os selecionados."))

    # um selecionado ----------------------------------------------------------------------
    def _build_widget(self, w: dict) -> None:
        t = w["type"]
        P = self.patch
        self._title(w.get("name") or w.get("id") or WIDGET_LABELS.get(t, t))
        f = self._form()
        name = QLineEdit(w.get("name", ""))
        name.setMaxLength(60)
        name.setPlaceholderText(w.get("id", ""))
        name.textEdited.connect(lambda v: P({"name": v or None}, "name"))
        f.addRow("Nome", name)
        f.addRow("Tipo", QLabel(WIDGET_LABELS.get(t, t)))
        sw, sh = screen_size(self._layout)
        grid = QWidget()
        g = QGridLayout(grid)
        g.setContentsMargins(0, 0, 0, 0)
        for col, (lbl, key, lo, hi) in enumerate((("X", "x", 0, sw - 1), ("Y", "y", 0, sh - 1),
                                                  ("L", "w", 1, sw), ("A", "h", 1, sh))):
            g.addWidget(QLabel(lbl), 0, col * 2)
            g.addWidget(num(w.get(key, 0), lambda v, key=key: P({key: v}, key), lo, hi), 0, col * 2 + 1)
        self._v.addWidget(grid)
        self.geom_grid = grid

        is_text = t in ("text", "value", "tile")
        has_field = t in ("value", "bar", "gauge", "text", "tile", "progress") or \
            (t == "shift" and w.get("mode", "legacy") == "legacy")

        # Aparência --------------------------------------------------------------------
        s = self._section("Aparência", True)
        if t != "shift":
            s.row("Preenchimento" if t == "rect" else "Cor",
                  ColorPick(w.get("color", "#FFFFFF"), lambda v: P({"color": v or "#FFFFFF"})))
        if t == "rect":
            s.row("Formato", sel(w.get("shape") or ("round" if w.get("radius") else "rect"),
                                 [("rect", "Retângulo"), ("round", "Arredondado"), ("circle", "Círculo")],
                                 lambda v: P({"shape": v})))
        if t not in ("rect", "artwork"):
            s.row("Fundo", ColorPick(w.get("bg"), lambda v: P({"bg": v}), allow_none=True))
        s.row("Raio da borda", num(w.get("radius", 0), lambda v: P({"radius": v or None}, "radius"), 0, 160))
        s.row("Borda (px)", num(w.get("bw", 0), lambda v: P({"bw": v or None}, "bw", rebuild=bool(v) != bool(w.get("bw"))),
                                0, 20))
        if w.get("bw", 0) > 0:
            s.row("Cor da borda", ColorPick(w.get("bc", "#FFFFFF"), lambda v: P({"bc": v})))
        if is_text or t == "gauge":
            s.row("Fonte / tamanho", sel(w.get("font", 2), list(FONT_LABELS.items()), lambda v: P({"font": v})))
        if is_text:
            s.row("Alinhamento", sel(w.get("align", "left"), [("left", "Esquerda"), ("center", "Centro"),
                                                               ("right", "Direita")],
                                     lambda v: P({"align": None if v == "left" else v})))
            txt = QLineEdit(w.get("text", ""))
            txt.setMaxLength(63)
            txt.setPlaceholderText("ex.: CPU {hw.cpu}%" if t != "value" else "ex.: P")
            txt.textEdited.connect(lambda v: P({"text": v or None}, "text"))
            s.row("Prefixo" if t == "value" else "Texto", txt,
                  "" if t == "value" else "Texto fixo ou modelo com {chave}; vazio = mostra o dado")

        # Dados ------------------------------------------------------------------------
        if has_field:
            d = self._section("Dados", True)
            d.row("Fonte de dados", FieldSelect(w.get("bind"), lambda v: P({"bind": v}, rebuild=True),
                                                allow_none=t in ("text", "tile"), values=self._values(),
                                                parent_for_dialog=self))
            if w.get("bind"):
                d.add(hint(KNOWN_KEYS.get(w["bind"], "")))
            if t == "value":
                d.row("Formato", sel(w.get("fmt", "number"),
                                     [("number", "Número"), ("laptime", "Tempo de volta (m:ss.mmm)"),
                                      ("delta", "Delta (±s.mmm)"), ("gear", "Marcha (R/N/1…)"),
                                      ("clock", "Relógio (h:mm:ss)")],
                                     lambda v: P({"fmt": None if v == "number" else v})))
                d.row("Casas decimais", num(w.get("dec", 0), lambda v: P({"dec": v or None}, "dec"), 0, 6))
                unit = QLineEdit(w.get("unit", ""))
                unit.setMaxLength(11)
                unit.textEdited.connect(lambda v: P({"unit": v or None}, "unit"))
                d.row("Unidade", unit)
            if t in ("value", "bar", "gauge"):
                d.row("Multiplicador", num(w.get("mul", 1), lambda v: P({"mul": None if v == 1 else v}, "mul"),
                                           -1e6, 1e6, 0.001, 6),
                      "Conversão de unidade: kPa→psi 0,145038; km/h→mph 0,621371; kPa→bar 0,01")
            if t in ("bar", "gauge"):
                d.row("Mínimo", num(w.get("min", 0), lambda v: P({"min": v or None}, "min"), -1e6, 1e6, 0.1, 2))
                d.row("Máximo vem de", FieldSelect(w.get("maxk"), lambda v: P({"maxk": v}, rebuild=True),
                                                   allow_none=True, values=self._values(), parent_for_dialog=self),
                      "Ex.: RPM máximo do veículo informado pelo jogo")
                if not w.get("maxk"):
                    d.row("Máximo", num(w.get("max", 100), lambda v: P({"max": v}, "max"), 0.01, 1e6, 0.1, 2))
            if t == "progress":
                d.row("Máximo", num(w.get("max", 100), lambda v: P({"max": v}, "max"), 0.01, 1e6, 0.1, 2))

        # Parâmetros / Shift light ---------------------------------------------------------
        if t in ("shift", "gauge", "bar"):
            p = self._section("Shift light" if t == "shift" else "Parâmetros", True)
            getattr(self, f"_params_{t}")(p, w)

        # Campos próprios deste projeto (quadro, alerta, rolagem…) ---------------------------
        self._extras(w)

        # Regras e visibilidade --------------------------------------------------------------
        rules = w.get("rules") or []
        r = self._section(f"Regras de cor / alertas ({len(rules)})", False)
        self._rules_editor(r, w)
        vis = w.get("vis") or []
        v = self._section(f"Condições de visibilidade ({len(vis)})", False)
        self._vis_editor(v, w)

    # parâmetros ------------------------------------------------------------------------
    def _params_shift(self, s: Section, w: dict) -> None:
        P = self.patch
        n = w.get("n", 10)
        s.row("Segmentos", num(n, lambda v: P({"n": v}, "n", rebuild=True), 1, 24))
        s.row("Formato", sel(w.get("shape", "round"), [("rect", "Retângulo"), ("round", "Arredondado"),
                                                      ("circle", "Círculo (LED)")], lambda v: P({"shape": v})))
        s.row("Espaçamento", num(w.get("gap", 3), lambda v: P({"gap": v}, "gap"), 0, 40))
        s.row("Preenchimento", sel(w.get("dir", "ltr"), [("ltr", "Esquerda → direita"), ("rtl", "Direita → esquerda"),
                                                         ("center", "Bordas → centro")],
                                   lambda v: P({"dir": None if v == "ltr" else v})))
        mode = w.get("mode", "legacy")
        s.row("Modo", sel(mode, [("auto", "Automático"), ("manual", "Manual"),
                                 ("legacy", "Por dado (% do máximo)")],
                          lambda v: P({"mode": None if v == "legacy" else v}, rebuild=True)),
              "Automático usa o RPM de troca do jogo (ou as luzes de giro do jogo); manual usa os limites abaixo.")
        if mode == "auto":
            s.row("Início (% do RPM de troca)", num(w.get("start_pct", 75), lambda v: P({"start_pct": v}, "sp"), 0, 99))
            s.row("Troca sem dado do jogo (% do RPM máx.)",
                  num(w.get("fb_pct", 95), lambda v: P({"fb_pct": v}, "fb"), 50, 100))
        elif mode == "manual":
            s.row("RPM inicial", num(w.get("rpm0", 5000), lambda v: P({"rpm0": v}, "rpm0"), 0, 65535, 100))
            s.row("RPM de troca", num(w.get("rpm1", 7500), lambda v: P({"rpm1": v}, "rpm1"), 0, 65535, 100))
        else:
            s.row("Acende a partir de", num(w.get("low", w.get("max", 100) * 0.6),
                                            lambda v: P({"low": v}, "low"), 0, 1e6, 1, 1))
            s.row("Troca (pisca) em", num(w.get("warn", w.get("max", 100) * 0.95),
                                          lambda v: P({"warn": v}, "warn"), 0, 1e6, 1, 1))
        s.row("Piscar na troca (Hz)", num(w.get("hz", 8), lambda v: P({"hz": v}, "hz"), 0, 30))
        s.row("Cor ao piscar", ColorPick(w.get("color", "#FF1A1A"), lambda v: P({"color": v})))
        s.row("Cor apagado", ColorPick(w.get("color2", "#1C1F26"), lambda v: P({"color2": v})))
        cols = list(w.get("colors") or [])
        sw_box = QWidget()
        sw_lay = QHBoxLayout(sw_box)
        sw_lay.setContentsMargins(0, 0, 0, 0)
        sw_lay.setSpacing(2)
        for i in range(n):
            cur = cols[i] if i < len(cols) else (cols[-1] if cols else _zone(i, n))
            b = QPushButton()
            b.setFixedSize(18, 18)
            b.setToolTip(f"Segmento {i + 1}")
            b.setStyleSheet(f"background:{cur}; border:1px solid #444;")
            b.clicked.connect(lambda _c=False, i=i: self._seg_color(w, i, n))
            sw_lay.addWidget(b)
        sw_lay.addStretch(1)
        s.add(sw_box)
        if cols:
            reset = QPushButton("Cores padrão (verde/amarelo/vermelho)")
            reset.clicked.connect(lambda: P({"colors": None}, rebuild=True))
            s.add(reset)
        s.add(hint("Clique num quadradinho para mudar a cor daquele segmento."))

    def _seg_color(self, w: dict, i: int, n: int) -> None:
        cols = list(w.get("colors") or [])
        full = [cols[j] if j < len(cols) else (cols[-1] if cols else _zone(j, n)) for j in range(n)]
        c = QColorDialog.getColor(QColor(full[i]), self, f"Segmento {i + 1}")
        if c.isValid():
            full[i] = c.name().upper()
            self.patch({"colors": full}, rebuild=True)

    def _params_gauge(self, s: Section, w: dict) -> None:
        P = self.patch
        s.row("Estilo", sel(w.get("style", "arc"), [("arc", "Arco preenchido"), ("needle", "Ponteiro"),
                                                   ("segments", "Segmentos")],
                            lambda v: P({"style": None if v == "arc" else v})))
        s.row("Ângulo inicial (°)", num(w.get("a0", 225), lambda v: P({"a0": None if v == 225 else v}, "a0"), -360, 360))
        s.row("Abertura (°)", num(w.get("sweep", 270), lambda v: P({"sweep": None if v == 270 else v}, "sweep"), 1, 360))
        s.row("Espessura", num(w.get("thick") or w.get("radius") or 12, lambda v: P({"thick": v}, "thick"), 1, 120))
        s.row("Segmentos", num(w.get("segs", 0), lambda v: P({"segs": v or None}, "segs"), 0, 60))
        s.row("Marcas", num(w.get("ticks", 0), lambda v: P({"ticks": v or None}, "ticks"), 0, 30))
        s.row("Cor do trilho", ColorPick(w.get("color2", "#20242C"), lambda v: P({"color2": v})))
        s.row("Cor do ponteiro", ColorPick(w.get("nc", "#FF3030"), lambda v: P({"nc": v})))
        txt = QLineEdit(w.get("text", ""))
        txt.setMaxLength(63)
        txt.setPlaceholderText("ex.: {tel.gear}")
        txt.textEdited.connect(lambda v: P({"text": v or None}, "text"))
        s.row("Texto no centro", txt)
        lbl = QLineEdit(w.get("label", ""))
        lbl.setMaxLength(23)
        lbl.textEdited.connect(lambda v: P({"label": v or None}, "label"))
        s.row("Rótulo", lbl)

    def _params_bar(self, s: Section, w: dict) -> None:
        P = self.patch
        s.row("Direção", sel(w.get("dir", "ltr"), [("ltr", "Esquerda → direita"), ("rtl", "Direita → esquerda"),
                                                  ("btt", "Baixo → cima"), ("ttb", "Cima → baixo"),
                                                  ("center", "A partir do centro")],
                             lambda v: P({"dir": None if v == "ltr" else v})))
        s.row("Segmentos (0 = contínua)", num(w.get("segs", 0), lambda v: P({"segs": v or None}, "segs"), 0, 60))
        s.row("Espaço entre segmentos", num(w.get("gap", 2), lambda v: P({"gap": v}, "gap"), 0, 20))
        s.row("Cor do trilho", ColorPick(w.get("color2", "#20242C"), lambda v: P({"color2": v})))

    # campos específicos deste projeto ----------------------------------------------------------
    def _extras(self, w: dict) -> None:
        t = w["type"]
        P = self.patch
        rows = []
        if t in ("text", "tile"):
            ph = QLineEdit(w.get("placeholder", ""))
            ph.setMaxLength(63)
            ph.textEdited.connect(lambda v: P({"placeholder": v or None}, "ph"))
            rows.append(("Se vazio", ph, "Mostrado quando o dado não existe"))
        if t == "text":
            sc = QCheckBox("rolar texto longo")
            sc.setChecked(bool(w.get("scroll")))
            sc.toggled.connect(lambda v: P({"scroll": True if v else None}))
            rows.append(("", sc, ""))
        if t == "tile":
            lb = QLineEdit(w.get("label", ""))
            lb.setMaxLength(23)
            lb.textEdited.connect(lambda v: P({"label": v or None}, "label"))
            rows.append(("Rótulo", lb, ""))
            rows.append(("Cor do alarme", ColorPick(w.get("color2"), lambda v: P({"color2": v}), allow_none=True,
                                                    none_default="#E22134"), "transparente = vermelho padrão"))
        if t in ("tile", "bar", "gauge"):
            rows.append(("Alarme ≥", num(w.get("warn", -1), lambda v: P({"warn": None if v < 0 else v}, "warn"),
                                         -1, 1e6, 1, 1), "-1 = sem alarme (fica laranja/vermelho acima)"))
        if t == "tile":
            rows.append(("Alarme <", num(w.get("low", -1), lambda v: P({"low": None if v < 0 else v}, "low"),
                                         -1, 1e6, 1, 1), "-1 = sem alarme baixo"))
        if t in ("play", "eq"):
            rows.append(("Cor 2", ColorPick(w.get("color2"), lambda v: P({"color2": v}), allow_none=True), ""))
        if t == "progress":
            rows.append(("Cor do trilho", ColorPick(w.get("color2"), lambda v: P({"color2": v}), allow_none=True), ""))
        vis = QCheckBox("visível")
        vis.setChecked(w.get("visible", True))
        vis.toggled.connect(lambda v: P({"visible": None if v else False}))
        rows.append(("", vis, ""))
        lock = QCheckBox("travado (não move com o mouse)")
        lock.setChecked(bool(w.get("lock")))
        lock.toggled.connect(lambda v: P({"lock": True if v else None}))
        rows.append(("", lock, ""))
        s = self._section("Outros", True)
        for label, widget, tip in rows:
            s.row(label, widget, tip)

    # regras de cor ---------------------------------------------------------------------------
    def _cond_editor(self, c: dict, on_change: Callable[[dict, bool], None]) -> QWidget:
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(FieldSelect(c.get("f", "tel.rpm"), lambda f: on_change({**c, "f": f or "tel.rpm"}, False),
                                  values=self._values(), parent_for_dialog=self))
        row = QHBoxLayout()
        op = c.get("op", ">=")
        row.addWidget(sel(op, OPS, lambda v: on_change({**c, "op": v},
                                                       (v in ("available", "unavailable")) !=
                                                       (op in ("available", "unavailable")))))
        if op not in ("available", "unavailable"):
            row.addWidget(num(c.get("v", 0), lambda v: on_change({**c, "v": v}, False), -1e6, 1e6, 0.1, 2), 1)
            row.addWidget(sel(c.get("m", "abs"), MODES, lambda v: on_change({**c, "m": v}, False)))
        lay.addLayout(row)
        return box

    @staticmethod
    def _clean_cond(c: dict) -> dict:
        out = {"f": c.get("f", "tel.rpm"), "op": c.get("op", ">=")}
        if out["op"] not in ("available", "unavailable"):
            out["v"] = c.get("v", 0)
            if c.get("m", "abs") != "abs":
                out["m"] = c["m"]
        return out

    def _default_cond(self, w: dict) -> dict:
        return {"f": w.get("bind") or "tel.rpm", "op": ">=", "v": 0}

    def _rules_editor(self, s: Section, w: dict) -> None:
        rules = [dict(r) for r in (w.get("rules") or [])]

        def commit(new_rules, rebuild=False, tag=None):
            out = []
            for r in new_rules:
                o = self._clean_cond(r)
                for k in ("c", "b"):
                    if r.get(k):
                        o[k] = r[k]
                if r.get("hz"):
                    o["hz"] = r["hz"]
                out.append(o)
            self.patch({"rules": out or None}, tag, rebuild=rebuild)

        s.add(hint('A primeira regra verdadeira vence. "Piscar" alterna a visibilidade.'))
        for i, r in enumerate(rules):
            card = QFrame()
            card.setStyleSheet("QFrame{border:1px solid #3a3a3a; border-radius:6px;}")
            cl = QVBoxLayout(card)
            head = QHBoxLayout()
            title = QLabel(f"<b>Regra {i + 1}</b>")
            title.setStyleSheet("border:none")
            head.addWidget(title)
            head.addStretch(1)
            up = QToolButton()
            up.setText("↑")
            up.setEnabled(i > 0)
            up.clicked.connect(lambda _c=False, i=i: commit(rules[:i - 1] + [rules[i], rules[i - 1]] + rules[i + 1:], True))
            rm = QToolButton()
            rm.setText("✕")
            rm.clicked.connect(lambda _c=False, i=i: commit(rules[:i] + rules[i + 1:], True))
            head.addWidget(up)
            head.addWidget(rm)
            cl.addLayout(head)

            def set_rule(i, nr, rebuild=False):
                rules[i] = nr
                commit(rules, rebuild, f"rule{i}")

            cl.addWidget(self._cond_editor(r, lambda nc, rb, i=i: set_rule(i, {**rules[i], **nc}, rb)))
            acts = QHBoxLayout()
            for key, label, default in (("c", "cor", "#FF2222"), ("b", "fundo", "#B01818")):
                chk = QCheckBox(label)
                chk.setStyleSheet("border:none")
                chk.setChecked(bool(r.get(key)))
                chk.toggled.connect(lambda on, i=i, key=key, default=default:
                                    set_rule(i, {**rules[i], key: default if on else None}, True))
                acts.addWidget(chk)
                if r.get(key):
                    acts.addWidget(ColorPick(r[key], lambda v, i=i, key=key: set_rule(i, {**rules[i], key: v})))
            acts.addWidget(QLabel("piscar (Hz)"))
            acts.addWidget(num(r.get("hz", 0), lambda v, i=i: set_rule(i, {**rules[i], "hz": v}), 0, 30))
            cl.addLayout(acts)
            s.add(card)
        add = QPushButton("+ Regra de cor")
        add.clicked.connect(lambda: commit(rules + [{**self._default_cond(w), "c": "#FF2222"}], True))
        s.add(add)

    def _vis_editor(self, s: Section, w: dict) -> None:
        conds = [dict(c) for c in (w.get("vis") or [])]

        def commit(new, rebuild=False, tag=None):
            self.patch({"vis": [self._clean_cond(c) for c in new] or None}, tag, rebuild=rebuild)

        s.add(hint("O componente só aparece quando TODAS as condições forem verdadeiras."))
        for i, c in enumerate(conds):
            card = QFrame()
            card.setStyleSheet("QFrame{border:1px solid #3a3a3a; border-radius:6px;}")
            cl = QVBoxLayout(card)

            def set_c(i, nc, rb):
                conds[i] = nc
                commit(conds, rb, f"vis{i}")

            cl.addWidget(self._cond_editor(c, lambda nc, rb, i=i: set_c(i, nc, rb)))
            rm = QPushButton("Remover")
            rm.clicked.connect(lambda _c=False, i=i: commit(conds[:i] + conds[i + 1:], True))
            cl.addWidget(rm)
            s.add(card)
        add = QPushButton("+ Condição")
        add.clicked.connect(lambda: commit(conds + [self._default_cond(w)], True))
        s.add(add)


def _zone(i: int, n: int) -> str:
    return "#22C55E" if i < n * 5 // 10 else ("#FACC15" if i < n * 8 // 10 else "#E22134")

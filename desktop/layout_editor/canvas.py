"""Canvas de prévia (320x240 ou 240x320, escala 2x): usado pelo editor e pelo simulador.

Edição: clique seleciona · Shift+clique soma/remove da seleção · arrastar no vazio seleciona por área ·
arrastar move (todos os selecionados) · alça verde redimensiona · ímã nas bordas/centros e grade.
"""

from __future__ import annotations

from PIL import Image
from PySide6.QtCore import QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QSizePolicy, QWidget

from .model import screen_size
from .render import PreviewRenderer, SimValues

SNAP_PX = 4
HANDLE = 5  # px de tela (lógicos)


def pil_to_qpixmap(img: Image.Image) -> QPixmap:
    img = img.convert("RGB")
    data = img.tobytes("raw", "RGB")
    qimg = QImage(data, img.width, img.height, img.width * 3, QImage.Format.Format_RGB888)
    return QPixmap.fromImage(qimg.copy())


class LayoutCanvas(QWidget):
    selected = Signal(int)            # elemento principal (-1 = nenhum)
    selection_changed = Signal()      # seleção (um ou vários) mudou
    geometry_changed = Signal(int)
    edit_started = Signal()           # antes de arrastar/mover com teclado (ponto de desfazer)

    def __init__(self, values: SimValues, editable: bool = True, scale: int = 2, parent=None):
        super().__init__(parent)
        self.values = values
        self.editable = editable
        self.scale = scale
        self.layout_data: dict = {"v": 1, "screen": "clock", "widgets": []}
        self.artwork: Image.Image | None = None
        self.sel = -1                     # principal (tem a alça de redimensionar)
        self.multi: set[int] = set()      # demais selecionados
        self.show_outlines = editable
        self.offline_overlay = False
        self.post_render = None  # função(img) desenhada por cima (ex.: aviso de volume)
        self.grid = 0            # grade magnética em px (0 = livre)
        self.snap_edges = True   # encaixa nas bordas/centros dos outros elementos e da tela
        self._guides: list[tuple[str, int]] = []
        self._renderer = PreviewRenderer()
        self._drag: tuple | None = None
        self._band: tuple[QPoint, QPoint] | None = None
        self._sw, self._sh = 0, 0
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._resize_to_layout()
        self.setMouseTracking(True)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.update)
        self._timer.start(40)

    # -- seleção --------------------------------------------------------------------------
    def selection(self) -> list[int]:
        n = len(self.layout_data.get("widgets", []))
        s = {i for i in self.multi | ({self.sel} if self.sel >= 0 else set()) if 0 <= i < n}
        return sorted(s)

    def set_selection(self, idxs: list[int], primary: int | None = None) -> None:
        idxs = [i for i in idxs if i >= 0]
        self.sel = primary if primary is not None and primary in idxs else (idxs[-1] if idxs else -1)
        self.multi = set(idxs) - {self.sel}
        self.update()

    def set_selected(self, idx: int) -> None:
        self.set_selection([idx] if idx >= 0 else [])

    def _emit_selection(self) -> None:
        self.selected.emit(self.sel)
        self.selection_changed.emit()

    def _resize_to_layout(self) -> None:
        sw, sh = screen_size(self.layout_data)
        if (sw, sh) != (self._sw, self._sh):
            self._sw, self._sh = sw, sh
            self.setFixedSize(sw * self.scale + 2, sh * self.scale + 2)

    def set_layout(self, layout: dict) -> None:
        self.layout_data = layout
        n = len(layout.get("widgets", []))
        if self.sel >= n:
            self.sel = -1
        self.multi = {i for i in self.multi if i < n}
        self._resize_to_layout()
        self.update()

    def snapshot(self) -> Image.Image:
        img = self._renderer.render(self.layout_data, self.values, self.artwork)
        if self.post_render:
            self.post_render(img)
        return img

    # -- desenho ---------------------------------------------------------------
    def paintEvent(self, _ev) -> None:
        self._resize_to_layout()
        p = QPainter(self)
        sw, sh, s = self._sw, self._sh, self.scale
        img = self.snapshot()
        pm = pil_to_qpixmap(img).scaled(sw * s, sh * s)
        p.drawPixmap(1, 1, pm)
        p.setPen(QPen(QColor("#3a3a3a"), 1))
        p.drawRect(0, 0, sw * s + 1, sh * s + 1)
        if self.editable and self.grid >= 4:
            p.setPen(QPen(QColor(255, 255, 255, 18), 1))
            for gx in range(0, sw, self.grid):
                p.drawLine(1 + gx * s, 1, 1 + gx * s, sh * s)
            for gy in range(0, sh, self.grid):
                p.drawLine(1, 1 + gy * s, sw * s, 1 + gy * s)
        if self._guides:
            p.setPen(QPen(QColor("#FF4FD8"), 1, Qt.PenStyle.DashLine))
            for axis, v in self._guides:
                if axis == "x":
                    p.drawLine(1 + v * s, 1, 1 + v * s, sh * s)
                else:
                    p.drawLine(1, 1 + v * s, sw * s, 1 + v * s)
        widgets = self.layout_data.get("widgets", [])
        if self.show_outlines:
            p.setPen(QPen(QColor(255, 255, 255, 40), 1, Qt.PenStyle.DotLine))
            for w in widgets:
                p.drawRect(self._wrect(w))
        for i in self.selection():
            r = self._wrect(widgets[i])
            p.setPen(QPen(QColor("#1DB954"), 2, Qt.PenStyle.SolidLine if i == self.sel else Qt.PenStyle.DashLine))
            p.drawRect(r)
            if self.editable and i == self.sel and not self.multi:
                hs = HANDLE * s
                p.fillRect(QRect(r.right() - hs + 1, r.bottom() - hs + 1, hs, hs), QColor("#1DB954"))
        if self._band:
            a, b = self._band
            p.setPen(QPen(QColor("#1DB954"), 1, Qt.PenStyle.DashLine))
            p.fillRect(self._band_rect_px(), QColor(29, 185, 84, 40))
            p.drawRect(self._band_rect_px())

    def _wrect(self, w) -> QRect:
        s = self.scale
        return QRect(1 + w["x"] * s, 1 + w["y"] * s, w["w"] * s, w["h"] * s)

    def _band_rect(self) -> tuple[int, int, int, int]:
        a, b = self._band
        return min(a.x(), b.x()), min(a.y(), b.y()), max(a.x(), b.x()), max(a.y(), b.y())

    def _band_rect_px(self) -> QRect:
        x0, y0, x1, y1 = self._band_rect()
        s = self.scale
        return QRect(1 + x0 * s, 1 + y0 * s, (x1 - x0) * s, (y1 - y0) * s)

    # -- mouse --------------------------------------------------------------------
    def _to_screen(self, pos) -> QPoint:
        return QPoint(int((pos.x() - 1) / self.scale), int((pos.y() - 1) / self.scale))

    def _hit(self, pt: QPoint) -> int:
        widgets = self.layout_data.get("widgets", [])
        if 0 <= self.sel < len(widgets):  # o selecionado tem prioridade (inclui a alça)
            w = widgets[self.sel]
            if w["x"] <= pt.x() < w["x"] + w["w"] + 2 and w["y"] <= pt.y() < w["y"] + w["h"] + 2:
                return self.sel
        for i in range(len(widgets) - 1, -1, -1):
            w = widgets[i]
            if w.get("lock"):
                continue
            if w["x"] <= pt.x() < w["x"] + w["w"] and w["y"] <= pt.y() < w["y"] + w["h"]:
                return i
        return -1

    def mousePressEvent(self, ev) -> None:
        if not self.editable or ev.button() != Qt.MouseButton.LeftButton:
            return
        pt = self._to_screen(ev.position().toPoint())
        idx = self._hit(pt)
        shift = bool(ev.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        widgets = self.layout_data["widgets"]
        if idx < 0:
            if not shift:
                self.set_selection([])
            self._band = (pt, pt)
            self._emit_selection()
            self.update()
            return
        cur = self.selection()
        if shift:
            if idx in cur:
                cur.remove(idx)
                self.set_selection(cur)
            else:
                self.set_selection(cur + [idx], primary=idx)
            self._emit_selection()
            self.update()
            return
        if idx in cur and len(cur) > 1:
            self.sel = idx
            self.multi = set(cur) - {idx}
        else:
            self.set_selection([idx])
        self._emit_selection()
        if widgets[idx].get("lock"):
            return
        w = widgets[idx]
        near = not self.multi and pt.x() >= w["x"] + w["w"] - HANDLE and pt.y() >= w["y"] + w["h"] - HANDLE
        origs = {i: dict(widgets[i]) for i in self.selection() if not widgets[i].get("lock")}
        self._drag = ("resize" if near else "move", pt, origs)
        self._drag_started = False
        self.update()

    def mouseMoveEvent(self, ev) -> None:
        pt = self._to_screen(ev.position().toPoint())
        if self._band:
            self._band = (self._band[0], pt)
            self.update()
            return
        if not self._drag:
            if self.editable and 0 <= self.sel < len(self.layout_data.get("widgets", [])) and not self.multi:
                w = self.layout_data["widgets"][self.sel]
                near = (w["x"] + w["w"] - HANDLE <= pt.x() <= w["x"] + w["w"] + 1 and
                        w["y"] + w["h"] - HANDLE <= pt.y() <= w["y"] + w["h"] + 1)
                self.setCursor(Qt.CursorShape.SizeFDiagCursor if near else Qt.CursorShape.ArrowCursor)
            return
        mode, start, origs = self._drag
        dx, dy = pt.x() - start.x(), pt.y() - start.y()
        if (not dx and not dy) or self.sel not in origs:
            return
        if not self._drag_started:
            self._drag_started = True
            self.edit_started.emit()
        widgets = self.layout_data["widgets"]
        free = bool(ev.modifiers() & Qt.KeyboardModifier.AltModifier)  # Alt = sem ímã
        self._guides = []
        sw, sh = self._sw, self._sh
        if mode == "move":
            o = origs[self.sel]
            x, y = o["x"] + dx, o["y"] + dy
            if not free:
                x = self._snap_pos(x, o["w"], "x")
                y = self._snap_pos(y, o["h"], "y")
            dx, dy = x - o["x"], y - o["y"]
            # o grupo inteiro fica dentro da tela
            dx = max(dx, -min(v["x"] for v in origs.values()))
            dx = min(dx, min(sw - v["x"] - v["w"] for v in origs.values()))
            dy = max(dy, -min(v["y"] for v in origs.values()))
            dy = min(dy, min(sh - v["y"] - v["h"] for v in origs.values()))
            for i, v in origs.items():
                widgets[i]["x"] = v["x"] + dx
                widgets[i]["y"] = v["y"] + dy
        else:
            o = origs[self.sel]
            w = widgets[self.sel]
            r, b = o["x"] + o["w"] + dx, o["y"] + o["h"] + dy
            if not free:
                r = self._snap_edge(r, "x")
                b = self._snap_edge(b, "y")
            w["w"] = max(4, min(sw - w["x"], r - w["x"]))
            w["h"] = max(4, min(sh - w["y"], b - w["y"]))
        self.geometry_changed.emit(self.sel)
        self.update()

    def mouseReleaseEvent(self, ev) -> None:
        if self._band:
            x0, y0, x1, y1 = self._band_rect()
            self._band = None
            if x1 - x0 >= 2 or y1 - y0 >= 2:
                hit = [i for i, w in enumerate(self.layout_data.get("widgets", []))
                       if not w.get("lock") and w["x"] < x1 and x0 < w["x"] + w["w"] and w["y"] < y1 and y0 < w["y"] + w["h"]]
                shift = bool(ev.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                self.set_selection(sorted(set(hit) | (set(self.selection()) if shift else set())))
                self._emit_selection()
        self._drag = None
        self._guides = []
        self.update()

    # -- ímã --------------------------------------------------------------------------
    def _targets(self, axis: str) -> list[int]:
        size = self._sw if axis == "x" else self._sh
        out = [0, size // 2, size]
        sel = set(self.selection())
        for i, o in enumerate(self.layout_data.get("widgets", [])):
            if i in sel:
                continue
            a, n = (o["x"], o["w"]) if axis == "x" else (o["y"], o["h"])
            out += [a, a + n // 2, a + n]
        return out

    def _grid(self, v: int) -> int:
        return int(round(v / self.grid) * self.grid) if self.grid >= 2 else v

    def _snap_pos(self, v: int, size: int, axis: str) -> int:
        """Posição de um elemento: encaixa início/centro/fim em bordas próximas; senão na grade."""
        if self.snap_edges:
            best = None
            for t in self._targets(axis):
                for off in (0, size // 2, size):
                    d = t - (v + off)
                    if abs(d) <= SNAP_PX and (best is None or abs(d) < abs(best[0])):
                        best = (d, t)
            if best:
                self._guides.append((axis, best[1]))
                return v + best[0]
        return self._grid(v)

    def _snap_edge(self, v: int, axis: str) -> int:
        if self.snap_edges:
            for t in self._targets(axis):
                if abs(t - v) <= SNAP_PX:
                    self._guides.append((axis, t))
                    return t
        return self._grid(v)

    def keyPressEvent(self, ev) -> None:
        sel = self.selection()
        if not self.editable or not sel:
            return
        widgets = self.layout_data["widgets"]
        step = 10 if ev.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
        k = ev.key()
        moves = {Qt.Key.Key_Left: (-step, 0), Qt.Key.Key_Right: (step, 0),
                 Qt.Key.Key_Up: (0, -step), Qt.Key.Key_Down: (0, step)}
        if k == Qt.Key.Key_Escape:
            self.set_selection([])
            self._emit_selection()
            return
        if k not in moves:
            return
        if not ev.isAutoRepeat():
            self.edit_started.emit()
        dx, dy = moves[k]
        ws = [widgets[i] for i in sel if not widgets[i].get("lock")]
        if not ws:
            return
        dx = max(dx, -min(w["x"] for w in ws))
        dx = min(dx, min(self._sw - w["x"] - w["w"] for w in ws))
        dy = max(dy, -min(w["y"] for w in ws))
        dy = min(dy, min(self._sh - w["y"] - w["h"] for w in ws))
        for w in ws:
            w["x"] += dx
            w["y"] += dy
        self.geometry_changed.emit(self.sel)
        self.update()

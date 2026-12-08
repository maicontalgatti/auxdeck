"""Canvas de prévia 320x240 (escala 2x): usado pelo editor e pelo simulador."""

from __future__ import annotations

from PIL import Image
from PySide6.QtCore import QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QSizePolicy, QWidget

from .model import SCREEN_H, SCREEN_W
from .render import PreviewRenderer, SimValues

HANDLE = 5  # px de tela (lógicos)


def pil_to_qpixmap(img: Image.Image) -> QPixmap:
    img = img.convert("RGB")
    data = img.tobytes("raw", "RGB")
    qimg = QImage(data, img.width, img.height, img.width * 3, QImage.Format.Format_RGB888)
    return QPixmap.fromImage(qimg.copy())


class LayoutCanvas(QWidget):
    selected = Signal(int)
    geometry_changed = Signal(int)

    def __init__(self, values: SimValues, editable: bool = True, scale: int = 2, parent=None):
        super().__init__(parent)
        self.values = values
        self.editable = editable
        self.scale = scale
        self.layout_data: dict = {"v": 1, "screen": "clock", "widgets": []}
        self.artwork: Image.Image | None = None
        self.sel = -1
        self.show_outlines = editable
        self.offline_overlay = False
        self.post_render = None  # função(img) desenhada por cima (ex.: aviso de volume)
        self._renderer = PreviewRenderer()
        self._drag: tuple[str, QPoint, dict] | None = None
        self.setFixedSize(SCREEN_W * scale + 2, SCREEN_H * scale + 2)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.update)
        self._timer.start(40)

    def set_layout(self, layout: dict) -> None:
        self.layout_data = layout
        if self.sel >= len(layout.get("widgets", [])):
            self.sel = -1
        self.update()

    def set_selected(self, idx: int) -> None:
        self.sel = idx
        self.update()

    def snapshot(self) -> Image.Image:
        img = self._renderer.render(self.layout_data, self.values, self.artwork)
        if self.post_render:
            self.post_render(img)
        return img

    # -- desenho ---------------------------------------------------------------
    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        img = self.snapshot()
        pm = pil_to_qpixmap(img).scaled(SCREEN_W * self.scale, SCREEN_H * self.scale)
        p.drawPixmap(1, 1, pm)
        p.setPen(QPen(QColor("#3a3a3a"), 1))
        p.drawRect(0, 0, SCREEN_W * self.scale + 1, SCREEN_H * self.scale + 1)
        widgets = self.layout_data.get("widgets", [])
        if self.show_outlines:
            pen = QPen(QColor(255, 255, 255, 40), 1, Qt.PenStyle.DotLine)
            p.setPen(pen)
            for w in widgets:
                p.drawRect(self._wrect(w))
        if 0 <= self.sel < len(widgets):
            r = self._wrect(widgets[self.sel])
            p.setPen(QPen(QColor("#1DB954"), 2))
            p.drawRect(r)
            if self.editable:
                hs = HANDLE * self.scale
                p.fillRect(QRect(r.right() - hs + 1, r.bottom() - hs + 1, hs, hs), QColor("#1DB954"))

    def _wrect(self, w) -> QRect:
        s = self.scale
        return QRect(1 + w["x"] * s, 1 + w["y"] * s, w["w"] * s, w["h"] * s)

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
            if w["x"] <= pt.x() < w["x"] + w["w"] and w["y"] <= pt.y() < w["y"] + w["h"]:
                return i
        return -1

    def mousePressEvent(self, ev) -> None:
        if not self.editable or ev.button() != Qt.MouseButton.LeftButton:
            return
        pt = self._to_screen(ev.position().toPoint())
        idx = self._hit(pt)
        self.sel = idx
        self.selected.emit(idx)
        if idx >= 0:
            w = self.layout_data["widgets"][idx]
            near = pt.x() >= w["x"] + w["w"] - HANDLE and pt.y() >= w["y"] + w["h"] - HANDLE
            self._drag = ("resize" if near else "move", pt, dict(w))
        self.update()

    def mouseMoveEvent(self, ev) -> None:
        pt = self._to_screen(ev.position().toPoint())
        if not self._drag:
            if self.editable and 0 <= self.sel < len(self.layout_data.get("widgets", [])):
                w = self.layout_data["widgets"][self.sel]
                near = (w["x"] + w["w"] - HANDLE <= pt.x() <= w["x"] + w["w"] + 1 and
                        w["y"] + w["h"] - HANDLE <= pt.y() <= w["y"] + w["h"] + 1)
                self.setCursor(Qt.CursorShape.SizeFDiagCursor if near else Qt.CursorShape.ArrowCursor)
            return
        mode, start, orig = self._drag
        dx, dy = pt.x() - start.x(), pt.y() - start.y()
        w = self.layout_data["widgets"][self.sel]
        if mode == "move":
            w["x"] = max(0, min(SCREEN_W - w["w"], orig["x"] + dx))
            w["y"] = max(0, min(SCREEN_H - w["h"], orig["y"] + dy))
        else:
            w["w"] = max(4, min(SCREEN_W - w["x"], orig["w"] + dx))
            w["h"] = max(4, min(SCREEN_H - w["y"], orig["h"] + dy))
        self.geometry_changed.emit(self.sel)
        self.update()

    def mouseReleaseEvent(self, _ev) -> None:
        self._drag = None

    def keyPressEvent(self, ev) -> None:
        if not self.editable or not 0 <= self.sel < len(self.layout_data.get("widgets", [])):
            return
        w = self.layout_data["widgets"][self.sel]
        step = 10 if ev.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
        k = ev.key()
        if k == Qt.Key.Key_Left:
            w["x"] = max(0, w["x"] - step)
        elif k == Qt.Key.Key_Right:
            w["x"] = min(SCREEN_W - w["w"], w["x"] + step)
        elif k == Qt.Key.Key_Up:
            w["y"] = max(0, w["y"] - step)
        elif k == Qt.Key.Key_Down:
            w["y"] = min(SCREEN_H - w["h"], w["y"] + step)
        else:
            return
        self.geometry_changed.emit(self.sel)
        self.update()

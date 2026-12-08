"""Canvas de prévia (320x240 ou 240x320, com zoom): usado pelo editor e pelo simulador.

Edição (como no Studio do ShiftLight): clique seleciona · Shift+clique soma/remove · arrastar no vazio
seleciona por área · arrastar move todos os selecionados · 8 alças redimensionam · encaixe automático nas
bordas/centros (guia rosa) e, com "Encaixar", na grade · componentes da biblioteca podem ser soltos aqui.
"""

from __future__ import annotations

from PIL import Image
from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QSizePolicy, QWidget

from .model import screen_size
from .render import PreviewRenderer, SimValues

SNAP_PX = 4   # px na tela do PC (dividido pelo zoom)
HANDLE = 8    # alças: px na tela do PC
SEL = QColor("#4DA3FF")
DRAG_MIME = "application/x-companion-item"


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
    item_dropped = Signal(str, int, int)  # componente da biblioteca solto em (x, y)

    def __init__(self, values: SimValues, editable: bool = True, scale: float = 2, parent=None):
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
        self.grid = 8            # tamanho da grade (px)
        self.show_grid = editable
        self.snap_grid = True    # "Encaixar": arredonda na grade
        self.snap_edges = True   # encaixa nas bordas/centros dos outros elementos e da tela
        self.no_data = False     # prévia "sem dados"
        self._guides: list[tuple[str, int]] = []
        self._renderer = PreviewRenderer()
        self._drag: tuple | None = None
        self._band: tuple[QPoint, QPoint] | None = None
        self._sw, self._sh = 0, 0
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._resize_to_layout()
        self.setMouseTracking(True)
        self.setAcceptDrops(editable)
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

    def _resize_to_layout(self, force: bool = False) -> None:
        sw, sh = screen_size(self.layout_data)
        if force or (sw, sh) != (self._sw, self._sh):
            self._sw, self._sh = sw, sh
            self.setFixedSize(int(sw * self.scale) + 2, int(sh * self.scale) + 2)

    def set_zoom(self, z: float) -> None:
        self.scale = z
        self._resize_to_layout(force=True)
        self.update()

    def set_layout(self, layout: dict) -> None:
        self.layout_data = layout
        n = len(layout.get("widgets", []))
        if self.sel >= n:
            self.sel = -1
        self.multi = {i for i in self.multi if i < n}
        self._resize_to_layout()
        self.update()

    def snapshot(self) -> Image.Image:
        if self.no_data:
            from .render import SimValues as _SV
            img = self._renderer.render(self.layout_data, _SV(link=getattr(self.values, "link", "bt")), None)
        else:
            img = self._renderer.render(self.layout_data, self.values, self.artwork)
        if self.post_render:
            self.post_render(img)
        return img

    # -- desenho ---------------------------------------------------------------
    def paintEvent(self, _ev) -> None:
        self._resize_to_layout()
        p = QPainter(self)
        sw, sh, s = self._sw, self._sh, self.scale
        W, H = int(sw * s), int(sh * s)
        pm = pil_to_qpixmap(self.snapshot()).scaled(W, H, Qt.AspectRatioMode.IgnoreAspectRatio,
                                                     Qt.TransformationMode.FastTransformation)
        p.drawPixmap(1, 1, pm)
        p.setPen(QPen(QColor("#3a3a3a"), 1))
        p.drawRect(0, 0, W + 1, H + 1)
        if self.editable and self.show_grid and self.grid >= 2:
            p.setPen(QPen(QColor(255, 255, 255, 20), 1))
            for gx in range(self.grid, sw, self.grid):
                p.drawLine(QPointF(1 + gx * s, 1), QPointF(1 + gx * s, H))
            for gy in range(self.grid, sh, self.grid):
                p.drawLine(QPointF(1, 1 + gy * s), QPointF(W, 1 + gy * s))
        widgets = self.layout_data.get("widgets", [])
        sel = set(self.selection())
        if self.show_outlines:
            p.setPen(QPen(QColor(255, 255, 255, 46), 1, Qt.PenStyle.DashLine))
            for i, w in enumerate(widgets):
                if i not in sel and w.get("visible", True):
                    p.drawRect(self._wrect(w))
        p.setPen(QPen(SEL, 1))
        for i in sel:
            p.drawRect(self._wrect(widgets[i]))
        if self.editable and len(sel) > 1:  # caixa do grupo
            p.setPen(QPen(SEL, 1, Qt.PenStyle.DotLine))
            p.drawRect(self._box_rect(sel))
        if self.editable and len(sel) == 1 and not widgets[self.sel].get("lock"):
            p.setPen(QPen(SEL, 1))
            for _name, c in self._handles(widgets[self.sel]):
                r = QRectF(c.x() - HANDLE / 2, c.y() - HANDLE / 2, HANDLE, HANDLE)
                p.fillRect(r, QColor("#FFFFFF"))
                p.drawRect(r)
        if self._guides:
            p.setPen(QPen(QColor("#FF4DD2"), 1, Qt.PenStyle.DashLine))
            for axis, v in self._guides:
                if axis == "x":
                    p.drawLine(QPointF(1 + v * s, 1), QPointF(1 + v * s, H))
                else:
                    p.drawLine(QPointF(1, 1 + v * s), QPointF(W, 1 + v * s))
        if self._band:
            p.setPen(QPen(SEL, 1))
            p.fillRect(self._band_rect_px(), QColor(77, 163, 255, 30))
            p.drawRect(self._band_rect_px())

    def _box_rect(self, idxs) -> QRectF:
        ws = [self.layout_data["widgets"][i] for i in idxs]
        x0, y0 = min(w["x"] for w in ws), min(w["y"] for w in ws)
        x1, y1 = max(w["x"] + w["w"] for w in ws), max(w["y"] + w["h"] for w in ws)
        s = self.scale
        return QRectF(1 + x0 * s - 2, 1 + y0 * s - 2, (x1 - x0) * s + 4, (y1 - y0) * s + 4)

    def _handles(self, w) -> list[tuple[str, QPointF]]:
        r = self._wrect(w)
        x0, y0, x1, y1 = r.left(), r.top(), r.right(), r.bottom()
        xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
        return [("nw", QPointF(x0, y0)), ("n", QPointF(xm, y0)), ("ne", QPointF(x1, y0)), ("e", QPointF(x1, ym)),
                ("se", QPointF(x1, y1)), ("s", QPointF(xm, y1)), ("sw", QPointF(x0, y1)), ("w", QPointF(x0, ym))]

    def _handle_at(self, pos) -> str | None:
        ws = self.layout_data.get("widgets", [])
        if not self.editable or len(self.selection()) != 1 or ws[self.sel].get("lock"):
            return None
        for name, c in self._handles(ws[self.sel]):
            if abs(pos.x() - c.x()) <= HANDLE / 2 + 2 and abs(pos.y() - c.y()) <= HANDLE / 2 + 2:
                return name
        return None

    def _wrect(self, w) -> QRectF:
        s = self.scale
        return QRectF(1 + w["x"] * s, 1 + w["y"] * s, w["w"] * s, w["h"] * s)

    def _band_rect(self) -> tuple[int, int, int, int]:
        a, b = self._band
        return min(a.x(), b.x()), min(a.y(), b.y()), max(a.x(), b.x()), max(a.y(), b.y())

    def _band_rect_px(self) -> QRectF:
        x0, y0, x1, y1 = self._band_rect()
        s = self.scale
        return QRectF(1 + x0 * s, 1 + y0 * s, (x1 - x0) * s, (y1 - y0) * s)

    # -- mouse --------------------------------------------------------------------
    def _to_screen(self, pos) -> QPoint:
        return QPoint(int((pos.x() - 1) / self.scale), int((pos.y() - 1) / self.scale))

    def _hit(self, pt: QPoint) -> int:
        widgets = self.layout_data.get("widgets", [])
        for i in self.selection():  # os selecionados têm prioridade
            w = widgets[i]
            if w["x"] <= pt.x() < w["x"] + w["w"] and w["y"] <= pt.y() < w["y"] + w["h"]:
                return i
        for i in range(len(widgets) - 1, -1, -1):
            w = widgets[i]
            if w.get("lock") or not w.get("visible", True):
                continue
            if w["x"] <= pt.x() < w["x"] + w["w"] and w["y"] <= pt.y() < w["y"] + w["h"]:
                return i
        return -1

    def mousePressEvent(self, ev) -> None:
        if not self.editable or ev.button() != Qt.MouseButton.LeftButton:
            return
        pos = ev.position()
        pt = self._to_screen(pos.toPoint())
        widgets = self.layout_data["widgets"]
        handle = self._handle_at(pos)
        if handle:
            self._drag = ("resize", pt, {self.sel: dict(widgets[self.sel])}, handle)
            self._drag_started = False
            return
        idx = self._hit(pt)
        shift = bool(ev.modifiers() & Qt.KeyboardModifier.ShiftModifier)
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
        origs = {i: dict(widgets[i]) for i in self.selection() if not widgets[i].get("lock")}
        self._drag = ("move", pt, origs, None)
        self._drag_started = False
        self.update()

    _CURSORS = {"nw": Qt.CursorShape.SizeFDiagCursor, "se": Qt.CursorShape.SizeFDiagCursor,
                "ne": Qt.CursorShape.SizeBDiagCursor, "sw": Qt.CursorShape.SizeBDiagCursor,
                "n": Qt.CursorShape.SizeVerCursor, "s": Qt.CursorShape.SizeVerCursor,
                "e": Qt.CursorShape.SizeHorCursor, "w": Qt.CursorShape.SizeHorCursor}

    def mouseMoveEvent(self, ev) -> None:
        pt = self._to_screen(ev.position().toPoint())
        if self._band:
            self._band = (self._band[0], pt)
            self.update()
            return
        if not self._drag:
            h = self._handle_at(ev.position())
            self.setCursor(self._CURSORS.get(h, Qt.CursorShape.ArrowCursor))
            return
        mode, start, origs, handle = self._drag
        dx, dy = pt.x() - start.x(), pt.y() - start.y()
        if (not dx and not dy) or self.sel not in origs:
            return
        if not self._drag_started:
            self._drag_started = True
            self.edit_started.emit()
        widgets = self.layout_data["widgets"]
        free = bool(ev.modifiers() & Qt.KeyboardModifier.AltModifier)  # Alt = sem encaixe
        self._guides = []
        sw, sh = self._sw, self._sh
        o = origs[self.sel]
        if mode == "move":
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
            w = widgets[self.sel]
            x0, y0, x1, y1 = o["x"], o["y"], o["x"] + o["w"], o["y"] + o["h"]
            if "w" in handle:
                x0 = x0 + dx if free else self._snap_edge(x0 + dx, "x")
            if "e" in handle:
                x1 = x1 + dx if free else self._snap_edge(x1 + dx, "x")
            if "n" in handle:
                y0 = y0 + dy if free else self._snap_edge(y0 + dy, "y")
            if "s" in handle:
                y1 = y1 + dy if free else self._snap_edge(y1 + dy, "y")
            x0, y0 = max(0, min(x0, x1 - 4)), max(0, min(y0, y1 - 4))
            x1, y1 = min(sw, max(x1, x0 + 4)), min(sh, max(y1, y0 + 4))
            w.update(x=x0, y=y0, w=x1 - x0, h=y1 - y0)
        self.geometry_changed.emit(self.sel)
        self.update()

    def mouseReleaseEvent(self, ev) -> None:
        if self._band:
            x0, y0, x1, y1 = self._band_rect()
            self._band = None
            if x1 - x0 >= 2 or y1 - y0 >= 2:
                hit = [i for i, w in enumerate(self.layout_data.get("widgets", []))
                       if not w.get("lock") and w.get("visible", True) and w["x"] < x1 and x0 < w["x"] + w["w"] and w["y"] < y1 and y0 < w["y"] + w["h"]]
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
            if i in sel or not o.get("visible", True):
                continue
            a, n = (o["x"], o["w"]) if axis == "x" else (o["y"], o["h"])
            out += [a, a + n // 2, a + n]
        return out

    def _grid(self, v: int) -> int:
        return int(round(v / self.grid) * self.grid) if self.snap_grid and self.grid >= 2 else v

    def _th(self) -> float:
        return max(1.0, SNAP_PX / self.scale * 2)

    def _snap_pos(self, v: int, size: int, axis: str) -> int:
        """Posição de um elemento: encaixa início/centro/fim em bordas próximas; senão na grade."""
        if self.snap_edges:
            best = None
            for t in self._targets(axis):
                for off in (0, size // 2, size):
                    d = t - (v + off)
                    if abs(d) <= self._th() and (best is None or abs(d) < abs(best[0])):
                        best = (d, t)
            if best:
                self._guides.append((axis, best[1]))
                return v + best[0]
        return self._grid(v)

    def _snap_edge(self, v: int, axis: str) -> int:
        if self.snap_edges:
            for t in self._targets(axis):
                if abs(t - v) <= self._th():
                    self._guides.append((axis, t))
                    return t
        return self._grid(v)

    # -- soltar componente da biblioteca --------------------------------------------
    def dragEnterEvent(self, ev) -> None:
        if ev.mimeData().hasFormat(DRAG_MIME):
            ev.acceptProposedAction()

    def dragMoveEvent(self, ev) -> None:
        if ev.mimeData().hasFormat(DRAG_MIME):
            ev.acceptProposedAction()

    def dropEvent(self, ev) -> None:
        if ev.mimeData().hasFormat(DRAG_MIME):
            key = bytes(ev.mimeData().data(DRAG_MIME)).decode()
            pt = self._to_screen(ev.position().toPoint())
            ev.acceptProposedAction()
            self.item_dropped.emit(key, max(0, pt.x()), max(0, pt.y()))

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

"""Galeria de modelos, novos elementos de painel e editor (desfazer, colar)."""

import json
import os

import pytest

from desktop.layout_editor.model import (KEY_GROUPS, KNOWN_KEYS, MAX_LAYOUT_BYTES, MAX_WIDGETS, SCREENS,
                                         WIDGET_TYPES, LayoutError, new_widget, validate_layout)
from desktop.layout_editor.presets import (all_presets, builtin_presets, delete_user_preset, sample_values,
                                           save_user_preset, user_presets)
from desktop.layout_editor.render import PreviewRenderer

BRANDS = ("fueltech", "injepro", "pandoo", "motec", "aim ")


def test_builtin_presets_valid_and_cover_all_screens():
    ps = builtin_presets()
    assert {p.screen for p in ps} >= {"spotify", "hardware", "clock", "telemetry"}
    assert sum(p.screen == "telemetry" for p in ps) >= 5
    for p in ps:
        validate_layout(p.layout)
        assert len(p.layout["widgets"]) <= MAX_WIDGETS
        assert len(json.dumps(p.layout, ensure_ascii=False, separators=(",", ":")).encode()) <= MAX_LAYOUT_BYTES
        text = json.dumps({"n": p.name, "d": p.description, "l": p.layout}, ensure_ascii=False).lower()
        assert not any(b in text for b in BRANDS), p.id  # nomes genéricos, sem marcas


def test_presets_only_use_known_keys():
    import re
    for p in builtin_presets():
        for w in p.layout["widgets"]:
            keys = re.findall(r"\{([^}]+)\}", w.get("text", "")) + ([w["bind"]] if w.get("bind") else [])
            for k in keys:
                assert k in KNOWN_KEYS, (p.id, k)


def test_every_new_widget_type_renders_and_validates():
    r = PreviewRenderer()
    v = sample_values()
    for t in WIDGET_TYPES:
        w = new_widget(t)
        w["id"] = t
        lay = {"v": 1, "screen": "telemetry", "bg": "#000000", "widgets": [w]}
        validate_layout(lay)
        assert r.render(lay, v, now=1.0).size == (320, 240)


def test_tile_alarm_colors():
    r = PreviewRenderer()
    v = sample_values()
    tile = {"id": "t", "type": "tile", "x": 0, "y": 0, "w": 100, "h": 50, "bg": "#141414", "radius": 0,
            "bind": "tel.water_temp", "label": "AGUA", "font": 4}
    lay = {"v": 1, "screen": "telemetry", "bg": "#000000", "widgets": [tile]}
    v.store["tel.water_temp"] = "90"
    assert r.render(lay, v, now=1.0).getpixel((0, 25)) == (0x14, 0x14, 0x14)
    tile["warn"] = 100
    v.store["tel.water_temp"] = "110"
    assert r.render(lay, v, now=1.0).getpixel((0, 25)) == (0xE2, 0x21, 0x34)  # borda vermelha
    tile.pop("warn")
    tile["low"] = 95
    v.store["tel.water_temp"] = "80"
    assert r.render(lay, v, now=1.0).getpixel((0, 25)) == (0xE2, 0x21, 0x34)


def test_shift_lights_progress_and_flash():
    r = PreviewRenderer()
    v = sample_values()
    sh = new_widget("shift")
    sh.update(x=0, y=0, w=300, h=10, n=10, low=50, warn=90)
    lay = {"v": 1, "screen": "telemetry", "bg": "#000000", "widgets": [sh]}

    def lit(rpm, now=1.0):
        v.store["tel.rpm_pct"] = str(rpm)
        img = r.render(lay, v, now=now)
        return [img.getpixel((i * 30 + 5, 5)) != (0x1F, 0x1F, 0x1F) for i in range(10)]

    assert lit(40) == [False] * 10
    assert sum(lit(70)) == 6
    a, b = lit(95, now=1.0), lit(95, now=1.07)  # 8 Hz: troca a cada 62,5 ms
    assert all(a) != all(b)  # pisca no corte


def test_validator_rejects_bad_new_fields():
    base = {"v": 1, "screen": "telemetry", "widgets": []}
    for w in ({"type": "gauge"}, {"type": "shift", "bind": "tel.rpm_pct", "n": 0},
              {"type": "tile"}, {"type": "tile", "bind": "x", "low": True}):
        with pytest.raises(LayoutError):
            validate_layout({**base, "widgets": [w]})


def test_key_catalog_has_groups_and_telemetry():
    assert len(KEY_GROUPS) >= 6
    assert {"tel.oil_press_kpa", "tel.turbo_bar", "tel.tyre_temp_fl_c", "audio.volume", "hw.cpu"} <= set(KNOWN_KEYS)


def test_user_presets_roundtrip(tmp_path):
    lay = builtin_presets()[0].layout
    p = save_user_preset("Meu painel!", lay, "teste", directory=tmp_path)
    p2 = save_user_preset("Meu painel!", lay, directory=tmp_path)
    assert p.path != p2.path
    assert [x.name for x in user_presets(tmp_path)] == ["Meu painel!", "Meu painel!"]
    assert not any(x.builtin for x in user_presets(tmp_path))
    (tmp_path / "lixo.json").write_text("{nada", encoding="utf-8")
    assert len(all_presets(tmp_path)) == len(builtin_presets()) + 2
    delete_user_preset(p)
    assert len(user_presets(tmp_path)) == 1
    with pytest.raises(ValueError):
        delete_user_preset(builtin_presets()[0])


@pytest.fixture
def editor(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from desktop.layout_editor.editor import LayoutEditor
    from desktop.layout_editor.model import load_default_layouts
    from desktop.layout_editor.render import SimValues
    lays = load_default_layouts()
    saved = []
    ed = LayoutEditor(lays, SimValues(), on_save=saved.append, on_send=lambda _l: True,
                      on_reset=lambda s: lays[s], on_device_reset=lambda _s: True)
    ed.saved = saved
    yield ed
    ed.deleteLater()
    app.processEvents()


def test_editor_undo_redo_copy_paste_between_screens(editor):
    ed = editor
    ed._switch("hardware")
    n = len(ed.layout["widgets"])
    ed.canvas.set_selection([0])
    ed._copy()
    ed._switch("clock")
    m = len(ed.layout["widgets"])
    ed._paste()
    assert len(ed.layout["widgets"]) == m + 1
    ed.undo()
    assert len(ed.layout["widgets"]) == m
    ed.redo()
    assert len(ed.layout["widgets"]) == m + 1
    ed._switch("hardware")
    assert len(ed.layout["widgets"]) == n  # histórico é por tela


def test_editor_property_edits_coalesce(editor):
    ed = editor
    ed._switch("hardware")
    ed.canvas.set_selection([0])
    ed._load_props()
    x0 = ed.layout["widgets"][0]["x"]
    for x in (20, 21, 22, 23):
        ed._patch({"x": x}, "x")
    assert ed.layout["widgets"][0]["x"] == 23
    ed.undo()
    assert ed.layout["widgets"][0]["x"] == x0


def test_editor_widget_limit(editor):
    ed = editor
    ed._switch("clock")
    for _ in range(MAX_WIDGETS + 3):
        ed._add("rect")
    assert len(ed.layout["widgets"]) == MAX_WIDGETS
    validate_layout(ed.layout)


def test_editor_save_marks_clean(editor):
    ed = editor
    ed._switch("clock")
    ed._add("pulse")
    assert "não salvo" in ed.msg.text()
    ed._save()
    assert ed.saved[-1]["screen"] == "clock"
    assert "não salvo" not in ed.msg.text()


def test_all_screens_have_presets():
    assert set(SCREENS) - {p.screen for p in builtin_presets()} <= {"ambient"}


# --- painel de customização (estilo ShiftLight) e seleção múltipla -------------------------------
def test_panel_modes_follow_selection(editor):
    ed = editor
    ed._switch("telemetry")
    ed.canvas.set_selection([])
    ed._load_props()
    assert ed.panel._content.findChild(type(ed.panel), None) is None
    titles = [lb.text() for lb in ed.panel.findChildren(__import__("PySide6.QtWidgets").QtWidgets.QLabel)]
    assert "Tela" in titles
    ed.canvas.set_selection([0, 1, 2])
    ed._load_props()
    titles = [lb.text() for lb in ed.panel.findChildren(__import__("PySide6.QtWidgets").QtWidgets.QLabel)]
    assert "3 componentes" in titles


def test_patch_applies_to_multi_selection_and_undoes_in_one_step(editor):
    ed = editor
    ed._switch("telemetry")
    before = json.dumps(ed.layout)
    ed.canvas.set_selection([0, 1])
    ed._patch({"color": "#123456"})
    assert ed.layout["widgets"][0]["color"] == ed.layout["widgets"][1]["color"] == "#123456"
    ed.undo()
    assert ed.layout == json.loads(before)


def test_rules_and_visibility_through_panel_validate(editor):
    from desktop.layout_editor.model import validate_layout
    ed = editor
    ed._switch("telemetry")
    ed._add("value")
    ed._patch({"rules": [{"f": "tel.rpm", "op": ">=", "v": 95, "m": "pct_rpm_shift", "c": "#FF0000", "hz": 4}],
               "vis": [{"f": "tel.rpm", "op": "available"}], "fmt": "laptime", "bind": "tel.lap_time_ms"})
    validate_layout(ed.layout)
    ed._load_props()  # reconstruir o painel com regras não pode falhar


def test_orientation_change_clamps_widgets(editor):
    from desktop.layout_editor.model import screen_size
    ed = editor
    ed._switch("clock")
    ed._patch_layout({"orient": "portrait"})
    sw, sh = screen_size(ed.layout)
    assert (sw, sh) == (240, 320)
    assert all(w["x"] + w["w"] <= sw and w["y"] + w["h"] <= sh for w in ed.layout["widgets"])
    assert ed.canvas.width() == 240 * ed.canvas.scale + 2


def test_align_multi_uses_selection_bounds(editor):
    ed = editor
    ed._switch("telemetry")
    ed._insert({"type": "rect", "x": 10, "y": 10, "w": 20, "h": 20}, {"type": "rect", "x": 50, "y": 60, "w": 30, "h": 20})
    a, b = ed.canvas.selection()
    ed._align("left")
    assert ed.layout["widgets"][a]["x"] == ed.layout["widgets"][b]["x"] == 10
    ed._align("bottom")
    assert ed.layout["widgets"][a]["y"] + 20 == ed.layout["widgets"][b]["y"] + 20 == 80


def test_copy_paste_multiple(editor):
    ed = editor
    ed._switch("telemetry")
    n = len(ed.layout["widgets"])
    ed.canvas.set_selection([0, 1])
    ed._copy()
    ed._paste()
    assert len(ed.layout["widgets"]) == n + 2
    assert ed.canvas.selection() == [n, n + 1]
    ed._remove()
    assert len(ed.layout["widgets"]) == n


# --- biblioteca de componentes e camadas (Studio do ShiftLight) -----------------------------------
def test_library_items_validate_and_use_known_keys():
    from desktop.layout_editor.library import LIBRARY
    from desktop.layout_editor.model import validate_layout
    assert len(LIBRARY) == 27
    for it in LIBRARY:
        items = it.make(10, 10, 320, 240)
        validate_layout({"v": 1, "screen": "telemetry", "widgets": items})
        for w in items:
            keys = [w.get("bind"), w.get("maxk")] + [c["f"] for c in w.get("rules", []) + w.get("vis", [])]
            assert all(k in KNOWN_KEYS for k in keys if k), (it.key, keys)
    flash = [i for i in LIBRARY if i.key == "flash"][0].make(0, 0, 240, 320)[0]
    assert (flash["w"], flash["h"]) == (240, 320)  # tela inteira também em retrato


def test_add_library_item_and_layers_order(editor):
    ed = editor
    ed._switch("telemetry")
    ed._new()
    ed._add_item("speed", 30, 40)  # composto: 2 elementos
    assert len(ed.layout["widgets"]) == 2 and ed.canvas.selection() == [0, 1]
    assert ed.layout["widgets"][0]["x"] == 30 and ed.layout["widgets"][0]["y"] == 40
    # camadas: a de cima primeiro
    assert ed.list.item(0).data(256) == 1
    ed._toggle_at(1, "lock")
    assert ed.layout["widgets"][1]["lock"] is True
    ed._reorder(1, -1)
    assert ed.layout["widgets"][0]["name"] == "km/h"


def test_device_layout_strips_editor_fields():
    from desktop.layout_editor.model import device_layout
    lay = {"v": 1, "screen": "clock", "name": "Meu", "desc": "x",
           "widgets": [{"type": "rect", "x": 0, "y": 0, "w": 5, "h": 5, "name": "Fundo", "lock": True}]}
    d = device_layout(lay)
    assert "name" not in d and "desc" not in d
    assert d["widgets"][0] == {"type": "rect", "x": 0, "y": 0, "w": 5, "h": 5}
    assert lay["widgets"][0]["name"] == "Fundo"  # original intacto


def test_hidden_widgets_are_not_hit(editor):
    from PySide6.QtCore import QPoint
    ed = editor
    ed._switch("telemetry")
    ed._new()
    ed._insert({"type": "rect", "x": 0, "y": 0, "w": 50, "h": 50, "visible": False})
    ed.canvas.set_selection([])
    assert ed.canvas._hit(QPoint(10, 10)) == -1

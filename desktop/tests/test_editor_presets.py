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
    a, b = lit(95, now=1.0), lit(95, now=1.06)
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
    ed.canvas.sel = 0
    ed._load_props()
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
    ed.canvas.sel = 0
    ed._load_props()
    x0 = ed.layout["widgets"][0]["x"]
    for x in (20, 21, 22, 23):
        ed.p_x.setValue(x)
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

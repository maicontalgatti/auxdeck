import subprocess
import sys
import time
from pathlib import Path

from desktop.layout_editor.model import load_default_layouts
from desktop.layout_editor.render import PreviewRenderer, SimValues, expand_template
from desktop.media.base import MediaState
from desktop.media.bridge import media_message

ROOT = Path(__file__).resolve().parents[2]


def test_media_message_does_not_invent_fields():
    st = MediaState(source_app="Spotify.exe", title="Só título", playing=False)
    msg = media_message(st, None)
    assert msg == {"type": "media", "playing": False, "source": "Spotify", "title": "Só título"}
    assert media_message(None, None) == {"type": "media_clear"}


def test_media_message_full():
    st = MediaState(source_app="SpotifyAB.SpotifyMusic_x!Spotify", title="In The End", artist="Linkin Park",
                    album="Hybrid Theory", duration_ms=216_000, position_ms=132_000,
                    position_at=time.monotonic(), playing=True)
    msg = media_message(st, None)
    assert msg["duration_ms"] == 216_000 and 132_000 <= msg["position_ms"] < 133_000
    assert "artwork_id" not in msg


def test_embedded_layouts_in_sync():
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "gen_layouts.py"), "--check"], capture_output=True)
    assert r.returncode == 0, "rode tools/gen_layouts.py"


def test_preview_renders_all_screens_and_states():
    r = PreviewRenderer()
    for link in ("bt", "usb", "off"):
        v = SimValues(link=link)
        v.set_media({"type": "media", "title": "Ação " * 20, "playing": True, "duration_ms": 1000,
                     "position_ms": 5000})
        for lay in load_default_layouts().values():
            img = r.render(lay, v, None)
            assert img.size == (320, 240)
        assert v.num("media.progress") == 1.0       # posição limitada à duração


def test_template_missing_key():
    v = SimValues()
    v.set_prefixed("hw.", {"cpu": 42, "cpu_temp": None})
    assert expand_template("CPU {hw.cpu}% {hw.cpu_temp} °C", v) == "CPU 42% -- °C"


def test_layout_uses_hw():
    from desktop.app.controller import layout_uses_hw
    lays = load_default_layouts()
    assert layout_uses_hw(lays["hardware"])
    assert not layout_uses_hw(lays["spotify"])
    sp = dict(lays["spotify"], widgets=lays["spotify"]["widgets"] + [
        {"id": "pc", "type": "text", "x": 0, "y": 0, "w": 100, "h": 16, "text": "CPU {hw.cpu}%"}])
    assert layout_uses_hw(sp)
    sp["widgets"][-1]["visible"] = False
    assert not layout_uses_hw(sp)


def test_sim_values_set_telemetry_replaces_tel_keys():
    """Prévia "Ao vivo" do editor: recebe a telemetria inteira e não guarda campo velho."""
    from desktop.layout_editor.render import SimValues

    v = SimValues()
    v.set_prefixed("hw.", {"cpu": 10})
    v.set_telemetry({"water_temp": 74, "oil_temp": 91, "gear": "3"})
    assert v.store["tel.water_temp"] == "74" and v.store["tel.oil_temp"] == "91"
    v.set_telemetry({"gear": "4"})
    assert "tel.water_temp" not in v.store and v.store["tel.gear"] == "4"
    v.set_telemetry(None)
    assert not any(k.startswith("tel.") for k in v.store) and v.store["hw.cpu"] == "10"

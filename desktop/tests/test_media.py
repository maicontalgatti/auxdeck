import io
import time

from PIL import Image

from desktop.communication.ports import classify
from desktop.media.artwork import prepare_artwork
from desktop.media.base import MediaState, choose_session, friendly_source
from desktop.media.text import display_text, truncate_utf8


def test_choose_session_prefers_spotify():
    sessions = ["Chrome", "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify", "Microsoft.ZuneMusic"]
    playing = {"Chrome": True}
    assert choose_session(sessions, ["spotify"], False, playing).endswith("!Spotify")
    assert choose_session(["Chrome"], ["spotify"], False, playing) is None
    assert choose_session(["Chrome"], ["spotify"], True, playing) == "Chrome"
    assert choose_session(["Spotify.exe"], ["spotify"], False) == "Spotify.exe"


def test_friendly_source():
    assert friendly_source("SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify") == "Spotify"
    assert friendly_source("Spotify.exe") == "Spotify"
    assert friendly_source("MSEdge") == "Microsoft Edge"


def test_position_extrapolation():
    t0 = time.monotonic()
    st = MediaState(position_ms=10_000, position_at=t0, duration_ms=12_000, playing=True)
    assert st.position_now(t0 + 1.0) == 11_000
    assert st.position_now(t0 + 9.0) == 12_000           # não passa da duração
    assert st.copy(playing=False).position_now(t0 + 5) == 10_000
    assert MediaState().position_now() is None            # sem posição: não inventa


def test_display_text():
    assert display_text("Próxima Estación: Esperanza") == "Próxima Estación: Esperanza"
    assert display_text("Ação – “ótimo”") == "Ação – “ótimo”"
    assert display_text("Beyoncé 🔥 Ⅳ") == "Beyoncé IV"
    assert display_text("東京") == "??"
    assert display_text(None) == ""
    assert display_text("a\tb\n c") == "a b c"
    long = "ç" * 200
    out = display_text(long)
    assert len(out.encode()) <= 120 and out.endswith("...")


def test_truncate_utf8_boundaries():
    for n in range(4, 30):
        s = truncate_utf8("ãéîõü" * 10, n)
        assert len(s.encode()) <= n
        s.encode().decode()


def _png(w, h, mode="RGB"):
    img = Image.new(mode, (w, h), (255, 0, 0, 128) if mode == "RGBA" else (255, 0, 0))
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def test_artwork_baseline_jpeg_and_stable_id():
    a = prepare_artwork(_png(640, 480), (140, 140))
    b = prepare_artwork(_png(640, 480), (140, 140))
    assert a.art_id == b.art_id and a.jpeg[:2] == b"\xff\xd8"
    img = Image.open(io.BytesIO(a.jpeg))
    assert img.size == (140, 140)
    assert not img.info.get("progressive") and not img.info.get("progression")
    assert len(a.jpeg) <= 16 * 1024
    c = prepare_artwork(_png(300, 300, "RGBA"), (120, 120))
    assert c.art_id != a.art_id


def test_port_classification():
    hw_out = "BTHENUM\\{00001101-0000-1000-8000-00805F9B34FB}_LOCALMFG&0002\\7&2F4C1A&0&A0B1C2D3E4F5_C00000000"
    hw_in = "BTHENUM\\{00001101-0000-1000-8000-00805F9B34FB}_LOCALMFG&0000\\7&2F4C1A&0&000000000000_00000004"
    p = classify("COM8", "Link serial", hw_out, None, None)
    assert p.kind == "bluetooth" and p.bt_address == "A0:B1:C2:D3:E4:F5" and p.likely_esp32
    q = classify("COM9", "Link serial", hw_in, None, None)
    assert q.kind == "bluetooth" and not q.likely_esp32
    u = classify("COM5", "Silicon Labs", "USB VID:PID=10C4:EA60", 0x10C4, 0xEA60)
    assert u.kind == "usb" and u.likely_esp32 and "CP210x" in u.description

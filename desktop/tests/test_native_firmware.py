"""Equivalência entre o código C++ do firmware e o Python (compilado com zig c++).

Pulado se zig/ArduinoJson não estiverem disponíveis.
"""

import json
import random
import subprocess
import sys
from pathlib import Path

import pytest

from desktop.communication import protocol as P
from desktop.layout_editor.model import LayoutError, load_default_layouts, validate_layout

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))


@pytest.fixture(scope="module")
def tool():
    try:
        import build_native_tool
        return str(build_native_tool.build())
    except Exception as exc:  # pragma: no cover
        pytest.skip(f"ferramenta nativa indisponível: {exc}")


def run(tool, *args) -> str:
    return subprocess.run([tool, *args], capture_output=True, text=True, encoding="utf-8",
                          check=True).stdout.strip()


def test_encode_matches_python(tool):
    rng = random.Random(3)
    cases = [b"", b"\x00", bytes(range(256)), b"\x01" * 253, b"\x01" * 254, b"\x01" * 255,
             b"\x01" * 507, b"\x01" * 508]
    cases += [bytes(rng.choice([0, 7, rng.randrange(256)]) for _ in range(rng.randrange(0, 1500)))
              for _ in range(25)]
    for p in cases:
        assert run(tool, "encode", "10", p.hex()) == P.encode_frame(0x10, p).hex(), len(p)


def test_decode_matches_python(tool):
    frames = [P.encode_json({"type": "x", "i": i, "s": "ação"}) for i in range(4)]
    bad = bytearray(frames[1])
    bad[2] ^= 1
    stream = b"lixo\x00" + frames[0] + bytes(bad) + frames[2] + b"\x01\x02" + frames[3]
    out = run(tool, "decode", stream.hex()).splitlines()
    py = list(P.FrameDecoder().feed(stream))
    assert [ln.split()[1] for ln in out[:-1] if " " in ln] == [f.payload.hex() for f in py]
    assert out[-1].startswith("crc=")


def test_crc32_matches(tool):
    data = bytes(range(256)) * 7
    assert run(tool, "crc32", data.hex()) == f"{P.crc32(data):08x}"


def test_default_layouts_accepted_by_firmware(tool, tmp_path):
    from desktop.layout_editor.presets import builtin_presets
    every = {**load_default_layouts(), **{p.id: p.layout for p in builtin_presets()}}
    assert len(every) > 15
    for name, lay in every.items():
        f = tmp_path / f"{name}.json"
        f.write_text(json.dumps(lay, ensure_ascii=False), encoding="utf-8")
        assert run(tool, "layout", str(f)).startswith("OK"), name


INVALID = [
    {"v": 2, "screen": "clock", "widgets": []},
    {"v": 1, "screen": "nope", "widgets": []},
    {"v": 1, "screen": "clock", "widgets": [{"type": "text", "x": 300, "y": 0, "w": 40, "h": 10, "text": "a"}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "text", "x": 0, "y": 0, "w": 40, "h": 10}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "magic", "x": 0, "y": 0}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "bar", "x": 0, "y": 0, "w": 9, "h": 9}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "rect", "color": "red"}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "text", "text": "x" * 64}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "rect"}] * 25},
    {"v": 1, "screen": "clock", "widgets": [{"type": "text", "text": "a", "align": "justify"}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "text", "text": "a", "font": 9}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "gauge", "x": 0, "y": 0, "w": 90, "h": 90}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "shift", "x": 0, "y": 0, "w": 90, "h": 9}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "tile", "x": 0, "y": 0, "w": 90, "h": 40}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "shift", "bind": "tel.rpm_pct", "n": 30}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "shift", "bind": "tel.rpm_pct", "n": 0}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "tile", "bind": "tel.rpm", "low": "x"}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "tile", "bind": "tel.rpm", "label": "L" * 24}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "value"}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "rect", "shape": "star"}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "rect", "bw": 21}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "value", "bind": "x", "fmt": "hex"}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "value", "bind": "x", "dec": 7}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "value", "bind": "x", "unit": "u" * 12}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "bar", "bind": "x", "dir": "up"}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "gauge", "bind": "x", "style": "dial"}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "gauge", "bind": "x", "sweep": 0}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "shift", "mode": "turbo"}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "shift", "mode": "auto", "colors": ["red"]}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "shift", "mode": "auto", "colors": ["#FF0000"] * 25}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "rect", "rules": [{"op": ">", "v": 1}]}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "rect", "rules": [{"f": "x", "op": "=>"}]}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "rect", "rules": [{"f": "x", "m": "pct"}]}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "rect", "rules": [{"f": "x", "c": "#12"}]}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "rect", "rules": [{"f": "x", "hz": 31}]}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "rect", "vis": [{"f": "x", "v": "1"}]}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "rect", "vis": {"f": "x"}}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "rect", "rules": [{"f": "x"}] * 33}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "rect", "vis": [{"f": "x"}] * 41}]},
    {"v": 1, "screen": "clock", "orient": "sideways", "widgets": []},
    {"v": 1, "screen": "clock", "orient": "portrait", "widgets": [{"type": "rect", "x": 0, "y": 0, "w": 300, "h": 10}]},
    {"v": 1, "screen": "clock", "widgets": [{"type": "rect", "x": 0, "y": 0, "w": 10, "h": 300}]},
]


VALID_CUSTOM = {"v": 1, "screen": "telemetry", "orient": "portrait", "widgets": [
    {"id": "fl", "type": "rect", "x": 0, "y": 0, "w": 240, "h": 320, "color": "#FF2222", "shape": "rect",
     "vis": [{"f": "tel.rpm", "op": ">=", "v": 100, "m": "pct_rpm_shift"}],
     "rules": [{"f": "tel.rpm", "op": ">=", "v": 100, "m": "pct_rpm_shift", "hz": 6}]},
    {"id": "g", "type": "value", "x": 10, "y": 10, "w": 100, "h": 150, "bind": "tel.gear_num", "fmt": "gear",
     "font": 6, "bw": 2, "bc": "#FFFFFF", "radius": 8,
     "rules": [{"f": "tel.rpm", "op": ">=", "v": 100, "m": "pct_rpm_shift", "c": "#FF2222", "b": "#000000"}]},
    {"id": "b", "type": "bar", "x": 10, "y": 170, "w": 20, "h": 100, "bind": "tel.throttle_pct", "dir": "btt",
     "segs": 10, "gap": 2, "min": 0, "maxk": "tel.rpm_max", "mul": 0.5},
    {"id": "ga", "type": "gauge", "x": 40, "y": 170, "w": 140, "h": 140, "bind": "tel.speed", "style": "needle",
     "a0": 225, "sweep": 270, "thick": 6, "ticks": 11, "nc": "#FF3030", "max": 300},
    {"id": "s", "type": "shift", "x": 0, "y": 300, "w": 240, "h": 20, "mode": "auto", "n": 12, "shape": "circle",
     "dir": "center", "start_pct": 70, "fb_pct": 95, "hz": 8, "colors": ["#22DD44"] * 6 + ["#FF2222"] * 6},
    {"id": "v", "type": "value", "x": 120, "y": 10, "w": 110, "h": 30, "bind": "tel.lap_time_ms",
     "fmt": "laptime", "dec": 3, "unit": " s", "text": "V ", "vis": [{"f": "tel.lap_time_ms", "op": "available"}]},
]}


def test_custom_fields_accepted_by_both(tool, tmp_path):
    validate_layout(VALID_CUSTOM)
    f = tmp_path / "ok.json"
    f.write_text(json.dumps(VALID_CUSTOM), encoding="utf-8")
    assert run(tool, "layout", str(f)) == "OK 6"


def test_format_value_matches_python(tool):
    from desktop.layout_editor.model import VALUE_FORMATS
    from desktop.layout_editor.render import format_value, unavailable_text
    vals = [0, 1, -1, 7, 12.5, -0.25, 59999, 60000, 83456, 3723000, 1.234, -98765, 0.4, 2.6, -3.5]
    for fi, fmt in enumerate(VALUE_FORMATS):
        for dec in range(0, 4):
            out = run(tool, "fmt", str(fi), str(dec), *[repr(float(v)) for v in vals], "nan").splitlines()
            py = [format_value(fmt, float(v), dec) for v in vals] + [unavailable_text(fmt, dec)]
            assert out == py, (fmt, dec)


def test_shift_compute_matches_python(tool, tmp_path):
    from desktop.layout_editor.render import shift_compute
    ws = [{"type": "shift", "x": 0, "y": 0, "w": 100, "h": 10, "mode": m, "n": n, "start_pct": sp, "fb_pct": fb,
           "rpm0": 4000, "rpm1": 7000}
          for m, n, sp, fb in (("auto", 10, 75, 95), ("auto", 7, 50, 90), ("manual", 12, 75, 95))]
    lay = {"v": 1, "screen": "telemetry", "widgets": ws}
    f = tmp_path / "s.json"
    f.write_text(json.dumps(lay), encoding="utf-8")
    cases = [(v, s, m, r) for v in (None, 0, 3000, 5200, 6100, 6999, 7000, 7600, 9000)
             for s, m, r in ((7500, 8000, None), (None, 8000, None), (None, None, None), (None, None, 64),
                             (7000, None, 50), (0, 8000, None))]
    for i, w in enumerate(ws):
        for rpm, sh, mx, rev in cases:
            args = ["-" if x is None else str(x) for x in (rpm, sh, mx, rev)]
            out = run(tool, "shift", str(f), str(i), *args)
            lit, at, ok = shift_compute(w, {"tel.rpm": rpm, "tel.rpm_shift": sh, "tel.rpm_max": mx,
                                            "tel.rev_lights_pct": rev})
            assert out == f"{lit} {int(at)} {int(ok)}", (w["mode"], rpm, sh, mx, rev)


@pytest.mark.parametrize("lay", INVALID)
def test_invalid_layouts_rejected_by_both(tool, tmp_path, lay):
    with pytest.raises(LayoutError):
        validate_layout(lay)
    f = tmp_path / "bad.json"
    f.write_text(json.dumps(lay), encoding="utf-8")
    assert run(tool, "layout", str(f)).startswith("ERR")


def test_template(tool):
    # argv no Windows usa a página de código ANSI: o teste fica em ASCII
    assert run(tool, "template", "CPU {hw.cpu}% / {hw.none}", "hw.cpu=42") == "CPU 42% / --"


def test_utf8_truncation_never_splits_chars(tool):
    s = "Ação é ótima".encode("utf-8")
    for cap in range(1, len(s) + 2):
        out = bytes.fromhex(run(tool, "utf8copy", str(cap), s.hex()))
        out.decode("utf-8")  # não pode falhar
        assert len(out) < cap or cap > len(s)

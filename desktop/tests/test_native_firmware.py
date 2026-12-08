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
]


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

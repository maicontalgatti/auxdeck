"""Diagnóstico de jogos: gravação anonimizada, reprodução offline e regressão com gravações reais."""
import json
import zipfile
from pathlib import Path

import pytest

from desktop.games import diagnostics
from desktop.games.adapters import ets2, lmu, procs
from desktop.games.adapters.winshm import BufferReader
from desktop.tests.test_game_adapters import _lmu_buffer, _scs_buffer

DATA = Path(__file__).parent / "data" / "games"


@pytest.fixture
def running(monkeypatch):
    monkeypatch.setattr(procs, "running_process_names",
                        lambda max_age=2.0: {"le mans ultimate.exe", "eurotrucks2.exe"})


def _fake_adapters():
    o = _lmu_buffer()
    o.scoring.vehScoringInfo[1].mDriverName = b"Fulano de Tal"
    o.scoring.vehScoringInfo[1].mSteamID = 76561198000000000
    o.scoring.scoringInfo.mPlayerName = b"Fulano"
    a = lmu.LMUAdapter()
    a._shm = BufferReader(bytes(o), len(bytes(o)))
    e = ets2.ETS2Adapter()
    buf = _scs_buffer()
    off = ets2.ScsTelemetry.config_s.offset + ets2.ConfigS.truckLicensePlate.offset
    buf[off:off + 7] = b"ABC1D23"
    e._shm = BufferReader(bytes(buf), len(buf))
    return [a, e]


def test_record_and_replay_roundtrip(tmp_path, running):
    path = diagnostics.record(seconds=1, fps=3, out_dir=tmp_path, adapters=_fake_adapters(), sleep=lambda _s: None)
    manifest, frames, raw = diagnostics.load_zip(path)
    assert manifest["recorded_adapters"] == ["lmu", "ets2"] and manifest["samples"] == 6
    assert {f["adapter"] for f in frames} == {"lmu", "ets2"}
    assert all(f["values"] and not f.get("error") for f in frames)
    lmu_frame = next(f for f in frames if f["adapter"] == "lmu")
    assert lmu_frame["values"]["rpm"] == 7200 and lmu_frame["display"]["pos"] == "P2/3"
    # anonimização: nada de nome, Steam ID ou placa no arquivo
    blob = b"".join(b for regions in raw.values() for b in regions.values())
    assert b"Fulano" not in blob and b"ABC1D23" not in blob
    assert (76561198000000000).to_bytes(8, "little") not in blob
    # reprodução com o código atual dá o mesmo resultado
    for r in diagnostics.replay_zip(path):
        assert r["now"]["values"] == r["recorded"]["values"]


def test_record_without_any_game_still_writes_status(tmp_path, monkeypatch):
    monkeypatch.setattr(procs, "running_process_names", lambda max_age=2.0: set())
    a = lmu.LMUAdapter()
    a._shm.open = lambda: False
    path = diagnostics.record(seconds=0.5, fps=2, out_dir=tmp_path, adapters=[a], sleep=lambda _s: None)
    with zipfile.ZipFile(path) as z:
        m = json.loads(z.read("manifest.json"))
    assert m["recorded_adapters"] == [] and m["adapters"][0]["id"] == "lmu"
    assert m["adapters"][0]["process_running"] is False


def test_cli_prints_replay(tmp_path, running, capsys):
    path = diagnostics.record(seconds=0.5, fps=2, out_dir=tmp_path, adapters=_fake_adapters(), sleep=lambda _s: None)
    assert diagnostics._main([str(path)]) == 0
    out = capsys.readouterr().out
    assert "lmu #000 gear=4" in out and "ets2 #000" in out and "MUDOU" not in out


PLAUSIBLE = {"rpm": (0, 25000), "rpm_max": (500, 25000), "speed_kmh": (0, 500), "fuel_l": (0, 2000),
             "water_temp_c": (-40, 200), "oil_temp_c": (-40, 250), "tyre_temp_fl_c": (-40, 300),
             "brake_temp_fl_c": (-40, 1500), "tyre_press_fl_kpa": (0, 1000), "gear": (-5, 20)}


@pytest.mark.parametrize("path", sorted(DATA.glob("*.zip")), ids=lambda p: p.name)
def test_recorded_game_sessions_still_parse(path):
    """Gravações reais (data/games/*.zip): o código atual lê tudo, sem erro, com valores plausíveis."""
    for r in diagnostics.replay_zip(path):
        if r["recorded"].get("values") is None and r["now"] is None:
            continue
        values = (r["now"] or {}).get("values") or {}
        for key, (lo, hi) in PLAUSIBLE.items():
            if key in values:
                assert lo <= values[key] <= hi, (path.name, r["adapter"], r["i"], key, values[key])


def test_ac_and_ams2_snapshots_are_anonymized_and_replayable(monkeypatch):
    import ctypes as C

    from desktop.games.adapters import ams2, kunos
    from desktop.tests.test_game_adapters import _pc2
    monkeypatch.setattr(procs, "running_process_names", lambda max_age=2.0: {"acs.exe", "ams2avx.exe"})
    s = _pc2(flag=0)
    C.memmove(s.mParticipantData[0].mName, b"Fulano", 6)
    a = ams2.AMS2Adapter()
    a._shm = BufferReader(bytes(s), C.sizeof(s))
    snap = a.snapshot()
    assert b"Fulano" not in snap["pcars2"]
    assert diagnostics.replay_one("ams2", snap).values["position"] == 4

    ph, gr, st = kunos.ACPhysics(), kunos.ACGraphics(), kunos.StaticHead()
    ph.packetId, ph.rpms = 3, 5000
    for i, ch in enumerate("Fulano"):
        st.playerName[i] = ord(ch)
    k = kunos.AssettoCorsaAdapter()
    k._ph = BufferReader(bytes(ph), C.sizeof(ph))
    k._gr = BufferReader(bytes(gr), C.sizeof(gr))
    k._st = BufferReader(bytes(st) + bytes(2048 - C.sizeof(st)), 2048)
    snap = k.snapshot()
    assert "Fulano".encode("utf-16-le") not in snap["static"]
    assert diagnostics.replay_one("ac", snap).values["rpm"] == 5000

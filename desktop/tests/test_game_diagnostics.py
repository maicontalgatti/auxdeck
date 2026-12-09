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


def test_ets2_real_recording():
    """ETS2 de verdade (2026-12-09): 5 s pausado e 10 s andando, câmbio automático de 1ª a 7ª."""
    rows = diagnostics.replay_zip(DATA / "AuxDeck-diagnostico-jogo-20261209-190423-ets2.zip")
    now = [r["now"] for r in rows]
    assert len(now) == 60 and all(n and n["values"] for n in now)
    paused, driving = now[:20], now[20:]
    assert all(n["values"]["session_state"] == 3 and n["display"]["gear"] == "R" for n in paused)
    assert all(n["values"]["session_state"] == 2 for n in driving)
    assert [n["display"]["gear"] for n in driving][::6] == ["1", "1", "4", "6", "6", "7", "7"]
    last = now[-1]
    assert last["values"]["speed_kmh"] == pytest.approx(30.355, abs=0.01)
    assert last["values"]["oil_press_kpa"] == pytest.approx(446.7, abs=0.1)
    assert last["values"]["speed_limit_kmh"] == pytest.approx(70, abs=0.5)
    assert last["values"]["fuel_range_km"] > 0 and last["values"]["cruise_control"] == 0
    assert last["strings"] == {"car_name": "Iveco Stralis", "track_name": "Paris",
                               "game_name": "Euro Truck Simulator 2", "cargo_name": "Rolos de grama"}


def test_ac_real_recording(monkeypatch):
    """AC de verdade (2026-12-09): Supra de mod na Shuto, 2ª a 4ª, até 144 km/h, mod sem freio simulado."""
    from desktop.games.adapters import kunos
    monkeypatch.setattr(kunos, "_ac_dir", lambda: None)   # sem a pasta do jogo: fica o nome da pasta
    kunos.ac_ui_name.cache_clear()
    rows = diagnostics.replay_zip(DATA / "AuxDeck-diagnostico-jogo-20261209-191831-ac.zip")
    kunos.ac_ui_name.cache_clear()
    now = [r["now"] for r in rows]
    assert len(now) == 60 and all(n and n["values"]["session_state"] == 2 for n in now)
    assert max(n["values"]["speed_kmh"] for n in now) == pytest.approx(144.2, abs=0.1)
    assert {n["display"]["gear"] for n in now} == {"N", "2", "3", "4"}
    assert all("brake_temp_fl_c" not in n["values"] for n in now)          # 21 °C = ar: indisponível
    assert all(25 <= n["values"]["tyre_temp_fl_c"] <= 27 for n in now)
    assert now[0]["strings"]["car_name"] == "tgn_x_prvvy_toyota_supra_gr"


def _replay(name, monkeypatch):
    from desktop.games.adapters import kunos
    monkeypatch.setattr(kunos, "_ac_dir", lambda: None)
    kunos.ac_ui_name.cache_clear()
    try:
        return [(r["i"], r["now"]) for r in diagnostics.replay_zip(DATA / name)]
    finally:
        kunos.ac_ui_name.cache_clear()


def test_lmu_live_capture(monkeypatch):
    """LMU ao vivo pela rede (2026-12-09): Aston Martin em Monza, do menu à volta de formação."""
    rows = _replay("remoto-20261209-lmu-monza.zip", monkeypatch)
    menu = [n for i, n in rows if n["values"]["session_state"] == 1]
    track = [n for i, n in rows if n["values"]["session_state"] == 2]
    assert menu and track
    first = dict(rows)[0]["values"]                                    # menu, motor nunca ligado: 0,0 °C
    assert "water_temp_c" not in first and "oil_temp_c" not in first
    assert dict(rows)[26]["values"]["water_temp_c"] == pytest.approx(55.3, abs=0.1)   # desligado, mas quente
    assert all("delta_ms" not in n["values"] for _i, n in rows)        # ainda sem volta válida
    assert max(n["values"]["speed_kmh"] for n in track) > 200
    assert max(n["values"]["brake_temp_fl_c"] for n in track) > 300
    assert {n["strings"]["car_name"] for _i, n in rows} == {"Aston Martin THOR Team 2026 #007"}


def test_ac_live_captures(monkeypatch):
    """AC ao vivo (2026-12-09): mod 400Z e BMW M3 E92 original em Interlagos; nenhum dos dois simula freio."""
    mod = _replay("remoto-20261209-ac-mod-interlagos.zip", monkeypatch)
    assert sum(1 for _i, n in mod if n["values"] is None) == 9  # memória zerada no menu: sem dados, não "R"
    live = [n for _i, n in mod if n["values"]]
    assert all(n["display"]["gear"] != "R" or n["values"]["speed_kmh"] < 30 for n in live)
    assert live[-1]["display"]["last_lap"] == "2:08.427" and live[-1]["display"]["best_lap"] == "2:08.427"
    bmw = [n for _i, n in _replay("remoto-20261209-ac-bmw-interlagos.zip", monkeypatch) if n["values"]]
    assert bmw and all("brake_temp_fl_c" not in n["values"] for n in bmw + live)   # = temperatura do ar
    assert max(n["values"]["speed_kmh"] for n in bmw) > 150
    assert bmw[0]["strings"]["car_name"] == "bmw_m3_e92"   # sem a pasta do jogo neste PC: nome da pasta


def test_log_paths_are_anonymized():
    line = r"gravado: C:\Users\Fulano\Desktop\x.zip; D:\SteamLibrary\steamapps\common\Euro Truck Simulator 2"
    out = diagnostics.anonymize_log(line)
    assert "Fulano" not in out and r"C:\Users\<usuário>\Desktop\x.zip" in out
    assert r"D:\SteamLibrary\steamapps\common\Euro Truck Simulator 2" in out
    for name in sorted(DATA.glob("*.zip")):
        with zipfile.ZipFile(name) as z:
            log_txt = z.read("log.txt").decode("utf-8")
        assert diagnostics.anonymize_log(log_txt) == log_txt, name.name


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

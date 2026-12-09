"""Adaptadores dos jogos com buffers sintéticos (layout binário + conversões), detecção na Steam e plugin SCS."""
import ctypes as C
import time
from pathlib import Path

import pytest

from desktop.app import syscheck
from desktop.games import installed
from desktop.games.adapters import ams2, ets2, kunos, lmu, procs
from desktop.games.adapters.registry import EXPANSION, all_adapters, compatibility_matrix
from desktop.games.service import GameService, frame_to_values


class FakeShm:
    """Substitui SharedMemoryReader: serve bytes de um buffer como se fosse o mapeamento do jogo."""

    def __init__(self, data: bytes | bytearray, size: int | None = None):
        self.data = bytearray(data)
        self.size = size or len(data)

    def open(self) -> bool:
        return True

    def read(self, offset: int = 0, size: int | None = None):
        n = self.size if size is None else size
        if offset + n > len(self.data):
            return None
        return bytes(self.data[offset:offset + n])

    def close(self) -> None:
        pass


@pytest.fixture
def game_running(monkeypatch):
    monkeypatch.setattr(procs, "running_process_names", lambda max_age=2.0: {
        "acs.exe", "ams2avx.exe", "le mans ultimate.exe", "eurotrucks2.exe"})


def test_registry_has_the_four_games():
    ids = {a.info.id for a in all_adapters()}
    assert {"ac", "ams2", "lmu", "ets2"} <= ids
    assert not {"lmu", "ets2", "ats"} & {e["id"] for e in EXPANSION}
    rows = {r["id"]: r for r in compatibility_matrix()}
    assert all(rows[g]["implemented"] for g in ("ac", "ams2", "lmu", "ets2"))


# --- Le Mans Ultimate ------------------------------------------------------------------------
def _lmu_buffer(player_slot=1, player_id=7) -> lmu.ObjectOut:
    o = lmu.ObjectOut()
    si = o.scoring.scoringInfo
    si.mTrackName = b"Le Mans"
    si.mSession = 10          # corrida
    si.mNumVehicles = 3
    si.mInRealtime = True
    si.mGamePhase = 5
    si.mMaxLaps = 2147483647  # corrida por tempo
    si.mSessionTimeRemaining = 3600.0
    si.mAmbientTemp, si.mTrackTemp = 21.5, 33.0
    for i in range(3):
        v = o.scoring.vehScoringInfo[i]
        v.mID = 10 + i
        v.mPlace = i + 1
    pv = o.scoring.vehScoringInfo[player_slot]
    pv.mID, pv.mIsPlayer, pv.mTotalLaps = player_id, True, 4
    pv.mBestLapTime, pv.mLastLapTime = 210.5, 212.25
    o.telemetry.activeVehicles = 3
    for i in range(3):
        o.telemetry.telemInfo[i].mID = 20 + i
    t = o.telemetry.telemInfo[2]        # telemetria do jogador em OUTRO índice: casa pelo mID
    t.mID = player_id
    t.mElapsedTime, t.mLapStartET = 1000.0, 950.0
    t.mGear, t.mEngineRPM, t.mEngineMaxRPM, t.mMaxGears = 4, 7200.0, 8500.0, 6
    t.mLocalVel.x, t.mLocalVel.y, t.mLocalVel.z = 3.0, 0.0, -40.0
    t.mUnfilteredThrottle, t.mUnfilteredBrake = 0.75, 0.0
    t.mFuel, t.mFuelCapacity = 55.5, 90.0
    t.mEngineWaterTemp, t.mEngineOilTemp = 85.0, 101.0
    t.mTC, t.mABS, t.mMotorMap, t.mSpeedLimiterActive = 3, 2, 1, True
    t.mRearBrakeBias = 0.46
    t.mDeltaBest = -0.321
    t.mCurrentSector = 0x80000001  # setor 2, no pit lane
    t.mVehicleName = b"Porsche 963"
    t.mTrackName = b"Circuit de la Sarthe"
    for i, w in enumerate(t.mWheels):
        w.mTemperature[0] = w.mTemperature[1] = w.mTemperature[2] = 273.15 + 90 + i
        w.mBrakeTemp = 273.15 + 400
        w.mPressure = 170.0
        w.mWear = 0.8
    return o


def _lmu_adapter(o: lmu.ObjectOut) -> lmu.LMUAdapter:
    a = lmu.LMUAdapter()
    a._shm = FakeShm(bytes(o))
    return a


def test_lmu_reads_player_by_id_and_converts_units(game_running):
    f = _lmu_adapter(_lmu_buffer()).read()
    v = f.values
    assert v["rpm"] == 7200 and v["rpm_max"] == 8500 and v["gear"] == 4 and v["gear_count"] == 6
    assert v["speed_kmh"] == pytest.approx((3 ** 2 + 40 ** 2) ** 0.5 * 3.6)
    assert v["tyre_temp_fl_c"] == pytest.approx(90) and v["tyre_temp_rr_c"] == pytest.approx(93)
    assert v["brake_temp_fl_c"] == pytest.approx(400)          # Kelvin -> °C
    assert v["tyre_wear_fl_pct"] == pytest.approx(20)          # mWear = fração restante
    assert v["tyre_press_fl_kpa"] == 170
    assert v["brake_bias_pct"] == pytest.approx(54)
    assert v["lap_time_ms"] == pytest.approx(50000) and v["delta_ms"] == pytest.approx(-321)
    assert v["position"] == 2 and v["lap"] == 5 and v["cars_count"] == 3
    assert v["best_lap_ms"] == pytest.approx(210500) and v["sector"] == 2
    assert "laps_total" not in v                               # corrida por tempo
    assert v["session_type"] == 3 and v["session_state"] == 2 and v["pit_limiter"] == 1
    assert f.strings == {"car_name": "Porsche 963", "track_name": "Circuit de la Sarthe",
                         "game_name": "Le Mans Ultimate"}
    out = frame_to_values(f)
    assert out["pos"] == "P2/3" and out["gear"] == "4" and out["delta"] == "-0.321"


def test_lmu_paused_keeps_game_alive(game_running):
    a = _lmu_adapter(_lmu_buffer())
    assert a.read() is not None
    assert a.read() is None                 # mesmo instante: nada novo
    a._held_t -= 1.0
    held = a.read()                         # mas o jogo segue aberto: repete o último quadro
    assert held is not None and held.values["rpm"] == 7200


def test_lmu_menu_and_no_best_lap_from_real_capture(game_running):
    o = _lmu_buffer()
    pv = o.scoring.vehScoringInfo[1]
    pv.mBestLapTime = -1.0                                  # ainda sem volta válida
    t = o.telemetry.telemInfo[2]
    t.mDeltaBest, t.mEngineWaterTemp, t.mEngineOilTemp = 0.0, 0.0, 0.0   # motor ainda não simulado
    t.mVehicleName = b"Aston Martin THOR Team 2026 #007:LM"
    f = _lmu_adapter(o).read()
    assert "delta_ms" not in f.values and "delta" not in frame_to_values(f)
    assert "water_temp_c" not in f.values and "oil_temp_c" not in f.values
    assert f.strings["car_name"] == "Aston Martin THOR Team 2026 #007"


def test_lmu_without_player_scoring_falls_back_to_player_index(game_running):
    o = _lmu_buffer()
    o.scoring.vehScoringInfo[1].mIsPlayer = False
    o.telemetry.playerHasVehicle, o.telemetry.playerVehicleIdx = True, 2
    f = _lmu_adapter(o).read()
    assert f.values["rpm"] == 7200 and "position" not in f.values


# --- Euro Truck Simulator 2 (plugin SCS) -------------------------------------------------------
def _scs_buffer(**kw) -> bytearray:
    s = ets2.ScsTelemetry()
    s.sdkActive = True
    s.time = kw.get("time", 123456)
    s.paused = kw.get("paused", False)
    s.scs_values.telemetry_plugin_revision = kw.get("rev", 12)
    s.scs_values.game = 1
    s.config_ui.gears = 12
    s.truck_i.gearDashboard = kw.get("gear", 7)
    s.config_f.fuelCapacity, s.config_f.engineRpmMax = 800.0, 2500.0
    s.truck_f.speed = kw.get("speed", 22.0)
    s.truck_f.engineRpm = 1450.0
    s.truck_f.gameThrottle, s.truck_f.gameBrake = 0.5, 0.1
    s.truck_f.fuel = 412.3
    s.truck_f.waterTemperature, s.truck_f.oilTemperature, s.truck_f.oilPressure = 82.0, 95.0, 60.0
    s.truck_b.parkBrake = kw.get("park", False)
    s.config_s.truckBrand = b"Scania"
    s.config_s.truckName = b"Scania S"
    s.config_s.cityDst = b"Berlin"
    return bytearray(bytes(s)) + bytearray(32 * 1024 - C.sizeof(s))  # o mapeamento real tem 32 KB


def test_scs_layout_matches_header_zones():
    assert ets2.ScsTelemetry.config_s.offset == 2300
    assert ets2.ScsTelemetry.truck_f.offset == ets2.ScsTelemetry.common_f.offset + 4 + C.sizeof(ets2.ConfigF)
    assert ets2.ScsTelemetry.truck_b.offset == 1500 + C.sizeof(ets2.ConfigB)


def test_ets2_maps_truck(game_running):
    a = ets2.ETS2Adapter()
    a._shm = FakeShm(_scs_buffer(speed=-5.0, gear=-1, park=True), C.sizeof(ets2.ScsTelemetry))
    assert a.probe()
    f = a.read()
    v = f.values
    assert v["speed_kmh"] == pytest.approx(18.0) and v["gear"] == -1 and v["gear_count"] == 12
    assert v["rpm"] == 1450 and v["rpm_max"] == 2500 and v["handbrake_pct"] == 100
    assert v["fuel_l"] == pytest.approx(412.3) and v["fuel_capacity_l"] == 800
    assert v["oil_press_kpa"] == pytest.approx(60 * 6.894757, rel=1e-4)
    assert f.strings == {"car_name": "Scania S", "track_name": "Berlin", "game_name": "Euro Truck Simulator 2"}
    assert frame_to_values(f)["gear"] == "R"


def test_ets2_wrong_plugin_revision_is_not_used(game_running):
    a = ets2.ETS2Adapter()
    a._shm = FakeShm(_scs_buffer(rev=11), C.sizeof(ets2.ScsTelemetry))
    assert not a.probe() and a.read() is None
    assert "revisão 11" in a.waiting_hint()


def test_ets2_truck_extras(game_running):
    buf = ets2.ScsTelemetry.from_buffer_copy(bytes(_scs_buffer()[:C.sizeof(ets2.ScsTelemetry)]))
    buf.truck_f.speedLimit, buf.truck_f.fuelRange = 80 / 3.6, 1234.0
    buf.truck_b.cruiseControl, buf.truck_f.cruiseControlSpeed = True, 85 / 3.6
    buf.config_s.cargo = b"Rolos de grama"
    f = ets2.parse_scs(bytes(buf))
    v = f.values
    assert v["speed_limit_kmh"] == pytest.approx(80) and v["fuel_range_km"] == 1234
    assert v["cruise_control"] == 1 and v["cruise_speed_kmh"] == pytest.approx(85)
    out = frame_to_values(f)
    assert out["speed_limit"] == 80 and out["cruise_speed"] == 85 and out["cargo"] == "Rolos de grama"
    # sem limite sinalizado e sem piloto automático: campos ausentes (o display mostra --)
    v = ets2.parse_scs(bytes(_scs_buffer()[:C.sizeof(ets2.ScsTelemetry)])).values
    assert "speed_limit_kmh" not in v and "cruise_speed_kmh" not in v and v["cruise_control"] == 0


def test_ets2_hint_while_game_loads(game_running, monkeypatch):
    a = ets2.ETS2Adapter()
    a._shm.open = lambda: False             # o plugin ainda não criou a memória
    monkeypatch.setattr(a, "plugin_installed", lambda: True)
    assert "aguardando o jogo carregar" in a.waiting_hint()
    monkeypatch.setattr(a, "plugin_installed", lambda: False)
    assert "instale o plugin" in a.waiting_hint()


def test_pause_and_resume_go_to_log_only(game_running, caplog):
    a = ets2.ETS2Adapter()
    a._shm = FakeShm(_scs_buffer(time=1))
    with caplog.at_level("INFO", logger="desktop.games.adapters.base"):
        assert a.read() is not None
        a._held_t -= 1.0                    # 1 s sem dados novos: jogo pausado
        held = a.read()
        assert held is not None and held.values["speed_kmh"] == pytest.approx(22 * 3.6)
        a._held_t -= 1.0
        a.read()                            # segue pausado: não repete a linha
        a._shm = FakeShm(_scs_buffer(time=2))
        assert a.read() is not None         # voltou
    msgs = [r.getMessage() for r in caplog.records]
    assert msgs == ["Euro Truck Simulator 2: jogo pausado ou no menu (mantendo o último quadro)",
                    "Euro Truck Simulator 2: jogo retomado"]


# --- Automobilista 2 -------------------------------------------------------------------------
def _pc2(**kw) -> ams2.PCars2:
    s = ams2.PCars2()
    s.mGameState, s.mSessionState = 2, 5
    s.mSequenceNumber = kw.get("seq", 10)
    s.mRpm, s.mMaxRPM, s.mGear, s.mSpeed = 6000.0, 7500.0, 3, 50.0
    s.mFuelLevel, s.mFuelCapacity = 0.5, 100.0
    s.mHighestFlagColour = kw.get("flag", 9)
    s.mViewedParticipantIndex = 0
    s.mParticipantData[0].mRacePosition = 4
    C.memmove(s.mCarName, b"Formula Ultimate", 16)
    return s


def test_ams2_flags_fuel_and_sequence(game_running):
    a = ams2.AMS2Adapter()
    a._shm = FakeShm(bytes(_pc2()))
    f = a.read()
    assert f.values["flag"] == 8                # preta com círculo laranja = laranja
    assert f.values["fuel_l"] == 50 and f.values["speed_kmh"] == 180 and f.values["position"] == 4
    a2 = ams2.AMS2Adapter()
    a2._shm = FakeShm(bytes(_pc2(seq=11)))     # jogo escrevendo: não usa a cópia
    assert a2.read() is None


def test_ams2_engine_and_tyre_pressure_units(game_running):
    """Valores de uma captura real (Stock Car, Interlagos): mAirPressure já vem em kPa."""
    s = _pc2()
    s.mAirPressure[:] = [178.4, 179.8, 177.7, 178.5]
    s.mWaterTempCelsius, s.mOilTempCelsius, s.mOilPressureKPa = 74.0, 91.1, 314.6
    a = ams2.AMS2Adapter()
    a._shm = FakeShm(bytes(s))
    v = a.read().values
    assert v["tyre_press_fl_kpa"] == pytest.approx(178.4, abs=0.01)
    assert v["water_temp_c"] == 74 and v["oil_temp_c"] == pytest.approx(91.1)
    assert v["oil_press_kpa"] == pytest.approx(314.6, abs=0.01)
    out = frame_to_values(ams2.parse_ams2(bytes(s)))
    assert out["water_temp"] == 74 and out["oil_temp"] == 91


# --- Assetto Corsa ---------------------------------------------------------------------------
def test_ac_parse_and_pause_hold(game_running):
    ph, gr, st = kunos.ACPhysics(), kunos.ACGraphics(), kunos.StaticHead()
    ph.packetId, ph.rpms, ph.gear, ph.speedKmh, ph.fuel = 5, 7000, 3, 150.0, 30.0  # gear 3 = 2ª
    ph.wheelsPressure[0] = 27.5
    gr.status, gr.session, gr.position, gr.completedLaps, gr.flag = 2, 2, 3, 1, 1
    gr.iBestTime, gr.iLastTime, gr.iCurrentTime = 95000, 96000, 1234
    st.maxRpm, st.maxFuel = 8000, 60.0
    for i, ch in enumerate("ks_porsche"):
        st.carModel[i] = ord(ch)
    a = kunos.AssettoCorsaAdapter()
    a._ph = FakeShm(bytes(ph) + bytes(4096 - C.sizeof(ph)), C.sizeof(ph))
    a._gr = FakeShm(bytes(gr) + bytes(4096 - C.sizeof(gr)), C.sizeof(gr))
    a._st = FakeShm(bytes(st) + bytes(4096 - C.sizeof(st)), 2048)
    f = a.read()
    v = f.values
    assert v["gear"] == 2 and v["rpm"] == 7000 and v["session_type"] == 3 and v["flag"] == 3
    assert v["position"] == 3 and v["lap"] == 2 and v["best_lap_ms"] == 95000 and v["rpm_max"] == 8000
    assert v["tyre_press_fl_kpa"] == pytest.approx(27.5 * 6.894757, rel=1e-4)
    assert f.strings["car_name"] == "ks_porsche"
    assert "water_temp_c" not in v and "oil_temp_c" not in v  # o AC não publica
    assert a.read() is None                     # pausado: packetId parado
    a._held_t -= 1.0
    assert a.read() is not None                 # ...mas o jogo não "fecha" no painel


def test_shift_point_estimated_when_game_gives_only_rpm_max():
    from desktop.games.model import Frame
    from desktop.layout_editor.render import SimValues, cond_true
    f = Frame()
    f.set("rpm", 7300)
    f.set("rpm_max", 7550)                       # AC: só o máximo
    out = frame_to_values(f)
    assert out["rpm_shift"] == 7172 and out["shift"] == 1
    # a regra da biblioteca ("marcha vermelha em 100% do RPM de troca") agora dispara
    sv = SimValues()
    sv.set_prefixed("tel.", out)
    assert cond_true({"f": "tel.rpm", "op": ">=", "v": 100, "m": "pct_rpm_shift"}, sv)
    f.set("rpm", 6000)
    assert frame_to_values(f)["shift"] == 0
    f.set("rpm_shift", 7000)                     # iRacing: o do jogo vale
    assert frame_to_values(f)["rpm_shift"] == 7000
    g = Frame()
    g.set("rpm", 9000)
    g.set("rpm_max", 12000)
    g.set("rev_lights_pct", 40)                  # luzes de giro do jogo: sem estimativa
    assert "rpm_shift" not in frame_to_values(g)


def test_ac_physics_never_ran_is_no_data(game_running):
    ph, gr, st = kunos.ACPhysics(), kunos.ACGraphics(), kunos.StaticHead()   # tudo zerado: menu inicial
    a = kunos.AssettoCorsaAdapter()
    a._ph = FakeShm(bytes(ph) + bytes(4096 - C.sizeof(ph)), C.sizeof(ph))
    a._gr = FakeShm(bytes(gr) + bytes(4096 - C.sizeof(gr)), C.sizeof(gr))
    a._st = FakeShm(bytes(st) + bytes(4096 - C.sizeof(st)), 2048)
    assert a.read() is None                     # e não um carro parado de ré


def test_ac_brakes_at_air_temperature_are_unavailable():
    ph, gr, st = kunos.ACPhysics(), kunos.ACGraphics(), kunos.StaticHead()
    ph.airTemp = 21.0
    ph.brakeTemp[:] = [21.0] * 4                     # mod sem freio simulado
    assert "brake_temp_fl_c" not in kunos.parse_ac(bytes(ph), bytes(gr), bytes(st)).values
    ph.brakeTemp[:] = [180.0, 175.0, 90.0, 92.0]     # freio simulado
    assert kunos.parse_ac(bytes(ph), bytes(gr), bytes(st)).values["brake_temp_fl_c"] == 180


def test_ac_display_names_from_game_folder(tmp_path, monkeypatch):
    car = tmp_path / "content" / "cars" / "tgn_supra" / "ui"
    car.mkdir(parents=True)
    (car / "ui_car.json").write_bytes('﻿{"name": "Toyota Supra GR", "description": "linha 1\nlinha 2"}'
                                      .encode("utf-8"))
    track = tmp_path / "content" / "tracks" / "shuto" / "ui" / "c1_outer"
    track.mkdir(parents=True)
    (track / "ui_track.json").write_text('{"name": "Shuto - C1 Outer",}', encoding="utf-8")  # JSON inválido
    monkeypatch.setattr(kunos, "_ac_dir", lambda: tmp_path)
    kunos.ac_ui_name.cache_clear()
    try:
        ph, gr, st = kunos.ACPhysics(), kunos.ACGraphics(), kunos.StaticHead()
        for field, ident in (("carModel", "tgn_supra"), ("track", "shuto")):
            for i, ch in enumerate(ident):
                getattr(st, field)[i] = ord(ch)
        s = kunos.parse_ac(bytes(ph), bytes(gr), bytes(st)).strings
        assert s["car_name"] == "Toyota Supra GR" and s["track_name"] == "Shuto - C1 Outer"
        assert kunos.ac_ui_name("cars", "nao_existe") is None
        assert kunos.ac_ui_name("cars", "../../x") is None
    finally:
        kunos.ac_ui_name.cache_clear()


def test_ac_clutch_g_and_brake_bias_from_real_capture():
    ph, gr, st = kunos.ACPhysics(), kunos.ACGraphics(), kunos.StaticHead()
    ph.clutch, ph.brakeBias = 1.0, 0.7
    ph.accG[:] = [0.06, -0.02, 0.74]
    v = kunos.parse_ac(bytes(ph), bytes(gr), bytes(st)).values
    assert v["clutch_pct"] == 0 and v["brake_bias_pct"] == pytest.approx(70)
    assert v["g_lon"] == pytest.approx(0.74, abs=1e-6)
    ph.clutch = 0.0
    assert kunos.parse_ac(bytes(ph), bytes(gr), bytes(st)).values["clutch_pct"] == 100


# --- serviço: jogo aberto sem dados ----------------------------------------------------------
def test_service_reports_hint_when_game_open_without_data(game_running):
    a = ams2.AMS2Adapter()
    a._shm.open = lambda: False                 # memória compartilhada desligada no jogo
    hints = []
    svc = GameService(lambda _v: None, lambda _g: None, adapters=[a], on_hint=hints.append)
    assert svc._probe() is None
    assert hints and "Project CARS 2" in hints[-1]


# --- Steam e plugin SCS ----------------------------------------------------------------------
def _fake_steam(tmp_path: Path) -> Path:
    root, lib2 = tmp_path / "Steam", tmp_path / "Games" / "SteamLibrary"
    for lib in (root, lib2):
        (lib / "steamapps" / "common").mkdir(parents=True)
    (root / "steamapps" / "libraryfolders.vdf").write_text(
        '"libraryfolders"\n{\n "0"\n {\n  "path"  "%s"\n }\n "1"\n {\n  "path"  "%s"\n }\n}\n'
        % (str(root).replace("\\", "\\\\"), str(lib2).replace("\\", "\\\\")), encoding="utf-8")
    for lib, appid, name in ((root, 244210, "assettocorsa"), (lib2, 227300, "Euro Truck Simulator 2"),
                             (lib2, 2399420, "Le Mans Ultimate")):
        (lib / "steamapps" / f"appmanifest_{appid}.acf").write_text(
            '"AppState"\n{\n "appid" "%d"\n "installdir" "%s"\n}\n' % (appid, name), encoding="utf-8")
        (lib / "steamapps" / "common" / name).mkdir()
    (lib2 / "steamapps" / "common" / "Euro Truck Simulator 2" / "bin" / "win_x64").mkdir(parents=True)
    return root


def test_find_installed_games_across_libraries(tmp_path):
    root = _fake_steam(tmp_path)
    found = {g.game.id: g.path for g in installed.find_installed(installed.steam_libraries(root))}
    assert set(found) == {"ac", "ets2", "lmu"}
    assert found["ets2"].name == "Euro Truck Simulator 2"


def test_install_scs_plugin_and_checks(tmp_path):
    assert installed.bundled_scs_dll().exists()
    root = _fake_steam(tmp_path)
    games = installed.find_installed(installed.steam_libraries(root))
    ets = next(g for g in games if g.game.id == "ets2")
    pr = syscheck.Probe(games=games, scs_plugin={"ets2": installed.scs_plugin_state(ets.path)})
    by_key = {c.key: c for c in syscheck.game_checks(pr)}
    assert by_key["game_ets2"].status == syscheck.WARN and by_key["game_ets2"].action_id == "scs_plugin"
    assert by_key["game_ac"].status == syscheck.OK
    assert "Enable Plugins" in by_key["game_lmu"].detail

    ok, msg = installed.install_scs_plugin(Path(by_key["game_ets2"].arg))
    assert ok, msg
    assert installed.scs_plugin_state(ets.path) == "ok"
    pr.scs_plugin["ets2"] = "ok"
    assert {c.key: c for c in syscheck.game_checks(pr)}["game_ets2"].status == syscheck.OK


def test_install_scs_plugin_rejects_unknown_folder(tmp_path):
    ok, msg = installed.install_scs_plugin(tmp_path)
    assert not ok and "não reconhecida" in msg


# --- leitor real de memória compartilhada do Windows -----------------------------------------
@pytest.mark.skipif(not __import__("sys").platform == "win32", reason="só Windows")
def test_shared_memory_reader_maps_whole_section_without_creating():
    import mmap
    import os

    from desktop.games.adapters.winshm import SharedMemoryReader
    name = f"AuxDeckTest_{os.getpid()}_{time.monotonic_ns()}"
    r = SharedMemoryReader(name, 64)
    assert not r.open()                       # não existe: não cria
    m = mmap.mmap(-1, 5000, tagname=name)     # o "jogo" cria 5000 bytes
    try:
        m[4990:5000] = b"0123456789"
        big = SharedMemoryReader(name, 8192)  # estrutura nossa MAIOR que a do jogo: ainda abre
        assert big.open() and big.mapped_size >= 5000
        assert big.read(4990, 10) == b"0123456789"
        assert big.read(big.mapped_size - 4, 8) is None   # além do mapeamento: None, não lixo
        big.close()
    finally:
        m.close()

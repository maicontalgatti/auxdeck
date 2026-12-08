import time

from desktop.communication.emulator import EmulatedDevice
from desktop.communication.link import DeviceLink
from desktop.games.adapters.registry import all_adapters, compatibility_matrix
from desktop.games.model import Frame
from desktop.games.race_sim import SimulatorAdapter
from desktop.games.service import GameService, fmt_delta, fmt_laptime, frame_to_values, layout_tel_keys
from desktop.layout_editor.model import load_default_layouts
from desktop.tests.test_link import Harness, wait


def test_no_network_adapters_active():
    ids = [a.info.id for a in all_adapters()]
    assert "f1_25" not in ids                       # UDP abriria porta no PC
    assert all(a.info.method == "shared_memory" for a in all_adapters())
    assert any(r["id"] == "f1_25" and r["status"] == "desativado" for r in compatibility_matrix())


def test_frame_to_values_derived_and_missing():
    f = Frame(source="x")
    f.set("rpm", 6500)
    f.set("rpm_max", 8000)
    f.set("gear", -1)
    f.set("speed_kmh", 123.4)
    f.set("lap_time_ms", 83456)
    v = frame_to_values(f)
    assert v["gear"] == "R" and v["gear_num"] == -1
    assert v["rpm_pct"] == 81 and v["speed"] == 123
    assert v["lap_time"] == "1:23.456"
    assert "fuel" not in v and "best_lap" not in v   # o jogo não forneceu: não inventa
    assert fmt_laptime(None) is None and fmt_delta(-250) == "-0.250"


def test_layout_keys_cover_simulator():
    keys = layout_tel_keys(load_default_layouts()["telemetry"])
    sim = SimulatorAdapter(seed=2)
    for _ in range(50):
        fr = sim.step(0.05)
    vals = frame_to_values(fr)
    assert {"gear", "rpm", "rpm_pct", "speed", "pos", "fuel", "game"} <= keys
    assert {"gear", "rpm", "rpm_pct", "speed", "pos", "fuel", "game"} <= set(vals)
    assert len(keys) <= 24          # cabe com folga nas 64 variáveis do ESP32


def test_service_simulation_publishes():
    got, games = [], []
    svc = GameService(got.append, games.append, adapters=[], rate_hz=20)
    svc.set_simulation(True)
    svc.start()
    try:
        assert wait(lambda: len(got) >= 5, 3)
        assert games[0] == "Simulador de corrida"
    finally:
        svc.set_simulation(False)
        time.sleep(0.2)
        svc.stop()
    assert games[-1] is None and got[-1] is None


def test_link_state_latest_wins_and_resend():
    dev, dev2 = EmulatedDevice(), EmulatedDevice()
    link = DeviceLink(lambda: [("COM9", "usb")], opener=Harness([dev, dev2]).opener)
    link.start()
    try:
        assert wait(lambda: link.connected, 5)
        for rpm in range(100):
            link.set_state("telemetry", {"type": "telemetry", "rpm": rpm})
        link.set_state("audio", {"type": "audio", "volume": 30, "muted": False, "show": True},
                       on_reconnect={"type": "audio", "volume": 30, "muted": False})
        assert wait(lambda: dev.state.get("telemetry", {}).get("rpm") == 99, 3)
        assert wait(lambda: dev.state.get("audio", {}).get("show") is True, 3)
        link.restart()                               # reconexão: reenvia sem "show"
        assert wait(lambda: "audio" in dev2.state and "telemetry" in dev2.state, 8)
        assert "show" not in dev2.state["audio"] and dev2.state["telemetry"]["rpm"] == 99
    finally:
        link.stop()

"""Telemetria pela rede: servidor no PC do jogo, cliente no outro PC (aqui os dois em 127.0.0.1)."""
import time

import pytest

from desktop.games import diagnostics, remote
from desktop.tests.test_game_diagnostics import _fake_adapters, running  # noqa: F401


@pytest.fixture
def server(running):  # noqa: F811
    s = remote.ShareServer(port=0, code="123456", adapters=_fake_adapters(), host="127.0.0.1")
    s.start()
    yield s
    s.stop()


def test_wrong_code_is_refused(server):
    with pytest.raises(remote.RemoteError, match="código errado"):
        remote.Client("127.0.0.1", "000000", server.port).status()


def test_live_capture_writes_a_diagnostics_zip(server, tmp_path):
    lines: list[str] = []
    out = remote.capture(remote.Client("127.0.0.1", "123456", server.port), seconds=0.3, fps=20,
                         out=tmp_path / "remoto.zip", emit=lines.append, sleep=lambda _s: time.sleep(0.05))
    assert lines[0].startswith("conectado:") and "Euro Truck Simulator 2" in lines[0]
    assert any(ln.startswith("lmu #000 gear=4") for ln in lines)
    assert any(ln.startswith("ets2 #000 gear=7") for ln in lines)
    manifest, frames, raw = diagnostics.load_zip(out)
    assert manifest["recorded_adapters"] == ["lmu", "ets2"] and manifest["samples"] >= 2
    assert all(f.get("values") and not f.get("error") for f in frames)
    # o que o PC do jogo entendeu vai junto (nomes que dependem da pasta do jogo lá)
    ets = next(f for f in frames if f["adapter"] == "ets2")
    assert ets["remote"]["strings"]["car_name"] == "Scania S" and ets["remote"]["display"]["gear"] == "7"
    blob = b"".join(b for regions in raw.values() for b in regions.values())
    assert b"Fulano" not in blob and b"ABC1D23" not in blob      # mesma anonimização do diagnóstico
    for r in diagnostics.replay_zip(out):
        assert r["now"]["values"] == r["recorded"]["values"]


def test_host_with_port():
    assert remote.Client("192.168.0.20:9000", "1").base == "http://192.168.0.20:9000"
    assert remote.Client("192.168.0.20", "1").base == "http://192.168.0.20:8765"
    assert len(remote.new_code()) == 6

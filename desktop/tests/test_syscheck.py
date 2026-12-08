"""Verificação do PC: regras que transformam a sondagem do Windows em itens com ação."""

from desktop.app import syscheck as S

BASE = dict(connected=False, transport=None, port=None, device_fw=None, bundled_fw="0.7.0", media_error=None,
            autostart_on=True, esp_ports=[])


def by_key(checks):
    return {c.key: c for c in checks}


def test_clean_pc_without_panel_asks_to_plug():
    c = by_key(S.evaluate(S.Probe(build=26100, bt_radios=1, spotify_desktop=True), **BASE))
    assert c["windows"].status == S.OK and c["media"].status == S.OK and c["spotify"].status == S.OK
    assert c["panel"].status == S.WARN and "cabo de DADOS" in c["panel"].detail
    assert S.summary(list(c.values()))[0] == S.WARN


def test_missing_driver_offers_install_unless_policy():
    usb = [{"id": r"USB\VID_10C4&PID_EA60\0001", "st": "Error"}]
    c = by_key(S.evaluate(S.Probe(build=26100, usb=usb), **BASE))
    assert c["panel"].status == S.FAIL and c["panel"].action_id == "driver"
    assert c["panel"].arg.startswith(r"USB\VID_10C4") and "CP210x" in c["panel"].detail
    c = by_key(S.evaluate(S.Probe(build=26100, usb=usb, driver_policy=True), **BASE))
    assert c["panel"].status == S.FAIL and not c["panel"].action_id and "não contorna" in c["panel"].detail
    ch = [{"id": r"USB\VID_1A86&PID_7523\5&1", "st": "Unknown"}]
    assert "CH340" in by_key(S.evaluate(S.Probe(build=26100, usb=ch), **BASE))["panel"].detail


def test_port_without_answer_offers_flash_and_connected_checks_firmware(monkeypatch):
    c = by_key(S.evaluate(S.Probe(build=26100), **{**BASE, "esp_ports": ["COM7"], "waited_s": 3}))
    assert c["panel"].status == S.INFO and not c["panel"].action_id  # ainda conectando: nada de gravar
    assert S.summary([c["panel"]])[0] == S.INFO
    c = by_key(S.evaluate(S.Probe(build=26100), **{**BASE, "esp_ports": ["COM7"], "waited_s": 30}))
    assert c["panel"].action_id == "flash" and c["panel"].arg == "COM7"
    from desktop.app import flasher
    monkeypatch.setattr(flasher, "bundled_firmware", lambda: ("x", "0.7.0"))
    kw = {**BASE, "connected": True, "transport": "usb", "port": "COM3"}
    c = by_key(S.evaluate(S.Probe(build=26100), **{**kw, "device_fw": "0.6.0"}))
    assert c["panel"].status == S.OK and c["firmware"].action_id == "update"
    c = by_key(S.evaluate(S.Probe(build=26100, spotify_appx=True), **{**kw, "device_fw": "0.7.0"}))
    assert c["firmware"].status == S.OK
    assert S.summary(list(c.values())) == (S.OK, "Tudo pronto neste PC. ✅")


def test_old_windows_media_error_and_autostart():
    c = by_key(S.evaluate(S.Probe(build=17134), **{**BASE, "media_error": "winrt ausente", "autostart_on": False}))
    assert c["windows"].status == S.FAIL and c["media"].status == S.FAIL
    assert c["autostart"].action_id == "autostart" and c["bluetooth"].status == S.INFO
    assert S.summary(list(c.values()))[0] == S.FAIL


def test_driver_script_is_bundled():
    assert S.driver_script().exists()
    assert "Get-AuthenticodeSignature" in S.driver_script().read_text(encoding="utf-8")


def test_auto_port_order_prefers_last_good_then_usb(monkeypatch):
    from types import SimpleNamespace

    from desktop.app import controller
    from desktop.communication.ports import PortInfo

    ports = [PortInfo("COM4", "bluetooth", "bt", None, True), PortInfo("COM3", "usb", "usb", None, True)]
    monkeypatch.setattr(controller, "list_device_ports", lambda: ports)
    fake = SimpleNamespace(settings=SimpleNamespace(port="auto", transport="auto", last_good_port=""))
    assert controller.Controller._candidates(fake)[0] == ("COM3", "usb")
    fake.settings.last_good_port = "COM4"
    assert controller.Controller._candidates(fake)[0] == ("COM4", "bluetooth")

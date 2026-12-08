"""Troca de nome (ESP32 Desktop Companion -> AuxDeck): configurações e painéis antigos continuam valendo."""

from desktop.app import paths
from desktop.communication import ports


def test_settings_migrate_from_legacy_folder(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    old = tmp_path / "ESP32DesktopCompanion"
    (old / "layouts").mkdir(parents=True)
    (old / "settings.json").write_text('{"mode": "ambient"}', encoding="utf-8")
    (old / "layouts" / "spotify.json").write_text("{}", encoding="utf-8")
    (old / "app.lock").write_text("x")
    assert paths.migrate_legacy() is True
    new = tmp_path / "AuxDeck"
    assert (new / "settings.json").read_text(encoding="utf-8") == '{"mode": "ambient"}'
    assert (new / "layouts" / "spotify.json").exists() and not (new / "app.lock").exists()
    assert old.exists()  # a antiga fica (permite voltar de versão)
    (new / "settings.json").write_text('{"mode": "clock"}', encoding="utf-8")
    assert paths.migrate_legacy() is False  # nunca sobrescreve a nova
    assert "clock" in (new / "settings.json").read_text(encoding="utf-8")


def test_bluetooth_name_old_and_new_firmware_are_recognized():
    assert "AuxDeck-FB56".startswith(ports.ESP32_BT_PREFIX)
    assert "ESP32-Companion-FB56".startswith(ports.ESP32_BT_PREFIX)
    assert not "Fone JBL".startswith(ports.ESP32_BT_PREFIX)

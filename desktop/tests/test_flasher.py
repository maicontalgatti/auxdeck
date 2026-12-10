"""Gravador de firmware embutido: versões, progresso do esptool e instalador."""

from desktop.app import flasher


def test_version_compare_and_update_available(monkeypatch, tmp_path):
    assert flasher.version_tuple("0.5.0") < flasher.version_tuple("0.6.0")
    assert flasher.version_tuple("0.10.0") > flasher.version_tuple("0.9.9")
    img = tmp_path / "companion.bin"
    img.write_bytes(b"x")
    (tmp_path / "firmware.json").write_text('{"fw": "0.6.0"}')
    monkeypatch.setattr(flasher, "firmware_dir", lambda: tmp_path)
    assert flasher.bundled_firmware() == (img, "0.6.0")
    assert flasher.update_available("0.5.0")
    assert not flasher.update_available("0.6.0")
    assert not flasher.update_available("emu")
    assert not flasher.update_available(None)


def test_progress_parser_lines_and_percent():
    lines, pcts = [], []
    p = flasher._Progress(lines.append, pcts.append)
    p.write("Connecting....\nWriting at 0x00010000... (3 %)\rWriting at 0x00020000... (10 %)\r")
    p.write("Hash of data verified.\n")
    assert pcts == [3, 10]
    assert lines == ["Connecting....", "Hash of data verified."]


def test_progress_parser_survives_printing_callback():
    import contextlib
    import io

    p = flasher._Progress(lambda s: print("eco", s), lambda v: None)
    with contextlib.redirect_stdout(p):
        p.write("linha\n")  # o print do callback volta para p: não pode recursar


def test_installer_script():
    import re
    from pathlib import Path

    from desktop.app import autostart

    src = (Path(__file__).resolve().parents[2] / "installer" / "auxdeck.iss").read_text(encoding="utf-8")
    # AppId fixo: trocar quebra atualização/desinstalação das instalações existentes
    assert "AppId={{87EA8C40-45FC-4D96-818E-E3DEB5BACAEE}" in src
    assert "PrivilegesRequired=lowest" in src  # por usuário, sem administrador
    assert "powershell" not in src.lower()  # nada de PowerShell escondido (antivírus)
    # o valor de "iniciar com o Windows" é o mesmo que o programa grava
    assert f'ValueName: "{{#AppName}}"' in src and autostart.VALUE == "AuxDeck"
    assert re.search(r'ValueData: """\{app\}\\\{#AppExe\}"" --minimized"', src)
    assert "#define AppExe \"AuxDeck.exe\"" in src

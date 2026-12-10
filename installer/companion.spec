# PyInstaller — AuxDeck (onedir, sem console)
# Uso: pyinstaller installer/companion.spec --noconfirm  (a partir da raiz do projeto)
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).parent
VERSION_INFO = ROOT / "build" / "version_info.txt"  # gerado por scripts/build_app.ps1 (installer/version_info.txt)

hidden = collect_submodules("winrt") + collect_submodules("esptool") + ["serial.tools.list_ports_windows"]

a = Analysis(
    [str(ROOT / "installer" / "entry.py")],
    pathex=[str(ROOT)],
    datas=[
        (str(ROOT / "assets" / "fonts"), "assets/fonts"),
        (str(ROOT / "assets" / "layouts"), "assets/layouts"),
        (str(ROOT / "assets" / "presets"), "assets/presets"),
        (str(ROOT / "assets" / "firmware"), "assets/firmware"),
        (str(ROOT / "assets" / "scripts"), "assets/scripts"),
        (str(ROOT / "assets" / "plugins"), "assets/plugins"),
    ] + collect_data_files("esptool"),
    hiddenimports=hidden,
    excludes=["tkinter", "matplotlib", "numpy", "pytest", "PySide6.QtWebEngineCore", "PySide6.Qt3DCore",
              "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtMultimedia", "PySide6.QtPdf", "PySide6.QtCharts"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="AuxDeck",
    console=False,
    icon=None,
    version=str(VERSION_INFO) if VERSION_INFO.exists() else None,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="AuxDeck")

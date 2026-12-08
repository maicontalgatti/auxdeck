# PyInstaller — ESP32 Desktop Companion (onedir, sem console)
# Uso: pyinstaller installer/companion.spec --noconfirm  (a partir da raiz do projeto)
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent

hidden = collect_submodules("winrt") + ["serial.tools.list_ports_windows"]

a = Analysis(
    [str(ROOT / "installer" / "entry.py")],
    pathex=[str(ROOT)],
    datas=[
        (str(ROOT / "assets" / "fonts"), "assets/fonts"),
        (str(ROOT / "assets" / "layouts"), "assets/layouts"),
        (str(ROOT / "assets" / "presets"), "assets/presets"),
    ],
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
    name="ESP32DesktopCompanion",
    console=False,
    icon=None,
    version=None,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="ESP32DesktopCompanion")

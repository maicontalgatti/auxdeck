# PyInstaller — instalador de arquivo único (onefile). Requer dist/payload.zip e installer/build/setup_main.py
# (gerados por scripts/build_app.ps1).
from pathlib import Path

ROOT = Path(SPECPATH).parent

a = Analysis(
    [str(ROOT / "build" / "setup" / "setup_main.py")],
    pathex=[],
    datas=[(str(ROOT / "dist" / "payload.zip"), ".")],
    hiddenimports=[],
    excludes=["tkinter", "unittest", "pydoc", "email", "http", "xml", "sqlite3", "PySide6", "PIL", "numpy"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="ESP32DesktopCompanion-Setup",
    console=False,
    upx=False,
    runtime_tmpdir=None,
)

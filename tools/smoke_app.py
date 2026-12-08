"""Teste de fumaça do app (Qt offscreen): sobe controlador + janela, captura o
Spotify real por alguns segundos e salva capturas das abas em build/smoke/.

Uso: python tools/smoke_app.py [segundos]
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QTabWidget  # noqa: E402

from desktop.app import logging_setup  # noqa: E402
from desktop.app.controller import Controller  # noqa: E402
from desktop.app.main_window import MainWindow  # noqa: E402
from desktop.app.settings import Settings  # noqa: E402


def main() -> int:
    secs = float(sys.argv[1]) if len(sys.argv) > 1 else 6
    out = ROOT / "build" / "smoke"
    out.mkdir(parents=True, exist_ok=True)
    logging_setup.setup()
    app = QApplication(sys.argv)
    settings = Settings()                 # não toca nas configurações do usuário
    settings.save = lambda: None          # type: ignore[method-assign]
    ctl = Controller(settings)
    ctl._candidates = lambda: []          # sem tentar portas reais no teste
    win = MainWindow(ctl)
    win.show()
    ctl.start()
    t0 = time.time()

    def shoot():
        tabs: QTabWidget = win.centralWidget()
        for i in range(tabs.count()):
            tabs.setCurrentIndex(i)
            app.processEvents()
            win.grab().save(str(out / f"tab{i}.png"))
        print("media:", ctl.media.title if ctl.media else None, "| provider err:", ctl.provider_error)
        print("estado:", ctl.link.status.state, "| capturas:", out)
        print(f"tempo: {time.time() - t0:.1f}s")
        app.quit()

    QTimer.singleShot(int(secs * 1000), shoot)
    app.exec()
    ctl.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())

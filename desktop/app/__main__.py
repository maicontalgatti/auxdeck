"""Ponto de entrada: python -m desktop.app [--minimized] [--debug] [--check]"""

from __future__ import annotations

import argparse
import logging
import os
import sys


def main() -> int:
    ap = argparse.ArgumentParser(prog="auxdeck")
    ap.add_argument("--minimized", action="store_true", help="inicia só na bandeja")
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--check", action="store_true", help="abre a verificação do PC (usado após instalar)")
    ap.add_argument("--cwd", help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.cwd:
        os.chdir(args.cwd)
        sys.path.insert(0, args.cwd)

    from PySide6.QtCore import QLockFile
    from PySide6.QtWidgets import QApplication

    from desktop.app import logging_setup
    from desktop.app.paths import migrate_legacy
    from desktop.app.controller import Controller
    from desktop.app.main_window import MainWindow
    from desktop.app.paths import config_dir
    from desktop.app.settings import Settings

    migrated = migrate_legacy()  # pasta/autostart do nome antigo (ESP32DesktopCompanion)
    log_path = logging_setup.setup(args.debug)
    if migrated:
        logging.getLogger("app").info("configurações migradas de ESP32DesktopCompanion")
    log = logging.getLogger("app")
    app = QApplication(sys.argv)
    app.setApplicationName("AuxDeck")
    app.setQuitOnLastWindowClosed(False)

    lock = QLockFile(str(config_dir() / "app.lock"))
    if not lock.tryLock(100):
        log.warning("já existe uma instância em execução")
        return 0

    settings = Settings.load()
    ctl = Controller(settings)
    win = MainWindow(ctl)
    log.info("iniciando (logs em %s)", log_path)
    ctl.start()
    if args.check or not settings.pc_checked:
        settings.pc_checked = True
        settings.save()
        from PySide6.QtCore import QTimer

        QTimer.singleShot(300, win.open_check)  # primeiro uso / logo após o Setup: confere o PC
    elif not (args.minimized or settings.start_minimized):
        win.show()
    code = app.exec()
    ctl.stop()
    log.info("encerrado")
    return code


if __name__ == "__main__":
    sys.exit(main())

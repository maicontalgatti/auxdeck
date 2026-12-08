"""Entrada do executável empacotado (PyInstaller)."""

import sys

from desktop.app.__main__ import main

if __name__ == "__main__":
    sys.exit(main())

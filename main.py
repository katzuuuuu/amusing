#!/usr/bin/env python3
"""Entry point for amusing.

Run with:  .venv/bin/python main.py [optional-audio-file]
"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication

from amusing import theme
from amusing.window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("amusing")
    app.setOrganizationName("amusing")
    app.setDesktopFileName("amusing")
    app.setQuitOnLastWindowClosed(False)
    icon_path = Path(__file__).resolve().parent / "assets" / "amusing.png"
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))
    theme.init_font()
    app.setStyle("Fusion")
    app.setFont(QFont(theme.FONT_FAMILY, 10))
    app.setStyleSheet(theme.STYLESHEET)

    window = MainWindow()
    window.show()

    if len(sys.argv) > 1:
        window.play_paths(sys.argv[1:])

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

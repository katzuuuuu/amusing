#!/usr/bin/env python3
"""Entry point for amusing.

Run with:  .venv/bin/python main.py [optional-audio-file]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PySide6.QtGui import QFont, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from amusing import theme
from amusing.window import MainWindow


APP_ID = "amusing-single-instance"


def _try_activate_existing_instance(args: list[str]) -> bool:
    socket = QLocalSocket()
    socket.connectToServer(APP_ID)
    if not socket.waitForConnected(250):
        return False
    payload = json.dumps({"args": args}).encode("utf-8")
    socket.write(payload)
    socket.flush()
    socket.waitForBytesWritten(500)
    socket.waitForDisconnected(250)
    socket.disconnectFromServer()
    return True


def _start_instance_server(window: MainWindow) -> QLocalServer | None:
    # Clean up stale server name from a crashed process.
    QLocalServer.removeServer(APP_ID)
    server = QLocalServer()
    if not server.listen(APP_ID):
        # Race: another instance may have just started listening.
        return None

    def _on_new_connection() -> None:
        conn = server.nextPendingConnection()
        if conn is None:
            return
        chunks: list[bytes] = []

        def _collect() -> None:
            chunks.append(bytes(conn.readAll()))

        def _finish() -> None:
            try:
                raw = b"".join(chunks)
                if conn.bytesAvailable():
                    raw += bytes(conn.readAll())
                data = json.loads(raw.decode("utf-8")) if raw else {}
                args = data.get("args") if isinstance(data, dict) else None
                if isinstance(args, list):
                    files = [str(a) for a in args if isinstance(a, str) and a]
                    if files:
                        window.play_paths(files)
                window.show_from_tray()
            except Exception:
                try:
                    window.show_from_tray()
                except Exception:
                    pass
            finally:
                conn.deleteLater()

        conn.readyRead.connect(_collect)
        conn.disconnected.connect(_finish)

    server.newConnection.connect(_on_new_connection)
    return server


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("amusing")
    app.setOrganizationName("amusing")
    app.setDesktopFileName("amusing")
    app.setQuitOnLastWindowClosed(False)

    args = sys.argv[1:]
    if _try_activate_existing_instance(args):
        return 0

    icon_path = Path(__file__).resolve().parent / "assets" / "amusing.png"
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))
    theme.init_font()
    app.setStyle("Fusion")
    app.setFont(QFont(theme.FONT_FAMILY, 10))
    app.setStyleSheet(theme.STYLESHEET)

    window = MainWindow()
    server = _start_instance_server(window)
    if server is None:
        # Another instance won the race; ask it to show and exit.
        _try_activate_existing_instance(args)
        return 0

    app.aboutToQuit.connect(server.close)
    app._amusing_instance_server = server

    window.show()

    if args:
        window.play_paths(args)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

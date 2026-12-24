"""In-app toast notifications and system-notification routing."""

from __future__ import annotations

import shutil
import subprocess

from PySide6.QtCore import QEasingCurve, QObject, QPropertyAnimation, Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from . import theme

try:
    from gi.repository import Gio, GLib  # type: ignore

    _HAS_GIO = True
except Exception:
    Gio = None  # type: ignore
    GLib = None  # type: ignore
    _HAS_GIO = False


def _ellipsize_lines(text: str, max_lines: int = 6, max_chars: int = 220) -> str:
    lines = [line.rstrip() for line in str(text).splitlines() if line.strip()]
    if not lines:
        return ""
    truncated = False
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        truncated = True
    out = "\n".join(lines)
    if len(out) > max_chars:
        out = out[: max_chars - 1].rstrip() + "…"
        truncated = False
    if truncated:
        out = out + "\n…"
    return out


class Toast(QFrame):
    closed = Signal(object)

    def __init__(self, title: str, body: str = "", timeout_ms: int = 5000, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("toast")
        self.setMinimumWidth(320)
        self.setMaximumWidth(420)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("toastTitle")
        self.title_label.setWordWrap(True)
        close = QPushButton("✕")
        close.setObjectName("toastClose")
        close.setFixedSize(22, 22)
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.clicked.connect(self.dismiss)
        top.addWidget(self.title_label, 1)
        top.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(top)

        self.body_label = QLabel(_ellipsize_lines(body))
        self.body_label.setObjectName("toastBody")
        self.body_label.setWordWrap(True)
        self.body_label.setVisible(bool(self.body_label.text()))
        layout.addWidget(self.body_label)

        self._opacity = QGraphicsOpacityEffect(self)
        self._opacity.setOpacity(1.0)
        self.setGraphicsEffect(self._opacity)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.dismiss)
        if timeout_ms > 0:
            self._timer.start(timeout_ms)

    def dismiss(self) -> None:
        if self._timer.isActive():
            self._timer.stop()
        anim = QPropertyAnimation(self._opacity, b"opacity", self)
        anim.setDuration(160)
        anim.setStartValue(self._opacity.opacity())
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.finished.connect(lambda: self.closed.emit(self))
        anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)
        self._fade = anim  # keep ref


class ToastHost(QWidget):
    """Overlay container that stacks toasts in the top-right corner."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("toastHost")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(8)
        self._layout.addStretch(1)
        self._toasts: list[Toast] = []
        self.hide()

    def show_toast(self, title: str, body: str = "", timeout_ms: int = 5000) -> None:
        toast = Toast(title, body, timeout_ms, self)
        toast.closed.connect(self._remove_toast)
        self._toasts.append(toast)
        # Insert before stretch
        self._layout.insertWidget(self._layout.count() - 1, toast, 0, Qt.AlignmentFlag.AlignTop)
        self.show()
        self.raise_()
        self._reflow()

    def _remove_toast(self, toast: object) -> None:
        if isinstance(toast, Toast) and toast in self._toasts:
            self._toasts.remove(toast)
            toast.setParent(None)
            toast.deleteLater()
        if not self._toasts:
            self.hide()
        self._reflow()

    def _reflow(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        margin_top = 16
        margin_right = 16
        width = min(420, max(320, parent.width() // 4))
        # Height based on size hints of toasts
        total_h = 0
        for t in self._toasts:
            t.setFixedWidth(width)
            total_h += t.sizeHint().height() + self._layout.spacing()
        total_h = max(0, total_h - (self._layout.spacing() if self._toasts else 0))
        max_h = max(120, parent.height() - 120)
        total_h = min(total_h, max_h)
        x = max(0, parent.width() - width - margin_right)
        y = margin_top
        self.setGeometry(x, y, width, total_h)
        self.raise_()


class Notifier(QObject):
    """Routes notifications to in-app toasts or system notifications."""

    def __init__(self, window) -> None:
        super().__init__(window)
        self._window = window
        self.host = ToastHost(window)
        self._desktop_available: bool | None = None

    def _window_on_screen(self) -> bool:
        w = self._window
        try:
            if not w.isVisible() or w.isMinimized():
                return False
            # Phase 5 will set this when hidden to tray.
            if bool(getattr(w, "_tray_hidden", False)):
                return False
            return True
        except Exception:
            return False

    def notify(self, title: str, body: str = "", *, timeout_ms: int = 5000) -> None:
        title = str(title or "amusing")
        body = str(body or "")
        if self._window_on_screen():
            self.host.show_toast(title, body, timeout_ms=timeout_ms)
            return
        if not self._send_system(title, body):
            # Fallback: show in-app if system delivery unavailable (even if offscreen-ish).
            self.host.show_toast(title, body, timeout_ms=timeout_ms)

    def _send_system(self, title: str, body: str) -> bool:
        # Prefer notify-send (widely available in target environments; works with DMS/mako/etc).
        notify_send = shutil.which("notify-send")
        if notify_send:
            try:
                subprocess.Popen(
                    [notify_send, "--app-name=amusing", title, body],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return True
            except Exception:
                pass

        # Fallback: Gio D-Bus (if available in this Python environment).
        if _HAS_GIO:
            try:
                bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
                proxy = Gio.DBusProxy.new_sync(
                    bus,
                    Gio.DBusProxyFlags.DO_NOT_LOAD_PROPERTIES,
                    None,
                    "org.freedesktop.Notifications",
                    "/org/freedesktop/Notifications",
                    "org.freedesktop.Notifications",
                    None,
                )
                # Notify(app_name, replaces_id, app_icon, summary, body, actions, hints, expire_timeout)
                proxy.call_sync(
                    "Notify",
                    GLib.Variant(
                        "(susssasa{sv}i)",
                        ("amusing", 0, "audio-x-generic", title, body, [], {}, 5000),
                    ),
                    Gio.DBusCallFlags.NONE,
                    -1,
                    None,
                )
                return True
            except Exception:
                return False
        return False

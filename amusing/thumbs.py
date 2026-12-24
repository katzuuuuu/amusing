"""Lazy, cached album-art thumbnails for track lists and the player bar."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Qt, Signal
from PySide6.QtGui import QImage

from .metadata import cover_bytes
from .paths import THUMB_DIR

THUMB_SIZE = 96
_NOT_READY = object()


def _cache_paths(path: str) -> tuple[Path, Path]:
    try:
        stat = os.stat(path)
        key = hashlib.sha1(
            f"{os.path.abspath(path)}|{stat.st_size}|{int(stat.st_mtime)}".encode()
        ).hexdigest()
    except OSError:
        key = hashlib.sha1(os.path.abspath(path).encode()).hexdigest()
    return THUMB_DIR / f"{key}.png", THUMB_DIR / f"{key}.none"


def _empty() -> QImage:
    return QImage()


def cached_thumbnail(path: str) -> Path | None:
    """Return the cached cover PNG for a track, if one has been built."""
    png_path, _ = _cache_paths(path)
    try:
        return png_path if png_path.is_file() and png_path.stat().st_size > 0 else None
    except OSError:
        return None


def _render_thumbnail(path: str) -> QImage:
    png_path, none_path = _cache_paths(path)
    if png_path.exists():
        image = QImage(str(png_path))
        return image if not image.isNull() else _empty()
    if none_path.exists():
        return _empty()

    data = cover_bytes(path)
    if not data:
        THUMB_DIR.mkdir(parents=True, exist_ok=True)
        none_path.write_bytes(b"")
        return _empty()

    image = QImage()
    image.loadFromData(data)
    if image.isNull():
        THUMB_DIR.mkdir(parents=True, exist_ok=True)
        none_path.write_bytes(b"")
        return _empty()

    scaled = image.scaled(
        THUMB_SIZE,
        THUMB_SIZE,
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation,
    )
    x = (scaled.width() - THUMB_SIZE) // 2
    y = (scaled.height() - THUMB_SIZE) // 2
    cropped = scaled.copy(x, y, THUMB_SIZE, THUMB_SIZE)
    THUMB_DIR.mkdir(parents=True, exist_ok=True)
    cropped.save(str(png_path), "PNG")
    return cropped


def ensure_thumbnail_cached(path: str) -> Path | None:
    """Ensure a thumbnail cache entry exists (or a negative marker)."""
    _render_thumbnail(path)
    return cached_thumbnail(path)


class _ThumbSignals(QObject):
    ready = Signal(str, QImage)


class _ThumbTask(QRunnable):
    def __init__(self, path: str, signals: _ThumbSignals) -> None:
        super().__init__()
        self.path = path
        self.signals = signals
        self.setAutoDelete(True)

    def _emit(self, image: QImage) -> None:
        try:
            self.signals.ready.emit(self.path, image)
        except RuntimeError:
            pass

    def run(self) -> None:
        try:
            self._emit(_render_thumbnail(self.path))
        except Exception:
            self._emit(_empty())


class ThumbnailManager(QObject):
    ready = Signal(str, QImage)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(3)
        self._memory: dict[str, QImage | None] = {}
        self._pending: set[str] = set()
        self._signals = _ThumbSignals(self)
        self._signals.ready.connect(self._deliver)

    def peek(self, path: str):
        return self._memory.get(path, _NOT_READY)

    def known(self, path: str) -> bool:
        return path in self._memory

    def request(self, path: str) -> None:
        if path in self._memory or path in self._pending:
            return
        self._pending.add(path)
        self._pool.start(_ThumbTask(path, self._signals))

    def _deliver(self, path: str, image: QImage) -> None:
        self._pending.discard(path)
        stored = image if not image.isNull() else None
        self._memory[path] = stored
        if stored is not None:
            self.ready.emit(path, stored)

    def clear(self) -> None:
        self._memory.clear()
        self._pending.clear()

    def wait(self, timeout_ms: int = 3000) -> bool:
        return self._pool.waitForDone(timeout_ms)

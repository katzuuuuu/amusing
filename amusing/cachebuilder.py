"""Background precomputation of waveform peaks and cover thumbnails."""

from __future__ import annotations

import os
import threading
from pathlib import Path

from PySide6.QtCore import QObject, QThread, Signal

from .thumbs import ensure_thumbnail_cached
from .waveform import ensure_peaks_cached


class CacheBuildWorker(QObject):
    progress = Signal(int, int, str)  # done, total, path
    finished = Signal(int, int, bool)  # done, total, cancelled
    failed = Signal(str)

    def __init__(self, paths: list[str], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._paths = list(paths)
        self._cancel = threading.Event()
        self._pause = threading.Event()
        self._pause.set()  # not paused

    def cancel(self) -> None:
        self._cancel.set()
        self._pause.set()

    def pause(self) -> None:
        self._pause.clear()

    def resume(self) -> None:
        self._pause.set()

    def run(self) -> None:
        total = len(self._paths)
        done = 0
        cancelled = False
        try:
            for path in self._paths:
                while not self._pause.wait(timeout=0.2):
                    if self._cancel.is_set():
                        cancelled = True
                        break
                if cancelled or self._cancel.is_set():
                    cancelled = True
                    break
                try:
                    if os.path.isfile(path):
                        # Waveform + thumb are independent disk caches.
                        ensure_peaks_cached(path)
                        ensure_thumbnail_cached(path)
                except Exception:
                    # Per-track failures should not abort the whole batch.
                    pass
                done += 1
                self.progress.emit(done, total, path)
        except Exception as exc:
            self.failed.emit(str(exc))
        self.finished.emit(done, total, cancelled)


class CacheBuilder(QObject):
    """Owns a single background cache-build worker thread."""

    progress = Signal(int, int, str)
    finished = Signal(int, int, bool)
    runningChanged = Signal(bool)
    pausedChanged = Signal(bool)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._thread: QThread | None = None
        self._worker: CacheBuildWorker | None = None
        self._paused = False

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.isRunning()

    @property
    def is_paused(self) -> bool:
        return self._paused

    def start(self, paths: list[str]) -> bool:
        # Deduplicate while preserving order.
        seen: set[str] = set()
        ordered: list[str] = []
        for path in paths:
            if not isinstance(path, str) or not path:
                continue
            norm = str(Path(path))
            if norm in seen:
                continue
            seen.add(norm)
            ordered.append(norm)
        if not ordered:
            return False
        if self.is_running:
            return False

        self._thread = QThread(self)
        self._worker = CacheBuildWorker(ordered)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self.progress)
        self._worker.finished.connect(self._on_finished)
        self._worker.finished.connect(self._thread.quit)
        self._worker.finished.connect(self._worker.deleteLater)
        self._thread.finished.connect(self._thread.deleteLater)
        self._thread.finished.connect(self._cleanup_thread)
        self._paused = False
        self._thread.start()
        self.runningChanged.emit(True)
        self.pausedChanged.emit(False)
        return True

    def cancel(self) -> None:
        if self._worker is not None:
            self._worker.cancel()

    def pause(self) -> None:
        if self._worker is None or not self.is_running or self._paused:
            return
        self._worker.pause()
        self._paused = True
        self.pausedChanged.emit(True)

    def resume(self) -> None:
        if self._worker is None or not self.is_running or not self._paused:
            return
        self._worker.resume()
        self._paused = False
        self.pausedChanged.emit(False)

    def _on_finished(self, done: int, total: int, cancelled: bool) -> None:
        was_paused = self._paused
        self._paused = False
        if was_paused:
            self.pausedChanged.emit(False)
        self.finished.emit(done, total, cancelled)
        self.runningChanged.emit(False)

    def _cleanup_thread(self) -> None:
        self._thread = None
        self._worker = None

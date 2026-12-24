"""Watch library source folders for audio file changes (debounced)."""

from __future__ import annotations

import os

from PySide6.QtCore import QObject, QFileSystemWatcher, QTimer, Signal


def _iter_source_dirs(sources: list[str]) -> list[str]:
    dirs: list[str] = []
    seen: set[str] = set()
    for source in sources:
        root = os.path.abspath(os.path.expanduser(source))
        if not os.path.isdir(root):
            continue
        for current, subdirs, _files in os.walk(root):
            subdirs[:] = sorted(d for d in subdirs if not d.startswith("."))
            current = os.path.abspath(current)
            if current in seen:
                continue
            seen.add(current)
            dirs.append(current)
    return dirs


class LibraryWatcher(QObject):
    """Debounced filesystem watcher for source music directories.

    Emits `changed` after a quiet period following directory activity. The
    watcher only observes directories (recursive); actual audio-file filtering is
    handled by the library scan/reconcile.
    """

    changed = Signal()

    def __init__(self, parent: QObject | None = None, debounce_ms: int = 2500) -> None:
        super().__init__(parent)
        self._sources: list[str] = []
        self._enabled = True
        self._known_dirs: set[str] = set()

        self._watcher = QFileSystemWatcher(self)
        self._watcher.directoryChanged.connect(self._on_directory_changed)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(max(250, int(debounce_ms)))
        self._timer.timeout.connect(self._emit_changed)

    @property
    def enabled(self) -> bool:
        return self._enabled

    def set_enabled(self, enabled: bool) -> None:
        enabled = bool(enabled)
        if self._enabled == enabled:
            return
        self._enabled = enabled
        if not enabled:
            self._timer.stop()
            self._clear_watches()
        else:
            self.refresh()

    def set_debounce_ms(self, ms: int) -> None:
        self._timer.setInterval(max(250, int(ms)))

    def set_sources(self, sources: list[str]) -> None:
        normalized: list[str] = []
        seen: set[str] = set()
        for source in sources:
            if not isinstance(source, str) or not source.strip():
                continue
            path = os.path.abspath(os.path.expanduser(source))
            if path in seen:
                continue
            seen.add(path)
            normalized.append(path)
        self._sources = normalized
        self.refresh()

    def refresh(self) -> None:
        """(Re)discover directories under sources and update watch list."""
        if not self._enabled:
            self._clear_watches()
            return
        desired = set(_iter_source_dirs(self._sources))
        current = set(self._watcher.directories())
        to_remove = [path for path in current if path not in desired]
        to_add = [path for path in desired if path not in current]
        if to_remove:
            self._watcher.removePaths(to_remove)
        if to_add:
            # addPaths may ignore missing/inaccessible dirs; that's fine.
            self._watcher.addPaths(to_add)
        self._known_dirs = desired

    def _clear_watches(self) -> None:
        dirs = self._watcher.directories()
        if dirs:
            self._watcher.removePaths(dirs)
        self._known_dirs.clear()

    def _on_directory_changed(self, _path: str) -> None:
        if not self._enabled:
            return
        # New subdirectories may have appeared; refresh before debounce fires.
        self.refresh()
        self._timer.start()

    def _emit_changed(self) -> None:
        if not self._enabled:
            return
        # Refresh once more so watches are current when reconcile runs.
        self.refresh()
        self.changed.emit()

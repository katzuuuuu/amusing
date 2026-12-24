"""Waveform analysis (pydub + numpy) and the interactive seek bar widget."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import numpy as np
import math

from PySide6.QtCore import QObject, QRectF, QThreadPool, QRunnable, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPen,
)
from PySide6.QtWidgets import QSizePolicy, QWidget
from pydub import AudioSegment

from . import theme
from .metadata import format_duration
from .paths import WAVEFORM_DIR

CACHE_DIR = WAVEFORM_DIR
WAVEFORM_BUCKETS = 4096
WAVEFORM_RATE = 8000


def _bucket_max(samples: np.ndarray, buckets: int) -> np.ndarray:
    length = samples.size
    if length == 0:
        return np.zeros(0, dtype=np.float32)
    if length <= buckets:
        return np.abs(samples).astype(np.float32)

    edges = np.linspace(0, length, buckets + 1).astype(np.int64)
    absolute = np.abs(samples)
    peaks = np.empty(buckets, dtype=np.float32)
    for index in range(buckets):
        start, end = edges[index], edges[index + 1]
        peaks[index] = absolute[start:end].max() if end > start else 0.0
    return peaks


def peaks_cache_path(path: str, buckets: int = WAVEFORM_BUCKETS) -> Path:
    stat = os.stat(path)
    key = hashlib.sha1(
        f"{os.path.abspath(path)}|{stat.st_size}|{int(stat.st_mtime)}|{buckets}".encode()
    ).hexdigest()
    return CACHE_DIR / f"{key}.npy"


def load_peaks(path: str, buckets: int = WAVEFORM_BUCKETS) -> np.ndarray:
    """Decode a file with pydub and reduce it to normalized per-bucket peaks."""
    cached = peaks_cache_path(path, buckets)
    if cached.exists():
        try:
            return np.load(cached)
        except Exception:
            pass

    audio = AudioSegment.from_file(path)
    audio = audio.set_channels(1).set_frame_rate(WAVEFORM_RATE)
    samples = np.asarray(audio.get_array_of_samples(), dtype=np.float32)

    peak = float(np.max(np.abs(samples))) if samples.size else 0.0
    if peak > 0:
        samples /= peak

    peaks = _bucket_max(samples, buckets)

    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = cached.with_suffix(".tmp.npy")
        np.save(tmp, peaks)
        tmp.replace(cached)
    except OSError:
        pass

    return peaks


def ensure_peaks_cached(path: str, buckets: int = WAVEFORM_BUCKETS) -> Path:
    """Ensure waveform peaks exist on disk and return the cache path."""
    cached = peaks_cache_path(path, buckets)
    if cached.exists():
        return cached
    load_peaks(path, buckets)
    return cached


class PeakSignals(QObject):
    loaded = Signal(str, object)
    failed = Signal(str, str)


class _PeakTask(QRunnable):
    def __init__(self, path: str, signals: PeakSignals) -> None:
        super().__init__()
        self.path = path
        self.signals = signals
        self.setAutoDelete(True)

    def run(self) -> None:
        try:
            peaks = load_peaks(self.path)
        except Exception as exc:  # ffmpeg missing, corrupt file, ...
            try:
                self.signals.failed.emit(self.path, str(exc))
            except RuntimeError:
                pass
            return
        try:
            self.signals.loaded.emit(self.path, peaks)
        except RuntimeError:
            pass


def request_peaks(path: str, signals: PeakSignals) -> None:
    QThreadPool.globalInstance().start(_PeakTask(path, signals))


class WaveformSeekBar(QWidget):
    """Mirrored waveform that doubles as a seek bar."""

    seekRequested = Signal(float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(34)
        self.setMaximumHeight(160)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._peaks = np.zeros(0, dtype=np.float32)
        self._progress = 0.0
        self._duration_ms = 0
        self._hover_x: float | None = None
        self._dragging = False

    # -- public API ---------------------------------------------------------
    def set_peaks(self, peaks: np.ndarray | None) -> None:
        self._peaks = (
            np.asarray(peaks, dtype=np.float32)
            if peaks is not None
            else np.zeros(0, dtype=np.float32)
        )
        self.update()

    def set_progress(self, ratio: float) -> None:
        ratio = max(0.0, min(1.0, float(ratio)))
        if abs(ratio - self._progress) > 1e-4:
            self._progress = ratio
            self.update()

    def set_duration_ms(self, duration_ms: int) -> None:
        self._duration_ms = max(0, int(duration_ms))

    # -- interaction ---------------------------------------------------------
    def _ratio_at(self, x: float) -> float:
        width = max(1, self.width())
        return max(0.0, min(1.0, x / width))

    def _emit_seek(self, x: float) -> None:
        ratio = self._ratio_at(x)
        self._progress = ratio
        self.update()
        self.seekRequested.emit(ratio)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self._dragging = True
            self._emit_seek(event.position().x())
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        self._hover_x = event.position().x()
        if self._dragging and self.isEnabled():
            self._emit_seek(event.position().x())
        self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover_x = None
        self.update()
        super().leaveEvent(event)

    # -- painting ------------------------------------------------------------
    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        width = self.width()
        height = self.height()
        middle = height / 2
        pad = 7 if height >= 50 else 5
        half_max = max(1.0, (height - pad * 2) / 2)
        played_x = self._progress * width

        guide = QColor(theme.CHROME)
        guide.setAlpha(120)
        painter.setPen(QPen(guide, 1))
        painter.drawLine(0, int(middle), width, int(middle))

        step = 3
        bar_width = 2
        count = self._peaks.size

        if count == 0:
            unplayed = QColor(theme.TEXT)
            unplayed.setAlpha(28)
            for x in range(0, width, step):
                wave = 0.15 + 0.12 * math.sin(x * 0.06) + 0.07 * math.sin(x * 0.19)
                half = max(1.0, wave * half_max)
                painter.fillRect(
                    QRectF(x, middle - half, bar_width, half * 2), unplayed
                )
            painter.end()
            return

        def played_color(x: float) -> QColor:
            t = min(1.0, max(0.0, x / max(1, width)))
            start = QColor(theme.ACCENT)
            middle = QColor(theme.INDIGO)
            end = QColor(theme.VIOLET)
            if t <= 0.55:
                ratio = t / 0.55
                a, b = start, middle
            else:
                ratio = (t - 0.55) / 0.45
                a, b = middle, end
            return QColor(
                round(a.red() + (b.red() - a.red()) * ratio),
                round(a.green() + (b.green() - a.green()) * ratio),
                round(a.blue() + (b.blue() - a.blue()) * ratio),
            )

        unplayed = QColor(theme.CHROME_STRONG)
        unplayed.setAlpha(110)
        hover = QColor(theme.TEXT)
        hover.setAlpha(210)

        # Soft bloom under the played section, then crisp bars on top.
        for x in range(0, width, step):
            if x > played_x:
                break
            index = min(count - 1, int(x / width * count))
            value = float(self._peaks[index])
            half = max(1.0, value * half_max * 0.95)
            color = played_color(x)
            color.setAlpha(34)
            painter.fillRect(
                QRectF(x - 1, middle - half - 1, bar_width + 2, half * 2 + 2),
                color,
            )

        for x in range(0, width, step):
            index = min(count - 1, int(x / width * count))
            value = float(self._peaks[index])
            half = max(1.0, value * half_max * 0.95)
            if x <= played_x:
                color = played_color(x)
            else:
                color = unplayed
            if (
                self._hover_x is not None
                and abs(x - self._hover_x) <= 22
                and x > played_x
            ):
                color = hover
            painter.fillRect(QRectF(x, middle - half, bar_width, half * 2), color)

        if 0 < played_x < width:
            head = QColor(theme.ACCENT_HOVER)
            glow = QColor(theme.ACCENT)
            glow.setAlpha(55)
            painter.setPen(QPen(glow, 4))
            painter.drawLine(int(played_x), 5, int(played_x), height - 5)
            painter.setPen(QPen(head, 1))
            painter.drawLine(int(played_x), 3, int(played_x), height - 3)

        if self._hover_x is not None and self._duration_ms > 0:
            ratio = self._ratio_at(self._hover_x)
            text = format_duration(int(ratio * self._duration_ms))
            font = QFont(theme.FONT_FAMILY)
            font.setPixelSize(9)
            painter.setFont(font)
            metrics = QFontMetrics(font)
            text_width = metrics.horizontalAdvance(text) + 14
            box_x = min(max(0.0, self._hover_x - text_width / 2), width - text_width)
            box = QRectF(box_x, 1, text_width, 17)
            painter.setPen(QPen(QColor(theme.CHROME_STRONG), 1))
            painter.setBrush(QColor(theme.PANEL))
            painter.drawRect(box)
            painter.setPen(QColor(theme.TEXT))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

            line = QColor(theme.ACCENT)
            line.setAlpha(80)
            painter.setPen(QPen(line, 1))
            painter.drawLine(int(self._hover_x), 4, int(self._hover_x), height - 4)

        painter.end()

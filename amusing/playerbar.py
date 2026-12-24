"""Bottom transport area: artwork, metadata, controls and waveform."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from . import theme
from .library import Track
from .metadata import format_duration
from .waveform import WaveformSeekBar
from .widgets import CoverArt, ElidedLabel, IconButton, PlayButton


class VolumeSlider(QWidget):
    """Horizontal volume control with a technical level readout."""

    valueChanged = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(154, 38)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._value = 75
        self._hover = False
        self._dragging = False
        self._hover_value: int | None = None
        self._left = 22.0
        self._right = 28.0
        self._silent = False

    # -- API -----------------------------------------------------------------
    def value(self) -> int:
        return self._value

    def setValue(self, value: int) -> None:
        value = max(0, min(100, int(value)))
        if value == self._value:
            self.update()
            return
        self._value = value
        self.update()
        if not self._silent:
            self.valueChanged.emit(value)

    def set_value_silent(self, value: int) -> None:
        self._silent = True
        self.setValue(value)
        self._silent = False

    # -- geometry ------------------------------------------------------------
    def _span(self) -> float:
        return max(1.0, self.width() - self._left - self._right)

    def _value_at(self, x: float) -> int:
        ratio = (x - self._left) / self._span()
        return max(0, min(100, int(round(ratio * 100))))

    def _x_for(self, value: int) -> float:
        return self._left + (value / 100.0) * self._span()

    # -- interaction ---------------------------------------------------------
    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self._hover_value = None
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            value = self._value_at(event.position().x())
            self._hover_value = value
            self.setValue(value)
            self.update()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        value = self._value_at(event.position().x())
        if self._dragging:
            self._hover_value = value
            self.setValue(value)
        else:
            self._hover_value = value
        self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event) -> None:
        delta = event.angleDelta().y()
        if delta:
            self.setValue(self._value + (5 if delta > 0 else -5))
            self._hover_value = self._value
            self.update()
        event.accept()

    # -- painting ------------------------------------------------------------
    def _paint_speaker(self, painter: QPainter, color: QColor) -> None:
        middle = self.height() / 2
        painter.setPen(QPen(color, 1.2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(QRectF(2.5, middle - 2.5, 3, 5))
        cone = QPainterPath()
        cone.moveTo(5.5, middle - 2.5)
        cone.lineTo(9.5, middle - 6)
        cone.lineTo(9.5, middle + 6)
        cone.lineTo(5.5, middle + 2.5)
        cone.closeSubpath()
        painter.setBrush(color)
        painter.drawPath(cone)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawLine(QPointF(12, middle - 2.5), QPointF(14, middle))
        painter.drawLine(QPointF(14, middle), QPointF(12, middle + 2.5))
        if self._value >= 50:
            painter.drawLine(QPointF(15, middle - 4.5), QPointF(17.5, middle))
            painter.drawLine(QPointF(17.5, middle), QPointF(15, middle + 4.5))

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        middle = self.height() / 2
        track_y = round(middle)
        left = self._left
        right = self.width() - self._right
        handle_x = self._x_for(self._value)

        family = theme.current_family()
        chrome = QColor(family.get("chrome", theme.BORDER))
        chrome_strong = QColor(family.get("chrome_strong", theme.BORDER))

        if self._hover or self._dragging:
            painter.setPen(QPen(chrome, 1))
            bg = QColor(theme.PANEL)
            bg.setAlpha(160)
            painter.setBrush(bg)
            painter.drawRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1))

        icon_color = QColor(theme.ACCENT) if self._hover else QColor(theme.MUTED)
        self._paint_speaker(painter, icon_color)

        painter.setPen(QPen(chrome_strong, 1))
        painter.drawLine(QPointF(left, track_y + 0.5), QPointF(right, track_y + 0.5))

        for ratio in (0.0, 0.25, 0.5, 0.75, 1.0):
            x = left + ratio * (right - left)
            painter.setPen(QPen(chrome, 1))
            painter.drawLine(QPointF(x, track_y - 3), QPointF(x, track_y + 3))

        if handle_x > left:
            fill = QLinearGradient(left, 0, right, 0)
            fill.setColorAt(0.0, QColor(theme.ACCENT))
            fill.setColorAt(1.0, QColor(theme.VIOLET))
            painter.fillRect(QRectF(left, track_y - 0.5, handle_x - left, 2), fill)

        head = QColor(theme.ACCENT_HOVER) if self._hover else QColor(theme.ACCENT)
        painter.fillRect(QRectF(handle_x - 1.5, track_y - 6, 3, 12), head)
        if self._hover or self._dragging:
            ring = QColor(theme.TEXT)
            ring.setAlpha(90)
            painter.setPen(QPen(ring, 1))
            painter.drawRect(QRectF(handle_x - 4.5, track_y - 9, 9, 18))

        if self._hover_value is not None:
            preview_x = self._x_for(self._hover_value)
            preview = QColor(theme.TEXT)
            preview.setAlpha(55)
            painter.setPen(QPen(preview, 1))
            painter.drawLine(
                QPointF(preview_x, track_y - 5),
                QPointF(preview_x, track_y + 5),
            )

        text = f"{self._value:02d}"
        font = QFont(theme.FONT_FAMILY)
        font.setPixelSize(9)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.6)
        painter.setFont(font)
        painter.setPen(
            QColor(theme.TEXT) if (self._hover or self._dragging) else QColor(theme.MUTED)
        )
        painter.drawText(
            QRectF(right + 6, 0, self._right - 7, self.height()),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            text,
        )
        painter.end()


class PlayerBar(QWidget):
    togglePlay = Signal()
    nextRequested = Signal()
    prevRequested = Signal()
    shuffleToggled = Signal(bool)
    shuffleNowRequested = Signal()
    repeatClicked = Signal()
    seekRequested = Signal(float)
    volumeChanged = Signal(int)
    favoriteToggled = Signal(bool)
    queueToggled = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("playerBar")
        self.setFixedHeight(138)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 11, 22, 8)
        root.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(16)

        # Left: artwork + metadata + favorite.
        left = QWidget()
        left_layout = QHBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(14)
        self.cover = CoverArt(66)
        left_layout.addWidget(self.cover, 0, Qt.AlignmentFlag.AlignVCenter)

        info_widget = QWidget()
        info_widget.setFixedWidth(360)
        info = QVBoxLayout(info_widget)
        info.setContentsMargins(0, 0, 0, 0)
        info.setSpacing(2)
        self.eyebrow = QLabel("PLAYER // IDLE")
        self.eyebrow.setObjectName("playerEyebrow")
        self.title_label = ElidedLabel("NO SIGNAL")
        self.title_label.setObjectName("playerTitle")
        self.artist_label = ElidedLabel("SELECT A TRACK TO BEGIN")
        self.artist_label.setObjectName("playerArtist")
        info.addWidget(self.eyebrow)
        info.addWidget(self.title_label)
        info.addWidget(self.artist_label)
        left_layout.addWidget(info_widget, 0, Qt.AlignmentFlag.AlignVCenter)

        self.star_button = IconButton("star", 26)
        self.star_button.setCheckable(True)
        self.star_button.setToolTip("Favorite")
        self.star_button.setEnabled(False)
        left_layout.addWidget(self.star_button, 0, Qt.AlignmentFlag.AlignVCenter)
        left_layout.addStretch(1)

        top.addWidget(left, 1)

        # Center transport.
        transport = QWidget()
        transport_layout = QHBoxLayout(transport)
        transport_layout.setContentsMargins(0, 0, 0, 0)
        transport_layout.setSpacing(4)
        self.shuffle_button = IconButton("shuffle", 26)
        self.shuffle_button.setCheckable(True)
        self.shuffle_button.setToolTip(
            "Shuffle\nLeft-click: toggle · Right-click: shuffle now"
        )
        self.prev_button = IconButton("prev", 28)
        self.prev_button.setToolTip("Previous")
        self.play_button = PlayButton(46)
        self.next_button = IconButton("next", 28)
        self.next_button.setToolTip("Next")
        self.repeat_button = IconButton("repeat", 26)
        self.repeat_button.setCheckable(True)
        self.repeat_button.setToolTip("Repeat: off")

        transport_layout.addWidget(self.shuffle_button)
        transport_layout.addWidget(self.prev_button)
        transport_layout.addWidget(self.play_button)
        transport_layout.addWidget(self.next_button)
        transport_layout.addWidget(self.repeat_button)
        top.addWidget(transport, 0, Qt.AlignmentFlag.AlignCenter)

        # Right: queue toggle + volume.
        right = QWidget()
        right_layout = QHBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(12)
        right_layout.addStretch(1)

        self.queue_button = IconButton("menu", 26)
        self.queue_button.setCheckable(True)
        self.queue_button.setToolTip("Playing Next queue")
        self.queue_button.setObjectName("queueToggle")
        right_layout.addWidget(self.queue_button, 0, Qt.AlignmentFlag.AlignVCenter)

        volume_box = QWidget()
        volume_layout = QVBoxLayout(volume_box)
        volume_layout.setContentsMargins(0, 0, 0, 0)
        volume_layout.setSpacing(1)
        volume_label = QLabel("VOLUME")
        volume_label.setObjectName("volumeLabel")
        volume_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        volume_layout.addWidget(volume_label)
        self.volume = VolumeSlider()
        self.volume.setToolTip("Volume: 75%")
        volume_layout.addWidget(self.volume)
        right_layout.addWidget(volume_box, 0, Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(right, 1, Qt.AlignmentFlag.AlignRight)

        root.addLayout(top)

        # Bottom: elapsed + full-width waveform + total.
        bottom = QHBoxLayout()
        bottom.setSpacing(12)
        self.position_label = QLabel("0:00")
        self.position_label.setObjectName("time")
        self.position_label.setFixedWidth(42)
        self.position_label.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        self.waveform = WaveformSeekBar()
        self.waveform.setFixedHeight(44)
        self.waveform.setEnabled(False)
        self.total_label = QLabel("0:00")
        self.total_label.setObjectName("time")
        self.total_label.setFixedWidth(42)
        self.total_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        bottom.addWidget(self.position_label)
        bottom.addWidget(self.waveform, 1)
        bottom.addWidget(self.total_label)
        root.addLayout(bottom)

        self.shuffle_button.toggled.connect(self.shuffleToggled)
        self.shuffle_button.rightClicked.connect(self.shuffleNowRequested)
        self.prev_button.clicked.connect(self.prevRequested)
        self.play_button.clicked.connect(self.togglePlay)
        self.next_button.clicked.connect(self.nextRequested)
        self.repeat_button.clicked.connect(self.repeatClicked)
        self.star_button.toggled.connect(self.favoriteToggled)
        self.volume.valueChanged.connect(self._on_volume_value)
        self.waveform.seekRequested.connect(self.seekRequested)
        self.queue_button.toggled.connect(self.queueToggled)

    # -- painting ------------------------------------------------------------
    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        width = self.width()
        height = self.height()
        base = QLinearGradient(0, 0, 0, height)
        base.setColorAt(0.0, QColor(theme.PANEL_ALT))
        base.setColorAt(0.55, QColor(theme.SECONDARY))
        base.setColorAt(1.0, QColor(theme.BG))
        painter.fillRect(self.rect(), base)

        accent_glow = QRadialGradient(width * 0.28, 0, width * 0.52)
        c = QColor(theme.ACCENT)
        c.setAlpha(34)
        accent_glow.setColorAt(0.0, c)
        c2 = QColor(theme.ACCENT); c2.setAlpha(0)
        accent_glow.setColorAt(1.0, c2)
        painter.fillRect(self.rect(), accent_glow)

        violet = QRadialGradient(width * 0.78, 0, width * 0.42)
        v = QColor(theme.VIOLET); v.setAlpha(26)
        violet.setColorAt(0.0, v)
        v2 = QColor(theme.VIOLET); v2.setAlpha(0)
        violet.setColorAt(1.0, v2)
        painter.fillRect(self.rect(), violet)

        painter.setPen(QPen(QColor(theme.BORDER), 1))
        painter.drawLine(0, 0, width, 0)
        accent = QColor(theme.ACCENT)
        accent.setAlpha(110)
        painter.setPen(QPen(accent, 1))
        painter.drawLine(0, 0, 120, 0)
        painter.end()

    # -- volume --------------------------------------------------------------
    def _on_volume_value(self, value: int) -> None:
        self.volume.setToolTip(f"Volume: {value}%")
        self.volumeChanged.emit(value)

    # -- updates -------------------------------------------------------------
    def set_track(self, track: Track, pixmap: QPixmap | None = None) -> None:
        artist = track.display_artist
        self.eyebrow.setText("NOW PLAYING // LOCAL")
        self.title_label.setText(track.display_title)
        self.artist_label.setText(artist or "UNKNOWN ARTIST")
        self.cover.set_pixmap(pixmap)
        self.cover.setToolTip(
            f"{track.display_title} — {artist}" if artist else track.display_title
        )
        self.star_button.setEnabled(True)
        self.waveform.setEnabled(True)

    def set_cover(self, pixmap: QPixmap | None) -> None:
        self.cover.set_pixmap(pixmap)

    def set_playing(self, playing: bool) -> None:
        self.play_button.set_playing(playing)
        self.eyebrow.setText(
            "NOW PLAYING // LOCAL"
            if self.waveform.isEnabled()
            else "PLAYER // IDLE"
        )

    def set_times(self, position_ms: int, duration_ms: int) -> None:
        self.position_label.setText(format_duration(position_ms))
        self.total_label.setText(format_duration(duration_ms))

    def set_duration(self, duration_ms: int) -> None:
        self.waveform.set_duration_ms(duration_ms)
        self.total_label.setText(format_duration(duration_ms))

    def set_progress(self, ratio: float) -> None:
        self.waveform.set_progress(ratio)

    def set_shuffle(self, enabled: bool) -> None:
        self.shuffle_button.blockSignals(True)
        self.shuffle_button.setChecked(enabled)
        self.shuffle_button.blockSignals(False)

    def set_repeat(self, mode: str) -> None:
        self.repeat_button.blockSignals(True)
        self.repeat_button.setChecked(mode != "off")
        self.repeat_button.setProperty("repeatMode", mode)
        self.repeat_button.setToolTip(
            {
                "off": "Repeat: off",
                "all": "Repeat: playlist",
                "one": "Repeat: one song",
            }.get(mode, "Repeat: off")
        )
        self.repeat_button.blockSignals(False)
        self.repeat_button.update()

    def set_queue_open(self, open_: bool) -> None:
        self.queue_button.blockSignals(True)
        self.queue_button.setChecked(bool(open_))
        self.queue_button.blockSignals(False)

    def set_volume(self, value: int) -> None:
        value = max(0, min(100, int(value)))
        self.volume.set_value_silent(value)
        self.volume.setToolTip(f"Volume: {value}%")

    def set_favorite(self, favorite: bool) -> None:
        self.star_button.blockSignals(True)
        self.star_button.setChecked(favorite)
        self.star_button.setToolTip(
            "Remove from favorites" if favorite else "Add to favorites"
        )
        self.star_button.blockSignals(False)

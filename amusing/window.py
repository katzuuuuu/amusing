"""Main window: sidebar, library/playlist pages, settings and transport bar."""

from __future__ import annotations

import math
import os
import random
import shutil
from pathlib import Path

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QThreadPool, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QDesktopServices,
    QFont,
    QFontMetrics,
    QIcon,
    QImage,
    QKeySequence,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QSystemTrayIcon,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import theme
from .library import Scanner, Track, TrackCache, read_track_brief
from .metadata import AUDIO_EXTS, AUDIO_FILTER, human_size
from .pages import (
    AddTracksDialog,
    CollectionPage,
    SettingsPage,
    SmartPlaylistDialog,
    TrackInfoDialog,
)
from .paths import PLAYLIST_IMAGE_DIR, THUMB_DIR, WAVEFORM_DIR
from .cachebuilder import CacheBuilder
from .discordrpc import DiscordRpc
from .notifications import Notifier
from .player import PlaybackEngine
from .playerbar import PlayerBar
from .queuepanel import QueuePanel
from .store import Playlist, Store, smart_matches
from .thumbs import ThumbnailManager
from .watcher import LibraryWatcher
from .waveform import PeakSignals, request_peaks
from .widgets import star_path


def _directory_size(path: Path) -> int:
    total = 0
    try:
        for entry in path.rglob("*"):
            if entry.is_file():
                total += entry.stat().st_size
    except OSError:
        pass
    return total


EXPANDED_WIDTH = 236
COLLAPSED_WIDTH = 78
COVER_SIZE = 50
ROW_HEIGHT = 48
ROW_THUMB = 34
def _tile_tints(kind: str) -> tuple[str, str]:
    # Derive tile tints from current theme accent so presets stay coherent.
    accent = theme.ACCENT
    if kind == "manual":
        return theme._mix(accent, theme.BG, 0.86), theme._mix(accent, theme.BG, 0.94)
    if kind == "smart":
        return theme._mix(theme.VIOLET, theme.BG, 0.84), theme._mix(accent, theme.BG, 0.94)
    if kind == "random":
        return theme._mix(theme.INDIGO, theme.BG, 0.84), theme._mix(accent, theme.BG, 0.94)
    if kind == "folder":
        return theme._mix(theme.VIOLET, theme.BG, 0.80), theme._mix(theme.BG, "#000000", 0.20)
    return theme.PANEL_ALT, theme.PANEL
KIND_LABELS = {
    "manual": "PLAYLIST",
    "smart": "SMART",
    "random": "RANDOM",
    "folder": "FOLDER",
}


def _square_pixmap(pixmap: QPixmap, size: int) -> QPixmap:
    if pixmap.isNull():
        return pixmap
    scaled = pixmap.scaled(
        size,
        size,
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation,
    )
    x = max(0, (scaled.width() - size) // 2)
    y = max(0, (scaled.height() - size) // 2)
    return scaled.copy(x, y, size, size)


def _initials(name: str) -> str:
    words = [word for word in name.split() if word]
    letters = "".join(word[0] for word in words[:2]).upper()
    return letters or "♪"


def _paint_cover(
    painter: QPainter, rect: QRectF, playlist: Playlist, pixmap: QPixmap | None
) -> None:
    painter.save()
    painter.setClipRect(rect)
    if pixmap is not None and not pixmap.isNull():
        painter.drawPixmap(rect.toRect(), pixmap)
    else:
        start, end = _tile_tints(playlist.kind)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, QColor(start))
        gradient.setColorAt(1.0, QColor(end))
        painter.fillRect(rect, gradient)
        painter.setPen(QPen(QColor(255, 255, 255, 16), 1))
        painter.drawLine(
            QPointF(rect.left(), rect.top() + rect.height() * 0.5),
            QPointF(rect.right(), rect.top() + rect.height() * 0.5),
        )
        font = QFont(theme.FONT_FAMILY)
        font.setPixelSize(max(10, int(rect.height() * 0.24)))
        font.setWeight(QFont.Weight.DemiBold)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1)
        painter.setFont(font)
        painter.setPen(QColor(theme.TEXT_DIM))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, _initials(playlist.name))
    painter.restore()
    painter.setPen(QPen(QColor(theme.CHROME), 1))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRect(rect.adjusted(0.5, 0.5, -0.5, -0.5))


def _pin_path(center: QPointF, scale: float = 1.0) -> QPainterPath:
    cx, cy = center.x(), center.y()
    path = QPainterPath()
    path.moveTo(cx - 3.2 * scale, cy - 3.8 * scale)
    path.lineTo(cx + 3.2 * scale, cy - 3.8 * scale)
    path.lineTo(cx + 2.1 * scale, cy + 0.4 * scale)
    path.lineTo(cx, cy + 4.4 * scale)
    path.lineTo(cx - 2.1 * scale, cy + 0.4 * scale)
    path.closeSubpath()
    return path


def _paint_pin_badge(painter: QPainter, center: QPointF) -> None:
    painter.setPen(QPen(QColor(theme.ACCENT_HOVER), 1))
    painter.setBrush(QColor(theme.ACCENT))
    painter.drawRect(QRectF(center.x() - 5, center.y() - 5, 10, 10))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(theme.ON_ACCENT))
    painter.drawPath(_pin_path(center, 0.55))


class SidebarToggle(QAbstractButton):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._collapsed = True
        self._hover = False
        self.setFixedSize(24, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setToolTip("Expand sidebar")

    def set_collapsed(self, collapsed: bool) -> None:
        self._collapsed = collapsed
        self.setToolTip("Expand sidebar" if collapsed else "Collapse sidebar")
        self.update()

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        if self._hover:
            painter.fillRect(self.rect(), QColor(theme.PANEL))
        color = QColor(theme.TEXT) if self._hover else QColor(theme.MUTED)
        painter.setPen(QPen(color, 1.4))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawLine(7, 6, 7, 18)
        path = QPainterPath()
        if self._collapsed:
            path.moveTo(12, 8)
            path.lineTo(17, 12)
            path.lineTo(12, 16)
        else:
            path.moveTo(17, 8)
            path.lineTo(12, 12)
            path.lineTo(17, 16)
        painter.drawPath(path)
        painter.end()


def _paint_nav_glyph(
    painter: QPainter, kind: str, rect: QRectF, color: QColor
) -> None:
    painter.save()
    painter.translate(rect.topLeft())
    pen = QPen(color, 1.35)
    pen.setCapStyle(Qt.PenCapStyle.SquareCap)
    pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    if kind in ("all", "library"):
        for x, top, height in ((1, 3, 10), (6, 1, 14), (11, 5, 8)):
            painter.drawRect(QRectF(x, top, 2, height))
        painter.drawLine(0, 15, 14, 15)
    elif kind == "albums":
        painter.drawRect(QRectF(1, 1, 12, 13))
        painter.drawRect(QRectF(5, 5, 4, 4))
        painter.drawLine(2, 12, 12, 12)
    elif kind == "artists":
        painter.drawRect(QRectF(2, 1, 4, 4))
        painter.drawRect(QRectF(9, 1, 4, 4))
        painter.drawLine(0, 14, 0, 9)
        painter.drawLine(8, 14, 8, 9)
        painter.drawLine(0, 14, 7, 14)
        painter.drawLine(8, 14, 14, 14)
    elif kind == "favorites":
        path = star_path(7.5, 8.0, 6.2, 2.9)
        painter.drawPath(path)
    elif kind == "settings":
        for y, knob in ((3, 4.0), (8, 10.0), (13, 6.0)):
            painter.drawLine(0, y, 14, y)
            painter.setBrush(QColor(theme.PANEL))
            painter.drawRect(QRectF(knob, y - 2, 3, 4))
            painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.restore()


class SidebarNavButton(QAbstractButton):
    """Sharp navigation row with a drawn glyph, label and index."""

    def __init__(
        self,
        kind: str,
        label: str,
        index: str = "",
        compact: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.kind = kind
        self.label = label
        self.index = index
        self.compact = compact
        self._hover = False
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        if compact:
            self.setFixedSize(50, 42)
        else:
            self.setFixedHeight(40)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setToolTip(label)

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        if self.isChecked():
            gradient = QLinearGradient(rect.topLeft(), rect.topRight())
            gradient.setColorAt(0.0, QColor(theme.ACCENT_TINT))
            gradient.setColorAt(1.0, QColor(theme.VIOLET_TINT))
            painter.fillRect(rect, gradient)
            painter.fillRect(QRectF(0, 0, 2, self.height()), QColor(theme.ACCENT))
        elif self._hover:
            painter.fillRect(rect, QColor(theme.ROW_HOVER))

        if self.isChecked():
            color = QColor(theme.TEXT)
        elif self._hover:
            color = QColor(theme.TEXT)
        else:
            color = QColor(theme.MUTED)

        if self.compact:
            glyph = QRectF((self.width() - 15) / 2, (self.height() - 15) / 2, 15, 15)
            _paint_nav_glyph(painter, self.kind, glyph, color)
            if self.isChecked():
                painter.fillRect(
                    QRectF(0, self.height() - 2, self.width(), 2),
                    QColor(theme.ACCENT),
                )
            painter.end()
            return

        glyph_rect = QRectF(11, (self.height() - 15) / 2, 15, 15)
        _paint_nav_glyph(painter, self.kind, glyph_rect, color)
        painter.setFont(QFont(theme.FONT_FAMILY))
        font = painter.font()
        font.setPixelSize(10)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.2)
        font.setWeight(QFont.Weight.DemiBold if self.isChecked() else QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(color)
        painter.drawText(
            QRectF(38, 0, self.width() - 66, self.height()),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.label,
        )
        if self.index:
            idx_font = QFont(theme.FONT_FAMILY)
            idx_font.setPixelSize(9)
            painter.setFont(idx_font)
            painter.setPen(QColor(theme.ACCENT) if self.isChecked() else QColor(theme.FAINT))
            painter.drawText(
                QRectF(self.width() - 30, 0, 22, self.height()),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                self.index,
            )
        painter.end()


class PlaylistCover(QAbstractButton):
    """Square, text-free playlist entry for the collapsed sidebar."""

    def __init__(
        self,
        playlist: Playlist,
        custom: QPixmap | None,
        meta: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.playlist = playlist
        self._custom = custom
        self._fallback: QPixmap | None = None
        self._meta = meta
        self._hover = False
        self.setCheckable(True)
        self.setFixedSize(COVER_SIZE, COVER_SIZE)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._refresh_tooltip()

    def _refresh_tooltip(self) -> None:
        suffix = " · PINNED" if self.playlist.pinned else ""
        self.setToolTip(f"{self.playlist.name}\n{self._meta}{suffix}")

    def has_custom(self) -> bool:
        return self._custom is not None

    def set_fallback(self, pixmap: QPixmap | None) -> None:
        if self._custom is None:
            self._fallback = pixmap
            self.update()

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = self.width()
        height = self.height()
        image_rect = QRectF(3, 3, width - 6, height - 6)
        pixmap = self._custom if self._custom is not None else self._fallback
        _paint_cover(painter, image_rect, self.playlist, pixmap)

        if self.isChecked():
            painter.setPen(QPen(QColor(theme.ACCENT), 1.2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(QRectF(0.6, 0.6, width - 1.2, height - 1.2))
        elif self._hover:
            painter.setPen(QPen(QColor(theme.CHROME_STRONG), 1.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(QRectF(0.5, 0.5, width - 1, height - 1))

        if self.playlist.pinned:
            _paint_pin_badge(painter, QPointF(width - 8, 8))
        painter.end()


class PlaylistRow(QAbstractButton):
    """Thumbnail + name + subtitle row used in the expanded sidebar."""

    def __init__(
        self,
        playlist: Playlist,
        custom: QPixmap | None,
        meta: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.playlist = playlist
        self._custom = custom
        self._fallback: QPixmap | None = None
        self._meta = meta
        self._hover = False
        self.setCheckable(True)
        self.setFixedHeight(ROW_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        suffix = " · PINNED" if playlist.pinned else ""
        self.setToolTip(f"{playlist.name}\n{meta}{suffix}")

    def has_custom(self) -> bool:
        return self._custom is not None

    def set_fallback(self, pixmap: QPixmap | None) -> None:
        if self._custom is None:
            self._fallback = pixmap
            self.update()

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = self.width()
        outer = QRectF(0.5, 1.5, width - 1, self.height() - 3)
        if self.isChecked():
            gradient = QLinearGradient(outer.topLeft(), outer.topRight())
            gradient.setColorAt(0.0, QColor(theme.ACCENT_TINT))
            gradient.setColorAt(1.0, QColor(theme.VIOLET_TINT))
            painter.fillRect(outer, gradient)
            painter.fillRect(QRectF(0, outer.top(), 2, outer.height()), QColor(theme.ACCENT))
        elif self._hover:
            painter.fillRect(outer, QColor(theme.ROW_HOVER))

        thumb = QRectF(8, 7, ROW_THUMB, ROW_THUMB)
        pixmap = self._custom if self._custom is not None else self._fallback
        _paint_cover(painter, thumb, self.playlist, pixmap)

        x = 8 + ROW_THUMB + 10
        available = width - x - (22 if self.playlist.pinned else 9)
        font = QFont(theme.FONT_FAMILY)
        font.setPixelSize(11)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.6)
        painter.setFont(font)
        painter.setPen(QColor(theme.TEXT) if self.isChecked() else QColor(theme.TEXT_SUBTLE))
        name = QFontMetrics(font).elidedText(
            self.playlist.name, Qt.TextElideMode.ElideRight, max(10, available)
        )
        painter.drawText(
            QRectF(x, 6, available, 20),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            name,
        )

        sub_font = QFont(theme.FONT_FAMILY)
        sub_font.setPixelSize(9)
        sub_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.8)
        painter.setFont(sub_font)
        painter.setPen(QColor(theme.ACCENT) if self.isChecked() else QColor(theme.MUTED))
        meta = QFontMetrics(sub_font).elidedText(
            self._meta, Qt.TextElideMode.ElideRight, max(10, available)
        )
        painter.drawText(
            QRectF(x, 25, available, 15),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            meta,
        )

        if self.playlist.pinned:
            _paint_pin_badge(painter, QPointF(width - 13, 13))
        painter.end()


class Sidebar(QWidget):
    collectionSelected = Signal(str, str)  # kind ("all" / "playlist"), id
    settingsSelected = Signal()
    createRequested = Signal(str)  # manual / smart / folder / random
    playlistMenuRequested = Signal(str, object)
    collapsedChanged = Signal(bool)

    def __init__(
        self, thumbs: ThumbnailManager, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setObjectName("sidebar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(EXPANDED_WIDTH)
        self._thumbs = thumbs
        self._image_cache: dict[tuple[str, float], QPixmap | None] = {}
        self._playlists: list[Playlist] = []
        self._covers: dict[str, str] = {}
        self._counts: dict[str, int] = {}
        self._current = ("all", "")
        self._collapsed = False
        self._loaded = False
        self._fallback_widgets: dict[str, list[tuple[QWidget, int]]] = {}
        self._cover_widgets: dict[str, PlaylistCover] = {}
        self._row_widgets: dict[str, PlaylistRow] = {}
        self._nav_widgets: dict[str, SidebarNavButton] = {}
        self._compact_settings: SidebarNavButton | None = None

        self._root_layout = QVBoxLayout(self)
        self._root_layout.setContentsMargins(14, 18, 14, 14)
        self._root_layout.setSpacing(10)

        header = QWidget()
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(2, 0, 0, 8)
        header_layout.setSpacing(4)
        brand = QVBoxLayout()
        brand.setSpacing(2)
        self.wordmark = QLabel("AMUSING<span style=\"color:%s;\">_</span>" % theme.ACCENT)
        self.wordmark.setObjectName("wordmark")
        self.wordmark.setTextFormat(Qt.TextFormat.RichText)
        self.brand_sub = QLabel("LOCAL AUDIO SYSTEM // V2")
        self.brand_sub.setObjectName("brandSub")
        brand.addWidget(self.wordmark)
        brand.addWidget(self.brand_sub)
        self.toggle = SidebarToggle()
        self.toggle.clicked.connect(self._toggle_collapsed)
        header_layout.addLayout(brand)
        header_layout.addStretch(1)
        header_layout.addWidget(self.toggle, 0, Qt.AlignmentFlag.AlignTop)
        self._root_layout.addWidget(header)

        self.scroll = QScrollArea()
        self.scroll.setObjectName("sidebarScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.viewport().setObjectName("sidebarViewport")
        self.nav_widget = QWidget()
        self.nav_widget.setObjectName("sidebarBody")
        self.nav_layout = QVBoxLayout(self.nav_widget)
        self.nav_layout.setContentsMargins(0, 0, 0, 0)
        self.nav_layout.setSpacing(2)
        self.scroll.setWidget(self.nav_widget)
        self._root_layout.addWidget(self.scroll, 1)

        self.divider = QFrame()
        self.divider.setObjectName("sidebarDivider")
        self.divider.setFixedHeight(1)
        self._root_layout.addWidget(self.divider)

        self.settings_button = SidebarNavButton("settings", "SETTINGS", "05")
        self.settings_button.clicked.connect(
            lambda checked=False: self.settingsSelected.emit()
        )
        self._root_layout.addWidget(self.settings_button)

        self._compact_settings = SidebarNavButton(
            "settings", "SETTINGS", compact=True
        )
        self._compact_settings.clicked.connect(self.settingsSelected)
        self._root_layout.addWidget(
            self._compact_settings, 0, Qt.AlignmentFlag.AlignHCenter
        )

        self._thumbs.ready.connect(self._on_thumb_ready)
        self._apply_mode()

    # -- mode ----------------------------------------------------------------
    def is_collapsed(self) -> bool:
        return self._collapsed

    def set_collapsed(self, collapsed: bool) -> None:
        collapsed = bool(collapsed)
        if collapsed == self._collapsed and self._loaded:
            return
        self._collapsed = collapsed
        self._apply_mode()

    def _toggle_collapsed(self) -> None:
        self._collapsed = not self._collapsed
        self._apply_mode()
        self.collapsedChanged.emit(self._collapsed)

    def refresh_accent(self) -> None:
        self._apply_mode()

    def _apply_mode(self) -> None:
        collapsed = self._collapsed
        self.setFixedWidth(COLLAPSED_WIDTH if collapsed else EXPANDED_WIDTH)
        self._root_layout.setContentsMargins(
            *((10, 16, 10, 12) if collapsed else (14, 18, 14, 14))
        )
        wordmark = "A" if collapsed else "AMUSING"
        self.wordmark.setText(
            f'{wordmark}<span style="color:{theme.ACCENT};">_</span>'
        )
        self.brand_sub.setVisible(not collapsed)
        self.toggle.set_collapsed(collapsed)
        self.settings_button.setVisible(not collapsed)
        self.divider.setVisible(not collapsed)
        if self._compact_settings is not None:
            self._compact_settings.setVisible(collapsed)
        if self._loaded:
            self._rebuild()

    # -- building ------------------------------------------------------------
    def _meta(self, playlist: Playlist) -> str:
        label = KIND_LABELS.get(playlist.kind, "PLAYLIST")
        count = self._counts.get(playlist.id)
        if count is None:
            return label
        noun = "TRACK" if count == 1 else "TRACKS"
        return f"{label} // {count:02d} {noun}"

    def _clear_nav(self) -> None:
        self._cover_widgets.clear()
        self._row_widgets.clear()
        self._fallback_widgets.clear()
        self._nav_widgets.clear()
        while self.nav_layout.count():
            item = self.nav_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

    def _add_nav_button(
        self, kind: str, label: str, index: str = "", compact: bool = False
    ) -> SidebarNavButton:
        button = SidebarNavButton(kind, label, index, compact)
        button.clicked.connect(
            lambda checked=False, kind=kind: self.collectionSelected.emit(kind, "")
        )
        self._nav_widgets[kind] = button
        if compact:
            self.nav_layout.addWidget(
                button, 0, Qt.AlignmentFlag.AlignHCenter
            )
        else:
            self.nav_layout.addWidget(button)
        return button

    def _build_primary(self, compact: bool) -> None:
        for kind, label, index in (
            ("all", "LIBRARY", "01"),
            ("albums", "ALBUMS", "02"),
            ("artists", "ARTISTS", "03"),
            ("favorites", "FAVORITES", "04"),
        ):
            self._add_nav_button(kind, label, index, compact)

    def _add_rule(self) -> None:
        rule = QFrame()
        rule.setObjectName("sidebarDivider")
        rule.setFixedHeight(1)
        self.nav_layout.addSpacing(8)
        self.nav_layout.addWidget(rule)
        self.nav_layout.addSpacing(4)

    def _add_section(self, title: str, kind: str | None) -> None:
        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(8, 12, 2, 2)
        row_layout.setSpacing(4)
        caption = QLabel(title)
        caption.setObjectName("sectionTitle")
        row_layout.addWidget(caption)
        row_layout.addStretch(1)
        if kind is not None:
            plus = QToolButton()
            plus.setObjectName("plus")
            plus.setText("+")
            plus.setFixedSize(22, 22)
            plus.setCursor(Qt.CursorShape.PointingHandCursor)
            if kind == "manual":
                plus.setToolTip("New playlist: manual, smart, random or folder")
                menu = QMenu(plus)
                for label, new_kind in (
                    ("New playlist", "manual"),
                    ("New smart playlist", "smart"),
                    ("New random playlist", "random"),
                    ("New folder playlist", "folder"),
                ):
                    action = menu.addAction(label)
                    action.triggered.connect(
                        lambda checked=False, new_kind=new_kind: self.createRequested.emit(
                            new_kind
                        )
                    )
                plus.setMenu(menu)
                plus.setPopupMode(
                    QToolButton.ToolButtonPopupMode.InstantPopup
                )
            else:
                plus.setToolTip(f"New {title.lower()}")
                plus.clicked.connect(
                    lambda checked=False, kind=kind: self.createRequested.emit(kind)
                )
            row_layout.addWidget(plus)
        self.nav_layout.addWidget(row)

    def _add_empty(self) -> None:
        label = QLabel("NO PLAYLISTS YET")
        label.setObjectName("sidebarEmpty")
        self.nav_layout.addWidget(label)

    def _custom_image(self, playlist: Playlist) -> QPixmap | None:
        path = playlist.image
        if not path:
            return None
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            return None
        key = (path, mtime)
        if key in self._image_cache:
            return self._image_cache[key]
        pixmap = QPixmap(path)
        value = (
            None
            if pixmap.isNull()
            else _square_pixmap(pixmap, COVER_SIZE)
        )
        if len(self._image_cache) > 128:
            self._image_cache.clear()
        self._image_cache[key] = value
        return value

    def _connect_playlist_widget(self, widget: QAbstractButton, playlist: Playlist) -> None:
        widget.clicked.connect(
            lambda checked=False, playlist_id=playlist.id: self.collectionSelected.emit(
                "playlist", playlist_id
            )
        )
        widget.customContextMenuRequested.connect(
            lambda pos, widget=widget, playlist=playlist: self.playlistMenuRequested.emit(
                playlist.id, widget.mapToGlobal(pos)
            )
        )

    def _register_fallback(
        self, widget: QWidget, playlist: Playlist, size: int
    ) -> None:
        path = self._covers.get(playlist.id, "")
        if not path or widget.has_custom():
            return
        if self._thumbs.known(path):
            image = self._thumbs.peek(path)
            if image is not None:
                widget.set_fallback(_square_pixmap(QPixmap.fromImage(image), size))
        else:
            self._thumbs.request(path)
            self._fallback_widgets.setdefault(path, []).append((widget, size))

    def _on_thumb_ready(self, path: str, image: QImage) -> None:
        entries = self._fallback_widgets.pop(path, [])
        if image.isNull() or not entries:
            return
        for widget, size in entries:
            try:
                widget.set_fallback(_square_pixmap(QPixmap.fromImage(image), size))
            except RuntimeError:
                continue

    def _compact_plus(self) -> QToolButton:
        button = QToolButton()
        button.setObjectName("compactPlus")
        button.setText("+")
        button.setFixedSize(COVER_SIZE, COVER_SIZE)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setToolTip("New playlist")
        menu = QMenu(button)
        for label, kind in (
            ("New playlist", "manual"),
            ("New smart playlist", "smart"),
            ("New random playlist", "random"),
            ("New folder playlist", "folder"),
        ):
            action = menu.addAction(label)
            action.triggered.connect(
                lambda checked=False, kind=kind: self.createRequested.emit(kind)
            )
        button.setMenu(menu)
        button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        return button

    def _build_collapsed(self) -> None:
        self._build_primary(True)
        self._add_rule()
        container = QWidget()
        column = QVBoxLayout(container)
        column.setContentsMargins(0, 2, 0, 4)
        column.setSpacing(6)
        ordered = [p for p in self._playlists if p.pinned] + [
            p for p in self._playlists if not p.pinned
        ]
        for playlist in ordered:
            widget = PlaylistCover(
                playlist, self._custom_image(playlist), self._meta(playlist)
            )
            self._connect_playlist_widget(widget, playlist)
            self._cover_widgets[playlist.id] = widget
            self._register_fallback(widget, playlist, COVER_SIZE)
            column.addWidget(widget, 0, Qt.AlignmentFlag.AlignHCenter)
        column.addWidget(self._compact_plus(), 0, Qt.AlignmentFlag.AlignHCenter)
        column.addStretch(1)
        self.nav_layout.addWidget(container)

    def _build_expanded(self) -> None:
        self._build_primary(False)
        self._add_rule()

        pinned = [playlist for playlist in self._playlists if playlist.pinned]
        if pinned:
            self._add_section("PINNED", None)
            self._add_rows(pinned)

        for kind, title in (
            ("manual", "PLAYLISTS"),
            ("smart", "SMART PLAYLISTS"),
            ("random", "RANDOM"),
            ("folder", "FOLDERS"),
        ):
            entries = [
                playlist
                for playlist in self._playlists
                if playlist.kind == kind and not playlist.pinned
            ]
            if not entries and kind != "manual":
                continue
            self._add_section(title, kind)
            if entries:
                self._add_rows(entries)
            else:
                self._add_empty()

    def _add_rows(self, entries: list[Playlist]) -> None:
        container = QWidget()
        column = QVBoxLayout(container)
        column.setContentsMargins(0, 0, 0, 4)
        column.setSpacing(1)
        for playlist in entries:
            widget = PlaylistRow(
                playlist, self._custom_image(playlist), self._meta(playlist)
            )
            self._connect_playlist_widget(widget, playlist)
            self._row_widgets[playlist.id] = widget
            self._register_fallback(widget, playlist, ROW_THUMB)
            column.addWidget(widget)
        self.nav_layout.addWidget(container)

    def _rebuild(self) -> None:
        self._clear_nav()
        if self._collapsed:
            self._build_collapsed()
        else:
            self._build_expanded()
        self.nav_layout.addStretch(1)
        self.set_current(*self._current)

    def refresh(
        self,
        playlists: list[Playlist],
        covers: dict[str, str] | None = None,
        counts: dict[str, int] | None = None,
        current_kind: str = "all",
        current_id: str = "",
    ) -> None:
        self._playlists = list(playlists)
        self._covers = dict(covers or {})
        self._counts = dict(counts or {})
        self._current = (current_kind, current_id)
        self._loaded = True
        self._rebuild()

    def set_current(self, kind: str, playlist_id: str = "") -> None:
        self._current = (kind, playlist_id)
        for nav_kind, widget in self._nav_widgets.items():
            widget.setChecked(kind == nav_kind)
        if self._compact_settings is not None:
            self._compact_settings.setChecked(kind == "settings")
        self.settings_button.setChecked(kind == "settings")
        for playlist_key, widget in self._cover_widgets.items():
            widget.setChecked(kind == "playlist" and playlist_key == playlist_id)
        for playlist_key, widget in self._row_widgets.items():
            widget.setChecked(kind == "playlist" and playlist_key == playlist_id)





class Backdrop(QWidget):
    """Atmospheric base layer behind the library and player."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._image = QPixmap()
        self._image_path = ""
        self._image_enabled = False
        self._image_opacity = 35

    def set_background(self, path: str, enabled: bool, opacity: int) -> tuple[bool, str]:
        path = str(path or "")
        self._image_path = path
        self._image_enabled = bool(enabled)
        self._image_opacity = max(0, min(90, int(opacity)))
        self._image = QPixmap()
        error = ""
        if path and enabled:
            pixmap = QPixmap(path)
            if pixmap.isNull():
                error = f"Background image could not be loaded: {path}"
            else:
                self._image = pixmap
        self.update()
        return (not error, error)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        width = self.width()
        height = self.height()
        painter.fillRect(self.rect(), QColor(theme.BG))

        if self._image_enabled and not self._image.isNull() and width > 0 and height > 0:
            source = self._image
            scale = max(width / source.width(), height / source.height())
            target = QRectF(0, 0, source.width() * scale, source.height() * scale)
            target.moveCenter(QRectF(0, 0, width, height).center())
            painter.setOpacity(1.0)
            painter.drawPixmap(target, source, QRectF(source.rect()))
            dim = QColor(theme.BG)
            dim.setAlpha(max(0, min(255, int(self._image_opacity * 2.55))))
            painter.fillRect(self.rect(), dim)

        accent_glow = QRadialGradient(width * 0.72, -height * 0.10, width * 0.72)
        c = QColor(theme.ACCENT); c.setAlpha(44)
        c_mid = QColor(theme.INDIGO); c_mid.setAlpha(18)
        c_end = QColor(theme.BG); c_end.setAlpha(0)
        accent_glow.setColorAt(0.0, c)
        accent_glow.setColorAt(0.45, c_mid)
        accent_glow.setColorAt(1.0, c_end)
        painter.fillRect(self.rect(), accent_glow)

        violet = QRadialGradient(width * 0.08, height * 0.92, width * 0.58)
        v = QColor(theme.VIOLET); v.setAlpha(30)
        v_mid = QColor(theme.INDIGO); v_mid.setAlpha(10)
        v_end = QColor(theme.BG); v_end.setAlpha(0)
        violet.setColorAt(0.0, v)
        violet.setColorAt(0.55, v_mid)
        violet.setColorAt(1.0, v_end)
        painter.fillRect(self.rect(), violet)

        scan = QLinearGradient(0, 0, 0, height)
        top = QColor(theme.SECONDARY); top.setAlpha(0)
        bot = QColor(theme.BG); bot.setAlpha(140)
        scan.setColorAt(0.0, top)
        scan.setColorAt(0.78, top)
        scan.setColorAt(1.0, bot)
        painter.fillRect(self.rect(), scan)
        painter.end()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("amusing")
        self.resize(1440, 900)
        self.setMinimumSize(1120, 720)
        self.setAcceptDrops(True)

        self.store = Store()
        theme.init_font()
        accent = theme.normalize_hex(
            str(self.store.settings.get("accent", theme.DEFAULT_ACCENT))
        )
        theme.set_accent(accent or theme.DEFAULT_ACCENT)
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(theme.STYLESHEET)
        self.cache = TrackCache()
        self.library: list[Track] = (
            self.cache.tracks_under(self.store.sources) if self.store.sources else []
        )
        self._index: dict[str, Track] = {t.path: t for t in self.library}
        self._folder_tracks: dict[str, list[Track]] = {}
        self._folder_pending: set[str] = set()
        self._folder_counts: dict[str, int] = {}
        self._library_scanning = False
        self._library_scan_count = 0
        self._library_scan_token: int | None = None
        self._scan_kinds: dict[int, tuple] = {}
        self._current_view = ("all", "")
        self._filter_return: tuple[str, str] | None = None
        self._last_dir = str(Path.home() / "Music")
        if not Path(self._last_dir).is_dir():
            self._last_dir = str(Path.home())

        self.thumbs = ThumbnailManager(self)
        self.scanner = Scanner(self.cache, self)
        self.engine = PlaybackEngine(self)

        self._peak_signals = PeakSignals(self)
        self._peak_signals.loaded.connect(self._on_peaks_loaded)
        self._peak_signals.failed.connect(self._on_peaks_failed)

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(600)
        self._save_timer.timeout.connect(self.store.save)

        self.watcher = LibraryWatcher(self)
        self.watcher.changed.connect(self._on_library_changed)
        self.watcher.set_sources(self.store.sources)
        self.watcher.set_enabled(bool(self.store.settings.get("watchLibrary", True)))
        self._watch_rescan_pending = False

        self.cache_builder = CacheBuilder(self)
        self.cache_builder.progress.connect(self._on_cache_build_progress)
        self.cache_builder.finished.connect(self._on_cache_build_finished)
        self.cache_builder.runningChanged.connect(self._on_cache_build_running_changed)
        self.cache_builder.pausedChanged.connect(self._on_cache_build_paused_changed)

        self._build_ui()
        self.notifier = Notifier(self)
        self._tray_hidden = False
        self._tray_icon: QSystemTrayIcon | None = None
        self._tray_menu: QMenu | None = None
        self._tray_available = False
        self._really_quitting = False
        self._wire()
        self._restore_settings()
        self._refresh_sidebar()
        self.show_all_music()
        self._init_tray()
        self._refresh_settings()
        self.discord_rpc = DiscordRpc(str(self.store.settings.get("discordRpcClientId") or ""), self)
        self.discord_rpc.set_enabled(bool(self.store.settings.get("discordRpc", False)))
        self._sync_discord_rpc(force=True)
        self.mpris = None
        self._init_mpris()

        if self.store.sources:
            self.start_library_scan()

    def _init_mpris(self) -> None:
        try:
            from .mpris import MprisController
        except Exception:
            return
        self.mpris = MprisController(self)

    # -- construction --------------------------------------------------------
    def _build_ui(self) -> None:
        central = Backdrop()
        self._backdrop = central
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.sidebar = Sidebar(self.thumbs)
        body.addWidget(self.sidebar)

        self.stack = QStackedWidget()
        self.collection_page = CollectionPage(self.thumbs)
        self.settings_page = SettingsPage()
        self.stack.addWidget(self.collection_page)
        self.stack.addWidget(self.settings_page)
        body.addWidget(self.stack, 1)

        self.queue_panel = QueuePanel()
        self.queue_panel.setVisible(False)
        body.addWidget(self.queue_panel, 0)
        layout.addLayout(body, 1)

        self.player_bar = PlayerBar()
        layout.addWidget(self.player_bar)
        self.setCentralWidget(central)

    def _wire(self) -> None:
        self.sidebar.collectionSelected.connect(self._on_collection_selected)
        self.sidebar.settingsSelected.connect(self.show_settings)
        self.sidebar.createRequested.connect(self._create_playlist)
        self.sidebar.playlistMenuRequested.connect(self._playlist_menu)
        self.sidebar.collapsedChanged.connect(self._on_sidebar_collapsed)

        self.collection_page.addTracksRequested.connect(self._add_tracks_to_current)
        self.collection_page.editRulesRequested.connect(self._edit_current_smart)
        self.collection_page.rerollRequested.connect(self._reroll_current_random)
        self.collection_page.rescanRequested.connect(self._rescan_current_folder)
        self.collection_page.backRequested.connect(self._back_from_filter)
        self.collection_page.playAllRequested.connect(self._play_all)
        self.collection_page.shuffleAllRequested.connect(self._shuffle_page)
        self.collection_page.trackPlayRequested.connect(self._play_page)
        self.collection_page.trackMenuRequested.connect(self._track_menu)

        self.settings_page.addSourceRequested.connect(self._add_source)
        self.settings_page.removeSourceRequested.connect(self._remove_source)
        self.settings_page.rescanRequested.connect(self.start_library_scan)
        self.settings_page.clearCacheRequested.connect(self._clear_cache)
        self.settings_page.accentChangeRequested.connect(self._on_accent_change)
        self.settings_page.backgroundImageRequested.connect(self._choose_background_image)
        self.settings_page.backgroundClearRequested.connect(self._clear_background_image)
        self.settings_page.backgroundEnabledChanged.connect(self._set_background_enabled)
        self.settings_page.backgroundOpacityChanged.connect(self._set_background_opacity)
        self.settings_page.watchLibraryChanged.connect(self._set_watch_library)
        self.settings_page.autoCacheOnScanChanged.connect(self._set_auto_cache_on_scan)
        self.settings_page.buildCacheRequested.connect(self._build_cache)
        self.settings_page.pauseCacheRequested.connect(self._pause_cache_build)
        self.settings_page.resumeCacheRequested.connect(self._resume_cache_build)
        self.settings_page.cancelCacheRequested.connect(self._cancel_cache_build)
        self.settings_page.closeToTrayChanged.connect(self._set_close_to_tray)
        self.settings_page.discordRpcChanged.connect(self._set_discord_rpc_enabled)
        self.settings_page.discordRpcClientIdChanged.connect(self._set_discord_rpc_client_id)
        self.settings_page.saveThemeRequested.connect(self._save_theme_preset)
        self.settings_page.applyThemeRequested.connect(self._apply_theme_preset)
        self.settings_page.deleteThemeRequested.connect(self._delete_theme_preset)

        self.scanner.progress.connect(self._on_scan_progress)
        self.scanner.finished.connect(self._on_scan_finished)
        self.scanner.failed.connect(self._on_scan_failed)

        self.player_bar.togglePlay.connect(self._toggle_playback)
        self.player_bar.nextRequested.connect(lambda: self.engine.next(manual=True))
        self.player_bar.prevRequested.connect(self.engine.previous)
        self.player_bar.shuffleToggled.connect(self._on_shuffle)
        self.player_bar.shuffleNowRequested.connect(self._shuffle_now)
        self.player_bar.repeatClicked.connect(self._cycle_repeat)
        self.player_bar.seekRequested.connect(self.engine.seek_ratio)
        self.player_bar.volumeChanged.connect(self._on_volume)
        self.player_bar.favoriteToggled.connect(self._toggle_current_favorite)
        self.player_bar.queueToggled.connect(self._toggle_queue_panel)

        self.engine.trackChanged.connect(lambda _t: self._sync_tray_state())
        self.engine.player.playbackStateChanged.connect(lambda _s: self._sync_tray_state())
        self.engine.trackChanged.connect(lambda _t: self._sync_discord_rpc())
        self.engine.playingChanged.connect(lambda _p: self._sync_discord_rpc())
        self.engine.durationChanged.connect(lambda _d: self._sync_discord_rpc())
        self.engine.seeked.connect(lambda _p: self._sync_discord_rpc(force=True))

        self.queue_panel.playRequested.connect(self.engine.play_up_next_index)
        self.queue_panel.removeRequested.connect(self.engine.remove_up_next)
        self.queue_panel.moveRequested.connect(self.engine.move_up_next)
        self.queue_panel.clearRequested.connect(self.engine.clear_up_next)
        self.queue_panel.modeChanged.connect(self._refresh_queue_panel)
        self.engine.queueChanged.connect(self._refresh_queue_panel)

        self.engine.trackChanged.connect(self._on_track_changed)
        self.engine.playingChanged.connect(self.player_bar.set_playing)
        self.engine.positionChanged.connect(self._on_position)
        self.engine.durationChanged.connect(self._on_duration)
        self.engine.error.connect(self._show_error)

        self.thumbs.ready.connect(self._on_thumb_ready)
        self._refresh_queue_panel()

        QShortcut(QKeySequence(Qt.Key.Key_Space), self, activated=self._toggle_playback)
        QShortcut(
            QKeySequence(QKeySequence.StandardKey.Open), self, activated=self.open_files
        )
        QShortcut(
            QKeySequence(Qt.Key.Key_Left), self, activated=lambda: self._skip(-5000)
        )
        QShortcut(
            QKeySequence(Qt.Key.Key_Right), self, activated=lambda: self._skip(5000)
        )
        QShortcut(
            QKeySequence(Qt.KeyboardModifier.ShiftModifier | Qt.Key.Key_Left),
            self,
            activated=lambda: self._skip(-30000),
        )
        QShortcut(
            QKeySequence(Qt.KeyboardModifier.ShiftModifier | Qt.Key.Key_Right),
            self,
            activated=lambda: self._skip(30000),
        )
        QShortcut(
            QKeySequence(QKeySequence.StandardKey.Find),
            self,
            activated=self._focus_search,
        )
        QShortcut(
            QKeySequence(Qt.Key.Key_Escape), self, activated=self._clear_search
        )

    def _focus_search(self) -> None:
        if self.stack.currentWidget() is self.collection_page:
            self.collection_page.search.setFocus()
            self.collection_page.search.selectAll()

    def _clear_search(self) -> None:
        if self.stack.currentWidget() is self.collection_page:
            if self.collection_page.search.text():
                self.collection_page.search.clear()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Up:
            self._nudge_volume(5)
            return
        if event.key() == Qt.Key.Key_Down:
            self._nudge_volume(-5)
            return
        super().keyPressEvent(event)

    def _restore_settings(self) -> None:
        settings = self.store.settings
        self.engine.set_shuffle(bool(settings.get("shuffle")))
        self.engine.set_repeat(str(settings.get("repeat", "off")))
        volume = int(settings.get("volume", 75))
        self.engine.set_volume(volume)
        self.player_bar.set_volume(volume)
        self.player_bar.set_shuffle(self.engine.shuffle)
        self.player_bar.set_repeat(self.engine.repeat)
        self.sidebar.set_collapsed(bool(settings.get("sidebarCollapsed", False)))

    def _on_sidebar_collapsed(self, collapsed: bool) -> None:
        self.store.settings["sidebarCollapsed"] = bool(collapsed)
        self.store.save()

    # -- navigation ----------------------------------------------------------
    def _refresh_sidebar(self) -> None:
        kind, playlist_id = self._current_view
        sidebar_kind = kind
        if kind == "album":
            sidebar_kind = "albums"
        elif kind == "artist":
            sidebar_kind = "artists"
        elif kind not in ("all", "albums", "artists", "favorites", "settings"):
            sidebar_kind = "playlist"
        sidebar_id = playlist_id if kind == "playlist" else ""
        self.sidebar.refresh(
            self.store.playlists,
            self._playlist_covers(),
            self._playlist_counts(),
            sidebar_kind,
            sidebar_id,
        )

    def _playlist_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for playlist in self.store.playlists:
            if playlist.kind == "smart":
                counts[playlist.id] = len(self._smart_tracks(playlist))
            elif playlist.kind == "folder":
                tracks = self._folder_tracks.get(playlist.folder)
                if tracks is not None:
                    counts[playlist.id] = len(tracks)
                elif playlist.id in self._folder_counts:
                    counts[playlist.id] = self._folder_counts[playlist.id]
            else:
                counts[playlist.id] = len(self._resolve_paths(playlist.tracks))
        return counts

    def _playlist_covers(self) -> dict[str, str]:
        covers: dict[str, str] = {}
        for playlist in self.store.playlists:
            path = ""
            if playlist.kind in ("manual", "random"):
                for candidate in playlist.tracks:
                    if os.path.isfile(candidate):
                        path = candidate
                        break
            elif playlist.kind == "smart":
                matches = self._smart_tracks(playlist)
                if matches:
                    path = matches[0].path
            elif playlist.kind == "folder":
                tracks = self._folder_tracks.get(playlist.folder) or []
                if tracks:
                    path = tracks[0].path
            if path:
                covers[playlist.id] = path
        return covers

    def _refresh_settings(self) -> None:
        self.settings_page.set_accent(self.store.settings["accent"])
        self.settings_page.set_sources(self.store.sources)
        self.settings_page.set_library_count(len(self.library))
        self.settings_page.set_cache_size(self._cache_size_text())
        self.settings_page.set_watch_library(bool(self.store.settings.get("watchLibrary", True)))
        self.settings_page.set_auto_cache_on_scan(bool(self.store.settings.get("autoCacheOnScan", False)))
        self.settings_page.set_close_to_tray(
            bool(self.store.settings.get("closeToTray", True)),
            available=bool(getattr(self, "_tray_available", False)),
        )
        self.settings_page.set_discord_rpc(
            bool(self.store.settings.get("discordRpc", False)),
            str(self.store.settings.get("discordRpcClientId") or ""),
        )
        self._refresh_theme_presets()
        self._sync_cache_build_ui()
        self._sync_background_settings()

    def _sync_background_settings(self) -> None:
        path = str(self.store.settings.get("backgroundImage", "") or "")
        enabled = bool(self.store.settings.get("backgroundEnabled", False))
        opacity = int(self.store.settings.get("backgroundOpacity", 35) or 0)
        ok, error = self._backdrop.set_background(path, enabled, opacity)
        if not ok:
            self.settings_page.set_background_status(error)
        elif path and enabled:
            self.settings_page.set_background_status("")
        elif path and not Path(path).exists() and enabled:
            self.settings_page.set_background_status(
                f"Background image is missing: {path}"
            )
        else:
            self.settings_page.set_background_status("")
        self.settings_page.set_background(path, enabled, opacity)

    def _choose_background_image(self) -> None:
        start = str(self.store.settings.get("backgroundImage") or "") or str(
            Path.home() / "Pictures"
        )
        if not Path(start).exists():
            start = str(Path.home())
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Choose background image",
            start,
            "Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif);;All files (*)",
        )
        if not path:
            return
        self.store.settings["backgroundImage"] = path
        self.store.settings["backgroundEnabled"] = True
        self.store.save()
        self._sync_background_settings()

    def _clear_background_image(self) -> None:
        self.store.settings["backgroundImage"] = ""
        self.store.settings["backgroundEnabled"] = False
        self.store.save()
        self._sync_background_settings()

    def _set_background_enabled(self, enabled: bool) -> None:
        if enabled and not str(self.store.settings.get("backgroundImage") or ""):
            self.settings_page.set_background(False, "", int(self.store.settings.get("backgroundOpacity", 35)))
            self.settings_page.set_background_status("Choose an image before enabling the background.")
            return
        self.store.settings["backgroundEnabled"] = bool(enabled)
        self.store.save()
        self._sync_background_settings()

    def _set_background_opacity(self, value: int) -> None:
        self.store.settings["backgroundOpacity"] = max(0, min(90, int(value)))
        self.settings_page.set_background(
            str(self.store.settings.get("backgroundImage") or ""),
            bool(self.store.settings.get("backgroundEnabled", False)),
            int(self.store.settings["backgroundOpacity"]),
        )
        self._save_timer.start()
        self._sync_background_settings()

    def _set_watch_library(self, enabled: bool) -> None:
        enabled = bool(enabled)
        self.store.settings["watchLibrary"] = enabled
        self.store.save()
        self.watcher.set_enabled(enabled)
        if enabled:
            self.watcher.set_sources(self.store.sources)

    def _set_auto_cache_on_scan(self, enabled: bool) -> None:
        self.store.settings["autoCacheOnScan"] = bool(enabled)
        self.store.save()
        self._sync_cache_build_ui()

    def _on_accent_change(self, accent: str) -> None:
        normalized = theme.set_accent(accent)
        if normalized is None:
            return
        self.store.settings["accent"] = normalized
        self.store.save()
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(theme.STYLESHEET)
            for widget in app.allWidgets():
                widget.update()
        self.sidebar.refresh_accent()
        self.collection_page.refresh_accent()
        self.settings_page.set_accent(normalized)
        # Keep table selection/placeholder colors in sync with the active theme.
        if hasattr(self.collection_page, "table") and hasattr(self.collection_page.table, "refresh_theme"):
            self.collection_page.table.refresh_theme()

    def _cache_size_text(self) -> str:
        return human_size(_directory_size(WAVEFORM_DIR) + _directory_size(THUMB_DIR))

    def show_all_music(self) -> None:
        self._show_library_view("all", "LIBRARY")

    def show_albums(self) -> None:
        self._show_library_view("albums", "ALBUMS")

    def show_artists(self) -> None:
        self._show_library_view("artists", "ARTISTS")

    def show_favorites(self) -> None:
        self._show_library_view("favorites", "FAVORITES")

    def _favorite_paths(self) -> list[str]:
        favorites = self.store.settings.get("favorites", [])
        return favorites if isinstance(favorites, list) else []

    def _is_favorite(self, path: str) -> bool:
        return path in self._favorite_paths()

    def _view_tracks(self, kind: str) -> list[Track]:
        if kind == "albums":
            return sorted(
                self.library,
                key=lambda track: (
                    (track.album or "~").casefold(),
                    track.display_artist.casefold(),
                    track.path.casefold(),
                ),
            )
        if kind == "artists":
            return sorted(
                self.library,
                key=lambda track: (
                    track.display_artist.casefold(),
                    (track.album or "~").casefold(),
                    track.path.casefold(),
                ),
            )
        if kind == "favorites":
            favorites = self._favorite_paths()
            order = {path: index for index, path in enumerate(favorites)}
            return sorted(
                (track for track in self.library if track.path in order),
                key=lambda track: order.get(track.path, len(order)),
            )
        return list(self.library)

    @staticmethod
    def _track_order(track: Track) -> tuple[str, str, str]:
        return (
            (track.disc or "0").zfill(3),
            (track.track or "0").zfill(4),
            track.display_title.casefold(),
        )

    def _filtered_tracks(self, mode: str, name: str) -> list[Track]:
        needle = name.casefold()
        if mode == "album":
            tracks = [
                track for track in self.library if (track.album or "").casefold() == needle
            ]
            return sorted(tracks, key=self._track_order)
        if mode == "artist":
            tracks = [
                track
                for track in self.library
                if track.display_artist.casefold() == needle
            ]
            return sorted(
                tracks,
                key=lambda track: (
                    (track.album or "~").casefold(),
                    *self._track_order(track),
                ),
            )
        return []

    _VIEW_TITLES = {
        "all": "LIBRARY",
        "albums": "ALBUMS",
        "artists": "ARTISTS",
        "favorites": "FAVORITES",
    }

    def _show_library_view(self, kind: str, title: str) -> None:
        self._current_view = (kind, "")
        self._filter_return = None
        self.stack.setCurrentWidget(self.collection_page)
        self.collection_page.configure(kind, title)
        self._show_tracks(self._view_tracks(kind))
        self.collection_page.table.scrollToTop()
        self.sidebar.set_current(kind)
        self._sync_note()

    def show_album(self, album: str) -> None:
        if not album.strip():
            return
        self._open_filter("album", album)

    def show_artist(self, artist: str) -> None:
        if not artist.strip():
            return
        self._open_filter("artist", artist)

    def _open_filter(self, mode: str, name: str) -> None:
        if self._filter_return is None and self._current_view[0] not in (
            "album",
            "artist",
        ):
            self._filter_return = self._current_view
        self._current_view = (mode, name)
        self.stack.setCurrentWidget(self.collection_page)
        self.collection_page.configure(mode, name)
        self._show_tracks(self._filtered_tracks(mode, name))
        self.collection_page.table.scrollToTop()
        self.sidebar.set_current("albums" if mode == "album" else "artists")
        self._sync_note()

    def _back_from_filter(self) -> None:
        previous = self._filter_return
        self._filter_return = None
        if previous is None:
            self.show_all_music()
            return
        kind, identifier = previous
        if kind == "playlist":
            self.open_playlist(identifier)
            return
        if kind in self._VIEW_TITLES:
            self._show_library_view(kind, self._VIEW_TITLES[kind])
            return
        if kind in ("album", "artist"):
            self._current_view = (kind, identifier)
            self.stack.setCurrentWidget(self.collection_page)
            self.collection_page.configure(kind, identifier)
            self._show_tracks(self._filtered_tracks(kind, identifier))
            self.collection_page.table.scrollToTop()
            self.sidebar.set_current("albums" if kind == "album" else "artists")
            return
        self.show_all_music()

    def _refresh_current_library_view(self) -> None:
        kind, identifier = self._current_view
        if kind in ("all", "albums", "artists", "favorites"):
            self._show_tracks(self._view_tracks(kind))
        elif kind in ("album", "artist"):
            self._show_tracks(self._filtered_tracks(kind, identifier))

    def show_settings(self) -> None:
        self._current_view = ("settings", "")
        self.stack.setCurrentWidget(self.settings_page)
        self.sidebar.set_current("settings")
        self._refresh_settings()
        self.settings_page.set_scan_status(
            f"SCANNING LIBRARY // {self._library_scan_count} TRACKS"
            if self._library_scanning
            else ""
        )

    def _on_collection_selected(self, kind: str, playlist_id: str) -> None:
        if kind == "all":
            self.show_all_music()
        elif kind == "albums":
            self.show_albums()
        elif kind == "artists":
            self.show_artists()
        elif kind == "favorites":
            self.show_favorites()
        elif kind == "playlist":
            self.open_playlist(playlist_id)

    def open_playlist(self, playlist_id: str) -> None:
        playlist = self.store.playlist(playlist_id)
        if playlist is None:
            self.show_all_music()
            return

        self._current_view = ("playlist", playlist_id)
        self.stack.setCurrentWidget(self.collection_page)
        self.collection_page.configure(playlist.kind, playlist.name, playlist.id)
        self.sidebar.set_current("playlist", playlist_id)
        self._set_playlist_tracks(playlist)
        self.collection_page.table.scrollToTop()
        self._sync_note()

    def _set_playlist_tracks(self, playlist: Playlist) -> None:
        playing = self.engine.current.path if self.engine.current else ""
        if playlist.kind == "manual":
            self._show_tracks(self._resolve_paths(playlist.tracks))
        elif playlist.kind == "smart":
            self.collection_page.set_tracks(self._smart_tracks(playlist), playing)
        elif playlist.kind == "random":
            tracks = self._resolve_paths(playlist.tracks)
            if not tracks and self.library:
                self._fill_random(playlist)
                tracks = self._resolve_paths(playlist.tracks)
            self.collection_page.set_tracks(tracks, playing)
        elif playlist.folder in self._folder_tracks:
            self.collection_page.set_tracks(self._folder_tracks[playlist.folder], playing)
        else:
            self.collection_page.set_tracks([], playing)
            self._start_folder_scan(playlist)

    def _show_tracks(self, tracks: list[Track]) -> None:
        playing = self.engine.current.path if self.engine.current else ""
        self.collection_page.set_tracks(tracks, playing)

    # -- playlist helpers ----------------------------------------------------
    def _smart_tracks(self, playlist: Playlist) -> list[Track]:
        return [
            track
            for track in self.library
            if smart_matches(track, playlist.rules, playlist.match)
        ]

    def _resolve_paths(self, paths: list[str]) -> list[Track]:
        tracks: list[Track] = []
        seen: set[str] = set()
        for path in paths:
            if path in seen:
                continue
            track = self._index.get(path) or self.cache.track(path)
            if track is not None:
                tracks.append(track)
                seen.add(path)
        return tracks

    def _current_playlist(self) -> Playlist | None:
        if self._current_view[0] != "playlist":
            return None
        return self.store.playlist(self._current_view[1])

    def _fill_random(self, playlist: Playlist) -> None:
        count = min(max(1, int(playlist.limit or 30)), len(self.library))
        picks = random.sample(self.library, count) if count and self.library else []
        playlist.tracks = [track.path for track in picks]
        self.store.save_playlist()

    def _reroll_current_random(self) -> None:
        playlist = self._current_playlist()
        if playlist is None or playlist.kind != "random":
            return
        self._fill_random(playlist)
        self._refresh_sidebar()
        self.open_playlist(playlist.id)

    def _unique_name(self, name: str) -> str:
        existing = {playlist.name for playlist in self.store.playlists}
        if name not in existing:
            return name
        index = 2
        while f"{name} ({index})" in existing:
            index += 1
        return f"{name} ({index})"

    def _create_playlist(self, kind: str) -> None:
        if kind == "manual":
            name, ok = QInputDialog.getText(self, "New playlist", "Playlist name:")
            name = name.strip()
            if not ok or not name:
                return
            playlist = Playlist.new(self._unique_name(name), "manual")
            self.store.add_playlist(playlist)
        elif kind == "smart":
            dialog = SmartPlaylistDialog(self)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            name, match, rules = dialog.result_data()
            playlist = Playlist.new(
                self._unique_name(name), "smart", rules=rules, match=match
            )
            self.store.add_playlist(playlist)
        elif kind == "folder":
            folder = QFileDialog.getExistingDirectory(
                self, "Add folder playlist", self._last_dir
            )
            if not folder:
                return
            folder = str(Path(folder).resolve())
            self._last_dir = folder
            name = self._unique_name(Path(folder).name or "Folder")
            playlist = Playlist.new(name, "folder", folder=folder)
            self.store.add_playlist(playlist)
        elif kind == "random":
            count, ok = QInputDialog.getInt(
                self,
                "New random playlist",
                "Tracks to pick:",
                30,
                1,
                1000,
                5,
            )
            if not ok:
                return
            playlist = Playlist.new(
                self._unique_name("Random mix"), "random", limit=count
            )
            self.store.add_playlist(playlist)
            self._fill_random(playlist)
        else:
            return

        self._refresh_sidebar()
        self.open_playlist(playlist.id)

    def _playlist_menu(self, playlist_id: str, position: QPoint) -> None:
        playlist = self.store.playlist(playlist_id)
        if playlist is None:
            return
        menu = QMenu(self)
        play_action = menu.addAction("Play")
        menu.addSeparator()
        image_action = menu.addAction("Set image…")
        remove_image_action = (
            menu.addAction("Remove image") if playlist.image else None
        )
        pin_action = menu.addAction(
            "Unpin from top" if playlist.pinned else "Pin to top"
        )
        rename_action = menu.addAction("Rename…")
        edit_action = None
        rescan_action = None
        reroll_action = None
        if playlist.kind == "smart":
            edit_action = menu.addAction("Edit rules…")
        if playlist.kind == "folder":
            rescan_action = menu.addAction("Rescan folder")
        if playlist.kind == "random":
            reroll_action = menu.addAction("New random selection")
        menu.addSeparator()
        delete_action = menu.addAction("Delete playlist…")

        chosen = menu.exec(position)
        if chosen is play_action:
            self.open_playlist(playlist.id)
            if self.collection_page.tracks:
                self._play_page(0)
        elif chosen is image_action:
            self._set_playlist_image(playlist)
        elif remove_image_action is not None and chosen is remove_image_action:
            self._remove_playlist_image(playlist)
        elif chosen is pin_action:
            self._toggle_pin(playlist)
        elif chosen is rename_action:
            name, ok = QInputDialog.getText(
                self, "Rename playlist", "Playlist name:", text=playlist.name
            )
            name = name.strip()
            if ok and name:
                playlist.name = name
                self.store.save_playlist()
                self._refresh_sidebar()
                if self._current_view == ("playlist", playlist.id):
                    self.collection_page.title_label.setText(name)
        elif edit_action is not None and chosen is edit_action:
            self._edit_smart(playlist)
        elif reroll_action is not None and chosen is reroll_action:
            self._fill_random(playlist)
            self._refresh_sidebar()
            if self._current_view == ("playlist", playlist.id):
                self.open_playlist(playlist.id)
        elif rescan_action is not None and chosen is rescan_action:
            self._folder_tracks.pop(playlist.folder, None)
            self._start_folder_scan(playlist)
            if self._current_view == ("playlist", playlist.id):
                self.open_playlist(playlist.id)
        elif chosen is delete_action:
            answer = QMessageBox.question(
                self,
                "Delete playlist",
                f'Delete "{playlist.name}"? The files stay untouched.',
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            self.store.delete_playlist(playlist.id)
            self._refresh_sidebar()
            if self._current_view == ("playlist", playlist.id):
                self.show_all_music()

    def _set_playlist_image(self, playlist: Playlist) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Choose playlist image",
            self._last_dir,
            "Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif);;All files (*)",
        )
        if not path:
            return
        image = QImage(path)
        if image.isNull():
            self._show_error("Could not read that image.")
            return
        side = min(image.width(), image.height())
        left = (image.width() - side) // 2
        top = (image.height() - side) // 2
        cropped = image.copy(left, top, side, side).scaled(
            256,
            256,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        PLAYLIST_IMAGE_DIR.mkdir(parents=True, exist_ok=True)
        target = PLAYLIST_IMAGE_DIR / f"{playlist.id}.png"
        if not cropped.save(str(target), "PNG"):
            self._show_error("Could not save that image.")
            return
        old = playlist.image
        if old and old != str(target):
            self._delete_managed_image(old)
        playlist.image = str(target)
        self._last_dir = str(Path(path).parent)
        self.store.save_playlist()
        self._refresh_sidebar()

    def _remove_playlist_image(self, playlist: Playlist) -> None:
        if not playlist.image:
            return
        self._delete_managed_image(playlist.image)
        playlist.image = ""
        self.store.save_playlist()
        self._refresh_sidebar()

    @staticmethod
    def _delete_managed_image(path: str) -> None:
        try:
            target = Path(path)
            if target.parent.resolve() != PLAYLIST_IMAGE_DIR.resolve():
                return
            if target.is_file():
                target.unlink()
        except OSError:
            pass

    def _toggle_pin(self, playlist: Playlist) -> None:
        playlist.pinned = not playlist.pinned
        self.store.save_playlist()
        self._refresh_sidebar()

    def _add_tracks_to_current(self) -> None:
        playlist = self._current_playlist()
        if playlist is None or playlist.kind != "manual":
            return
        dialog = AddTracksDialog(self, self.library, set(playlist.tracks))
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        existing = set(playlist.tracks)
        for path in dialog.selected_paths():
            if path not in existing:
                playlist.tracks.append(path)
                existing.add(path)
        self.store.save_playlist()
        self.open_playlist(playlist.id)

    def _edit_current_smart(self) -> None:
        playlist = self._current_playlist()
        if playlist is not None and playlist.kind == "smart":
            self._edit_smart(playlist)

    def _edit_smart(self, playlist: Playlist) -> None:
        dialog = SmartPlaylistDialog(self, playlist)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        name, match, rules = dialog.result_data()
        playlist.name = name or playlist.name
        playlist.match = match
        playlist.rules = rules
        self.store.save_playlist()
        self._refresh_sidebar()
        if self._current_view == ("playlist", playlist.id):
            self.open_playlist(playlist.id)

    def _add_track_to_playlist(self, track: Track, playlist_id: str) -> None:
        playlist = self.store.playlist(playlist_id)
        if playlist is None or playlist.kind != "manual":
            return
        if track.path not in playlist.tracks:
            playlist.tracks.append(track.path)
            self.store.save_playlist()
            self._refresh_sidebar()
            if self._current_view == ("playlist", playlist.id):
                self.open_playlist(playlist.id)

    def _new_playlist_and_add(self, track: Track) -> None:
        name, ok = QInputDialog.getText(self, "New playlist", "Playlist name:")
        name = name.strip()
        if not ok or not name:
            return
        playlist = Playlist.new(self._unique_name(name), "manual", tracks=[track.path])
        self.store.add_playlist(playlist)
        self._refresh_sidebar()

    # -- folder scanning -----------------------------------------------------
    def _start_folder_scan(self, playlist: Playlist) -> None:
        folder = playlist.folder
        if playlist.id in self._folder_pending:
            return
        if not os.path.isdir(folder):
            self._show_error(f"Folder not found: {folder}")
            return
        self._folder_pending.add(playlist.id)
        self._folder_counts[playlist.id] = 0
        token = self.scanner.scan([folder])
        self._scan_kinds[token] = ("folder", playlist.id, folder)
        self._sync_note()

    def _rescan_current_folder(self) -> None:
        playlist = self._current_playlist()
        if playlist is None or playlist.kind != "folder":
            return
        self._folder_tracks.pop(playlist.folder, None)
        self.open_playlist(playlist.id)
        self._start_folder_scan(playlist)

    # -- library scanning ----------------------------------------------------
    def start_library_scan(self, *, reason: str = "manual") -> None:
        if not self.store.sources:
            self._library_scanning = False
            self._library_scan_token = None
            self._apply_library([], reason=reason)
            self._refresh_settings()
            return

        if self._library_scanning:
            # Manual request can still be queued; watcher coalesces separately.
            if reason != "watch":
                self._watch_rescan_pending = True
            return

        self._library_scanning = True
        self._library_scan_count = 0
        token = self.scanner.scan(self.store.sources)
        self._library_scan_token = token
        self._scan_kinds[token] = ("library", reason)
        self.settings_page.set_scan_status("SCANNING LIBRARY")
        self._sync_note()

    def _on_library_changed(self) -> None:
        if not self.store.sources:
            return
        if self._library_scanning:
            self._watch_rescan_pending = True
            return
        self.start_library_scan(reason="watch")

    def _on_scan_progress(self, token: int, count: int, path: str) -> None:
        kind = self._scan_kinds.get(token)
        if kind is None:
            return
        if kind[0] == "library":
            if token != self._library_scan_token:
                return
            self._library_scan_count = count
            self.settings_page.set_scan_status(f"SCANNING LIBRARY // {count} TRACKS")
            self._sync_note()
        elif kind[0] == "folder":
            playlist_id = kind[1]
            self._folder_counts[playlist_id] = count
            self._sync_note()

    def _on_scan_finished(self, token: int, tracks: list[Track]) -> None:
        kind = self._scan_kinds.pop(token, None)
        if kind is None:
            return
        if kind[0] == "library":
            if token != self._library_scan_token:
                self._sync_note()
                return
            reason = kind[1] if len(kind) > 1 else "manual"
            self._library_scanning = False
            self._library_scan_token = None
            self.settings_page.set_scan_status("")
            self._apply_library(tracks, reason=reason)
            if self._watch_rescan_pending and self.store.sources:
                self._watch_rescan_pending = False
                QTimer.singleShot(0, lambda: self.start_library_scan(reason="watch"))
        else:
            playlist_id, folder = kind[1], kind[2]
            self._folder_tracks[folder] = tracks
            self._folder_pending.discard(playlist_id)
            self._folder_counts.pop(playlist_id, None)
            if self._current_view == ("playlist", playlist_id):
                self.open_playlist(playlist_id)
            self._refresh_sidebar()
        self._sync_note()

    def _on_scan_failed(self, token: int, message: str) -> None:
        kind = self._scan_kinds.pop(token, None)
        if kind is None:
            return
        if kind[0] == "library":
            if token == self._library_scan_token:
                self._library_scan_token = None
            self._library_scanning = False
            self.settings_page.set_scan_status(f"SCAN FAILED // {message}")
        else:
            self._folder_pending.discard(kind[1])
            self._folder_counts.pop(kind[1], None)
        self._show_error(f"SCAN FAILED // {message}")

    def _apply_library(self, tracks: list[Track], *, reason: str = "manual") -> None:
        old_paths = set(self._index.keys())
        self.library = list(tracks)
        self._index = {track.path: track for track in self.library}
        new_paths = set(self._index.keys())

        added = len(new_paths - old_paths)
        removed_paths = old_paths - new_paths
        removed = len(removed_paths)

        # Prune deleted files from explicit/manual playlist entries and favorites.
        changed_store = False
        for playlist in self.store.playlists:
            if playlist.kind in ("manual", "random") and playlist.tracks:
                kept = [p for p in playlist.tracks if p not in removed_paths]
                if kept != playlist.tracks:
                    playlist.tracks = kept
                    changed_store = True
        favorites = self._favorite_paths()
        kept_favs = [p for p in favorites if p not in removed_paths]
        if kept_favs != favorites:
            self.store.settings["favorites"] = kept_favs
            changed_store = True
        if changed_store:
            self.store.save()

        # Remove deleted tracks from queue/up-next (and missing ad-hoc files).
        if hasattr(self, "engine"):
            self.engine.prune_missing_paths(new_paths)

        self.settings_page.set_library_count(len(self.library))
        if self.library:
            for playlist in self.store.playlists:
                if playlist.kind == "random" and not playlist.tracks:
                    self._fill_random(playlist)
        if self._current_view[0] in ("all", "albums", "artists", "favorites", "album", "artist"):
            self._refresh_current_library_view()
        elif self._current_view[0] == "playlist":
            playlist = self._current_playlist()
            if playlist is not None and playlist.kind in ("smart", "random"):
                self._set_playlist_tracks(playlist)
        mpris = getattr(self, "mpris", None)
        if mpris is not None:
            mpris.refresh_capabilities()
        self._refresh_sidebar()
        self._sync_note()

        if reason == "watch" and (added or removed):
            parts = []
            if added:
                parts.append(f"{added} added")
            if removed:
                parts.append(f"{removed} removed")
            self.collection_page.set_note(f"LIBRARY UPDATED // {', '.join(parts)}")

            added_paths = sorted(new_paths - old_paths)
            if added_paths:
                names = []
                for p in added_paths[:5]:
                    t = self._index.get(p)
                    names.append(t.display_title if t is not None else Path(p).stem)
                body = "\n".join(names)
                if len(added_paths) > 5:
                    body += f"\n+{len(added_paths) - 5} more"
                title = f"New music detected ({len(added_paths)})"
                if removed:
                    title = f"Library updated ({len(added_paths)} added, {removed} removed)"
                self._notify(title, body)

            if added and bool(self.store.settings.get("autoCacheOnScan", False)):
                self._build_cache(added_paths)

    def _sync_note(self) -> None:
        note = ""
        if self._current_view[0] in (
            "all",
            "albums",
            "artists",
            "favorites",
            "album",
            "artist",
        ) and self._library_scanning:
            note = f"SCANNING LIBRARY // {self._library_scan_count} TRACKS"
        elif self._current_view[0] == "playlist":
            playlist = self._current_playlist()
            if playlist is not None:
                if (
                    playlist.kind == "folder"
                    and playlist.id in self._folder_pending
                ):
                    count = self._folder_counts.get(playlist.id, 0)
                    note = f"SCANNING FOLDER // {count} FILES"
                elif playlist.kind == "smart" and self._library_scanning:
                    note = f"Updating library… {self._library_scan_count} tracks"
        self.collection_page.set_note(note)

    # -- settings actions ----------------------------------------------------
    def _add_source(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, "Add music folder", self._last_dir
        )
        if not folder:
            return
        self._last_dir = folder
        if not self.store.add_source(folder):
            self.settings_page.set_scan_status("FOLDER IS ALREADY A SOURCE")
            return
        self.settings_page.set_scan_status("")
        self._refresh_settings()
        self.watcher.set_sources(self.store.sources)
        self.start_library_scan()

    def _remove_source(self, path: str) -> None:
        self.store.remove_source(path)
        self._refresh_settings()
        self.watcher.set_sources(self.store.sources)
        self.start_library_scan()

    def _clear_cache(self) -> None:
        if self.cache_builder.is_running:
            self.cache_builder.cancel()
        for directory in (WAVEFORM_DIR, THUMB_DIR):
            shutil.rmtree(directory, ignore_errors=True)
        self.thumbs.clear()
        self._refresh_settings()
        self.settings_page.set_scan_status("CACHE CLEARED")
        self._sync_cache_build_ui(text="")

    # -- cache builder -------------------------------------------------------
    def _tracks_for_cache_build(self, paths: list[str] | None = None) -> list[str]:
        if paths is None:
            return [track.path for track in self.library if track.path]
        known = {track.path for track in self.library}
        result: list[str] = []
        for path in paths:
            if path in known:
                result.append(path)
        return result

    def _build_cache(self, paths: list[str] | None = None) -> None:
        targets = self._tracks_for_cache_build(paths)
        if not targets:
            self.settings_page.set_scan_status("NO TRACKS TO CACHE")
            self._sync_cache_build_ui(text="")
            return
        if self.cache_builder.is_running:
            self.settings_page.set_scan_status("CACHE BUILD ALREADY RUNNING")
            return
        started = self.cache_builder.start(targets)
        if started:
            self.settings_page.set_scan_status("")
            self._sync_cache_build_ui(done=0, total=len(targets), text=f"BUILDING CACHE // 0 / {len(targets)}")

    def _pause_cache_build(self) -> None:
        self.cache_builder.pause()

    def _resume_cache_build(self) -> None:
        self.cache_builder.resume()

    def _cancel_cache_build(self) -> None:
        self.cache_builder.cancel()

    def _on_cache_build_progress(self, done: int, total: int, _path: str) -> None:
        self._sync_cache_build_ui(done=done, total=total, text=f"BUILDING CACHE // {done} / {total}")

    def _on_cache_build_running_changed(self, _running: bool) -> None:
        self._sync_cache_build_ui()

    def _on_cache_build_paused_changed(self, paused: bool) -> None:
        if self.cache_builder.is_running:
            total = self.settings_page.cache_progress.maximum()
            done = self.settings_page.cache_progress.value()
            label = "CACHE BUILD PAUSED" if paused else "BUILDING CACHE"
            if total > 0:
                self._sync_cache_build_ui(done=done, total=total, text=f"{label} // {done} / {total}")
            else:
                self._sync_cache_build_ui(text=label)

    def _on_cache_build_finished(self, done: int, total: int, cancelled: bool) -> None:
        if cancelled:
            text = f"CACHE BUILD CANCELED // {done} / {total}" if total else "CACHE BUILD CANCELED"
        else:
            text = f"CACHE READY // {done} TRACK{'S' if done != 1 else ''}"
        self._sync_cache_build_ui(done=done, total=total, text=text)
        self._refresh_settings()
        if not cancelled and total > 0:
            self._notify("Caching complete", f"Cached {done} track{'s' if done != 1 else ''} (waveforms + artwork).")

    def _sync_cache_build_ui(self, *, done: int | None = None, total: int | None = None, text: str | None = None) -> None:
        running = self.cache_builder.is_running
        paused = self.cache_builder.is_paused
        if done is None:
            done = self.settings_page.cache_progress.value()
        if total is None:
            total = self.settings_page.cache_progress.maximum() if running else 0
        if text is None:
            current = self.settings_page.cache_status.text()
            text = current if (running or current) else ""
        self.settings_page.set_cache_build_state(
            running=running,
            paused=paused,
            done=done,
            total=total,
            text=text,
        )

    def _notify(self, title: str, body: str = "", *, timeout_ms: int = 5000) -> None:
        notifier = getattr(self, "notifier", None)
        if notifier is None:
            return
        notifier.notify(title, body, timeout_ms=timeout_ms)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        notifier = getattr(self, "notifier", None)
        if notifier is not None:
            notifier.host._reflow()

    # -- transport -----------------------------------------------------------
    def _current_page_tracks(self) -> list[Track]:
        if self.stack.currentWidget() is self.collection_page:
            return self.collection_page.tracks
        return self.library

    def _play_page(self, index: int) -> None:
        tracks = self.collection_page.tracks
        if tracks and 0 <= index < len(tracks):
            self.engine.play_tracks(tracks, index)

    def _play_all(self) -> None:
        tracks = self.collection_page.tracks
        if not tracks:
            return
        if self.engine.shuffle:
            self.engine.set_shuffle(False)
            self.player_bar.set_shuffle(False)
            self.store.settings["shuffle"] = False
            self.store.save()
        self.engine.play_tracks(tracks, 0)

    def _shuffle_page(self) -> None:
        tracks = self.collection_page.tracks
        if not tracks:
            return
        if not self.engine.shuffle:
            self.engine.set_shuffle(True)
            self.player_bar.set_shuffle(True)
            self.store.settings["shuffle"] = True
            self.store.save()
        self.engine.play_tracks(tracks, random.randrange(len(tracks)))

    def _shuffle_now(self) -> None:
        tracks = self._current_page_tracks()
        if not self.engine.shuffle:
            self.engine.set_shuffle(True)
            self.player_bar.set_shuffle(True)
            self.store.settings["shuffle"] = True
            self.store.save()
        if self.engine.current is not None:
            self.engine.next(manual=True)
        elif tracks:
            self.engine.play_tracks(tracks, random.randrange(len(tracks)))

    def _toggle_current_favorite(self, favorite: bool) -> None:
        track = self.engine.current
        if track is None:
            self.player_bar.set_favorite(False)
            return
        self._set_favorite(track.path, favorite)

    def _set_favorite(self, path: str, favorite: bool) -> None:
        favorites = list(self._favorite_paths())
        if favorite and path not in favorites:
            favorites.append(path)
        elif not favorite and path in favorites:
            favorites.remove(path)
        self.store.settings["favorites"] = favorites
        self.store.save()
        if self.engine.current is not None and path == self.engine.current.path:
            self.player_bar.set_favorite(favorite)
        if self._current_view[0] == "favorites":
            self._refresh_current_library_view()

    def _toggle_playback(self) -> None:
        if self.engine.current is not None:
            self.engine.toggle()
            return
        tracks = self._current_page_tracks()
        if tracks:
            self.engine.play_tracks(tracks, 0)
        else:
            self.open_files()

    def _skip(self, delta_ms: int) -> None:
        if self.engine.current is None:
            return
        self.engine.seek(self.engine.position + delta_ms)

    # -- playing-next queue --------------------------------------------------
    def _toggle_queue_panel(self, visible: bool) -> None:
        self.queue_panel.setVisible(bool(visible))
        self.player_bar.set_queue_open(bool(visible))
        if visible:
            self._refresh_queue_panel()

    def _refresh_queue_panel(self) -> None:
        if not hasattr(self, "queue_panel"):
            return
        self.queue_panel.set_now_playing(self.engine.current)
        if self.queue_panel.mode == "auto":
            self.queue_panel.set_tracks(self.engine.upcoming_tracks())
        else:
            self.queue_panel.set_tracks(self.engine.up_next_tracks())

    def _nudge_volume(self, delta: int) -> None:
        focus = QApplication.focusWidget()
        if isinstance(focus, (QAbstractItemView, QLineEdit, QComboBox, QTextEdit)):
            return
        self.player_bar.volume.setValue(self.player_bar.volume.value() + delta)

    def _on_volume(self, value: int) -> None:
        self.engine.set_volume(value)
        self.store.settings["volume"] = value
        self._save_timer.start()

    def _on_shuffle(self, enabled: bool) -> None:
        self.engine.set_shuffle(enabled)
        self.store.settings["shuffle"] = enabled
        self.store.save()

    def _cycle_repeat(self) -> None:
        order = ["off", "all", "one"]
        current = self.engine.repeat
        mode = order[(order.index(current) + 1) % len(order)] if current in order else "all"
        self._set_repeat(mode)

    def _set_repeat(self, mode: str) -> None:
        if mode not in ("off", "all", "one"):
            return
        self.engine.set_repeat(mode)
        self.store.settings["repeat"] = mode
        self.store.save()
        self.player_bar.set_repeat(mode)

    def _on_track_changed(self, track: Track) -> None:
        self.player_bar.set_track(track)
        self.player_bar.set_times(0, track.duration_ms)
        self.player_bar.set_duration(track.duration_ms)
        self.player_bar.set_progress(0.0)
        self.player_bar.waveform.set_peaks(None)
        self.player_bar.set_favorite(self._is_favorite(track.path))

        self.collection_page.set_playing_path(track.path)
        artist = f" — {track.artist}" if track.artist else ""
        self.setWindowTitle(f"{track.display_title}{artist} — amusing")

        self._apply_player_cover(track.path)
        request_peaks(track.path, self._peak_signals)

    def _apply_player_cover(self, path: str) -> None:
        if not path:
            self.player_bar.set_cover(None)
            return
        if self.thumbs.known(path):
            image = self.thumbs.peek(path)
            if image is not None:
                self.player_bar.set_cover(QPixmap.fromImage(image))
            else:
                self.player_bar.set_cover(None)
            return
        self.player_bar.set_cover(None)
        self.thumbs.request(path)

    def _on_thumb_ready(self, path: str, image) -> None:
        if self.engine.current is not None and path == self.engine.current.path:
            self.player_bar.set_cover(QPixmap.fromImage(image))

    def _on_position(self, position_ms: int) -> None:
        duration = self.engine.duration
        if duration > 0:
            self.player_bar.set_progress(position_ms / duration)
        self.player_bar.set_times(position_ms, duration)

    def _on_duration(self, duration_ms: int) -> None:
        if duration_ms > 0:
            self.player_bar.set_duration(duration_ms)

    def _on_peaks_loaded(self, path: str, peaks: object) -> None:
        if self.engine.current is not None and path == self.engine.current.path:
            self.player_bar.waveform.set_peaks(peaks)

    def _on_peaks_failed(self, path: str, message: str) -> None:
        if self.engine.current is not None and path == self.engine.current.path:
            self._show_error(f"WAVEFORM FAILED // {message}")

    # -- open files / track menu --------------------------------------------
    def open_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Open audio files", self._last_dir, AUDIO_FILTER
        )
        if not paths:
            return
        self._last_dir = str(Path(paths[0]).parent)
        self.play_paths(paths)

    def play_paths(self, paths: list[str]) -> None:
        tracks: list[Track] = []
        for path in paths:
            try:
                track = read_track_brief(path)
            except OSError:
                continue
            tracks.append(track)
        if tracks:
            self.engine.play_tracks(tracks, 0)

    def _show_error(self, message: str) -> None:
        self.collection_page.set_note(message, error=True)
        self.settings_page.set_status(message)

    def _track_menu(self, track: Track, position: QPoint) -> None:
        menu = QMenu(self)
        play_action = menu.addAction("Play")
        play_next_action = menu.addAction("Play next")
        favorite_action = menu.addAction(
            "Remove from favorites"
            if self._is_favorite(track.path)
            else "Add to favorites"
        )
        has_album = bool(track.album.strip())
        has_artist = bool(
            track.artist.strip() or track.display_artist != "Unknown artist"
        )
        album_action = None
        artist_action = None
        if has_album or has_artist:
            menu.addSeparator()
        if has_album:
            album_action = menu.addAction("Show album")
        if has_artist:
            artist_action = menu.addAction("Show artist")
        if has_album or has_artist:
            menu.addSeparator()

        add_menu = menu.addMenu("Add to playlist")
        manual = [p for p in self.store.playlists if p.kind == "manual"]
        for playlist in manual:
            action = add_menu.addAction(playlist.name)
            action.triggered.connect(
                lambda checked=False, pid=playlist.id: self._add_track_to_playlist(
                    track, pid
                )
            )
        if manual:
            add_menu.addSeparator()
        new_action = add_menu.addAction("New playlist…")
        new_action.triggered.connect(
            lambda checked=False: self._new_playlist_and_add(track)
        )

        remove_action = None
        current = self._current_playlist()
        if (
            current is not None
            and current.kind == "manual"
            and track.path in current.tracks
        ):
            menu.addSeparator()
            remove_action = menu.addAction("Remove from this playlist")

        menu.addSeparator()
        info_action = menu.addAction("Track info…")
        reveal_action = menu.addAction("Show in file manager")

        chosen = menu.exec(position)
        if chosen is play_action:
            if track in self.collection_page.tracks:
                index = self.collection_page.tracks.index(track)
                self._play_page(index)
            else:
                self.engine.play_tracks([track], 0)
        elif chosen is play_next_action:
            self.engine.enqueue_next(track)
            self.player_bar.set_queue_open(True)
            self.queue_panel.setVisible(True)
            self._refresh_queue_panel()
        elif chosen is favorite_action:
            self._set_favorite(track.path, not self._is_favorite(track.path))
        elif album_action is not None and chosen is album_action:
            self.show_album(track.album)
        elif artist_action is not None and chosen is artist_action:
            self.show_artist(track.display_artist)
        elif remove_action is not None and chosen is remove_action:
            if current is not None:
                current.tracks = [path for path in current.tracks if path != track.path]
                self.store.save_playlist()
                self._refresh_sidebar()
                self.open_playlist(current.id)
        elif chosen is info_action:
            TrackInfoDialog(self, track).exec()
        elif chosen is reveal_action:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(track.path).parent)))

    # -- drag and drop -------------------------------------------------------
    def _drop_targets(self, mime) -> tuple[list[str], list[str]]:
        files: list[str] = []
        folders: list[str] = []
        if not mime.hasUrls():
            return files, folders
        for url in mime.urls():
            if not url.isLocalFile():
                continue
            path = url.toLocalFile()
            if os.path.isdir(path):
                folders.append(path)
            elif Path(path).suffix.lower() in AUDIO_EXTS:
                files.append(path)
        return files, folders

    def dragEnterEvent(self, event) -> None:
        files, folders = self._drop_targets(event.mimeData())
        if files or folders:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        files, folders = self._drop_targets(event.mimeData())
        if files or folders:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:
        files, folders = self._drop_targets(event.mimeData())
        if not files and not folders:
            event.ignore()
            return
        event.acceptProposedAction()

        added = False
        for folder in folders:
            if self.store.add_source(folder):
                added = True
        if added:
            self._refresh_settings()
            self.watcher.set_sources(self.store.sources)
            self.start_library_scan()
            self.show_all_music()
        elif folders and not files:
            message = "That folder is already a library source."
            self.collection_page.set_note(message)
            self.settings_page.set_status(message)
        if files:
            self._last_dir = str(Path(files[0]).parent)
            self.play_paths(files)

    # -- tray / window lifecycle --------------------------------------------
    def _tray_icon_pixmap(self) -> QIcon:
        icon_path = Path(__file__).resolve().parents[1] / "assets" / "amusing.png"
        if icon_path.is_file():
            icon = QIcon(str(icon_path))
            if not icon.isNull():
                return icon
        app = QApplication.instance()
        if app is not None:
            icon = app.windowIcon()
            if not icon.isNull():
                return icon
        return self.windowIcon()

    def _init_tray(self) -> None:
        try:
            available = bool(QSystemTrayIcon.isSystemTrayAvailable())
        except Exception:
            available = False
        self._tray_available = available
        if not available:
            self._tray_icon = None
            self._tray_menu = None
            return

        try:
            icon = QSystemTrayIcon(self._tray_icon_pixmap(), self)
            icon.setToolTip("amusing")
            menu = QMenu(self)

            self._tray_show_action = QAction("Show/Hide", self)
            self._tray_show_action.triggered.connect(self._toggle_window_visibility)
            menu.addAction(self._tray_show_action)
            menu.addSeparator()

            play_pause = QAction("Play/Pause", self)
            play_pause.triggered.connect(self._toggle_playback)
            menu.addAction(play_pause)

            previous = QAction("Previous", self)
            previous.triggered.connect(self.engine.previous)
            menu.addAction(previous)

            next_action = QAction("Next", self)
            next_action.triggered.connect(lambda: self.engine.next(manual=True))
            menu.addAction(next_action)

            menu.addSeparator()
            quit_action = QAction("Quit", self)
            quit_action.triggered.connect(self._quit_from_tray)
            menu.addAction(quit_action)

            icon.setContextMenu(menu)
            icon.activated.connect(self._on_tray_activated)
            icon.show()

            self._tray_icon = icon
            self._tray_menu = menu
            self._sync_tray_state()
        except Exception:
            # Wayland/SNI backends can be flaky; fall back to normal close behavior.
            self._tray_available = False
            self._tray_icon = None
            self._tray_menu = None

    def _on_tray_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self._toggle_window_visibility()

    def _toggle_window_visibility(self) -> None:
        if self.isVisible() and not self.isMinimized() and not self._tray_hidden:
            self._hide_to_tray()
        else:
            self._show_from_tray()

    def _hide_to_tray(self) -> None:
        if not self._tray_available:
            return
        self._tray_hidden = True
        self.hide()
        self._sync_tray_state()

    def show_from_tray(self) -> None:
        """Public helper used by single-instance activation."""
        self._tray_hidden = False
        self.showNormal()
        self.setWindowState((self.windowState() & ~Qt.WindowState.WindowMinimized) | Qt.WindowState.WindowActive)
        self.show()
        self.raise_()
        self.activateWindow()
        self._sync_tray_state()

    def _show_from_tray(self) -> None:
        self.show_from_tray()

    def _sync_tray_state(self) -> None:
        if self._tray_icon is None:
            return
        current = self.engine.current
        if current is None:
            tip = "amusing"
        else:
            state = "Playing" if self.engine.is_playing else "Paused"
            tip = f"amusing — {state}\n{current.display_title}"
            if current.artist:
                tip += f" — {current.artist}"
        self._tray_icon.setToolTip(tip)
        if self._tray_menu is not None and hasattr(self, "_tray_show_action"):
            self._tray_show_action.setText("Show window" if (self._tray_hidden or not self.isVisible()) else "Hide window")

    def _quit_from_tray(self) -> None:
        self._really_quitting = True
        self.close()

    def _set_close_to_tray(self, enabled: bool) -> None:
        enabled = bool(enabled)
        self.store.settings["closeToTray"] = enabled
        self.store.save()
        self.settings_page.set_close_to_tray(enabled, available=bool(self._tray_available))

    def _set_discord_rpc_enabled(self, enabled: bool) -> None:
        enabled = bool(enabled)
        self.store.settings["discordRpc"] = enabled
        self.store.save()
        rpc = getattr(self, "discord_rpc", None)
        if rpc is not None:
            rpc.set_client_id(str(self.store.settings.get("discordRpcClientId") or ""))
            rpc.set_enabled(enabled)
            self._sync_discord_rpc(force=True)

    def _set_discord_rpc_client_id(self, client_id: str) -> None:
        client_id = str(client_id or "").strip()
        self.store.settings["discordRpcClientId"] = client_id
        self.store.save()
        rpc = getattr(self, "discord_rpc", None)
        if rpc is not None:
            was_enabled = bool(self.store.settings.get("discordRpc", False))
            rpc.set_client_id(client_id)
            rpc.set_enabled(was_enabled)
            self._sync_discord_rpc(force=True)

    def _refresh_theme_presets(self, current: str = "") -> None:
        names = [str(p.get("name", "")) for p in self.store.theme_presets() if str(p.get("name", "")).strip()]
        self.settings_page.set_theme_presets(names, current=current)

    def _save_theme_preset(self, name: str) -> None:
        name = str(name or "").strip()
        if not name:
            self.settings_page.set_theme_status("THEME NAME REQUIRED")
            return
        preset = self.store.save_theme_preset(name)
        self._refresh_theme_presets(current=str(preset.get("name", "")))
        self.settings_page.set_theme_status(f"SAVED THEME // {preset.get('name', name)}")

    def _apply_theme_preset(self, name: str) -> None:
        preset = self.store.get_theme_preset(name)
        if preset is None:
            self.settings_page.set_theme_status("THEME NOT FOUND")
            return
        accent = theme.normalize_hex(str(preset.get("accent") or theme.ACCENT)) or theme.ACCENT
        self.store.settings["accent"] = accent
        self.store.settings["backgroundImage"] = str(preset.get("backgroundImage") or "")
        self.store.settings["backgroundEnabled"] = bool(preset.get("backgroundEnabled", False))
        try:
            self.store.settings["backgroundOpacity"] = max(0, min(90, int(preset.get("backgroundOpacity", 35))))
        except Exception:
            self.store.settings["backgroundOpacity"] = 35
        self.store.save()

        self._on_accent_change(accent)
        self._sync_background_settings()
        self._refresh_theme_presets(current=str(preset.get("name", "")))
        self.settings_page.set_theme_status(f"APPLIED THEME // {preset.get('name', name)}")

    def _delete_theme_preset(self, name: str) -> None:
        name = str(name or "").strip()
        if not self.store.delete_theme_preset(name):
            self.settings_page.set_theme_status("THEME NOT FOUND")
            return
        self._refresh_theme_presets()
        self.settings_page.set_theme_status(f"DELETED THEME // {name}")

    def _sync_discord_rpc(self, force: bool = False) -> None:
        rpc = getattr(self, "discord_rpc", None)
        if rpc is None or not rpc.enabled:
            return
        track = self.engine.current
        if track is None:
            rpc.clear()
            return
        position = self.engine.position
        duration = self.engine.duration
        # Avoid spamming updates on normal position ticks; force on seek/track/state.
        last = getattr(self, "_discord_last", None)
        key = (
            track.path,
            bool(self.engine.is_playing),
            int(duration),
            int(position // 5000) if self.engine.is_playing else int(position // 1000),
        )
        if not force and last == key:
            return
        self._discord_last = key
        rpc.update(
            title=track.display_title,
            artist=track.display_artist,
            playing=bool(self.engine.is_playing),
            position_ms=int(position),
            duration_ms=int(duration),
        )

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        # Keep tray tooltip/state in sync when minimized/restored.
        try:
            et = event.type()
            if et in (event.Type.WindowStateChange, event.Type.ActivationChange):
                self._sync_tray_state()
        except Exception:
            pass

    def closeEvent(self, event) -> None:
        close_to_tray = bool(self.store.settings.get("closeToTray", True))
        if close_to_tray and self._tray_available and not self._really_quitting:
            event.ignore()
            self._hide_to_tray()
            # First-time hint only in status surfaces (no modal).
            return

        self.store.settings["volume"] = self.player_bar.volume.value()
        self.store.save()
        self.engine.shutdown()
        rpc = getattr(self, "discord_rpc", None)
        if rpc is not None:
            rpc.shutdown()
        self.cache_builder.cancel()
        if self.cache_builder._thread is not None:
            self.cache_builder._thread.wait(3000)
        if self._tray_icon is not None:
            self._tray_icon.hide()
        self.scanner.wait(4000)
        self.thumbs.wait(1000)
        QThreadPool.globalInstance().waitForDone(3000)
        super().closeEvent(event)
        app = QApplication.instance()
        if app is not None:
            app.quit()

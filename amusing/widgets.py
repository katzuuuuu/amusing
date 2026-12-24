"""Reusable painted widgets: cover art, transport controls, elided labels."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QLabel,
    QSizePolicy,
    QWidget,
)

from . import theme


def star_path(cx: float, cy: float, outer: float, inner: float) -> QPainterPath:
    """Five-point star outline centred on cx/cy."""
    path = QPainterPath()
    for index in range(10):
        radius = outer if index % 2 == 0 else inner
        angle = math.radians(-90 + index * 36)
        x = cx + math.cos(angle) * radius
        y = cy + math.sin(angle) * radius
        if index == 0:
            path.moveTo(x, y)
        else:
            path.lineTo(x, y)
    path.closeSubpath()
    return path


class CoverArt(QWidget):
    """Square, hard-edged cover art with a technical placeholder."""

    def __init__(self, size: int = 300, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._image: QPixmap | None = None

    def set_image(self, data: bytes | None) -> None:
        pixmap = QPixmap()
        if data:
            pixmap.loadFromData(data)
        self._image = None if pixmap.isNull() else pixmap
        self.update()

    def set_pixmap(self, pixmap: QPixmap | None) -> None:
        self._image = pixmap if pixmap is not None and not pixmap.isNull() else None
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        width = self.width()
        height = self.height()
        frame = QRectF(0.5, 0.5, width - 1, height - 1)

        if self._image is not None:
            scaled = self._image.scaled(
                QSize(width, height),
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            offset_x = (scaled.width() - width) / 2
            offset_y = (scaled.height() - height) / 2
            painter.drawPixmap(
                QRectF(0, 0, width, height),
                scaled,
                QRectF(offset_x, offset_y, width, height),
            )
            shade = QLinearGradient(0, height * 0.55, 0, height)
            shade.setColorAt(0.0, QColor(5, 5, 9, 0))
            shade.setColorAt(1.0, QColor(5, 5, 9, 120))
            painter.fillRect(QRectF(0, 0, width, height), shade)
        else:
            gradient = QLinearGradient(0, 0, width, height)
            gradient.setColorAt(0.0, QColor(theme.PANEL_ALT))
            gradient.setColorAt(0.55, QColor(theme.PANEL))
            gradient.setColorAt(1.0, QColor(theme.VIOLET_TINT))
            painter.fillRect(QRectF(0, 0, width, height), gradient)
            grid = QColor(theme.ACCENT)
            grid.setAlpha(28)
            painter.setPen(QPen(grid, 1))
            for step in range(1, 4):
                y = height * step / 4
                painter.drawLine(QPointF(0, y), QPointF(width, y))
            grid2 = QColor(theme.VIOLET)
            grid2.setAlpha(24)
            painter.setPen(QPen(grid2, 1))
            painter.drawLine(QPointF(width * 0.5, 0), QPointF(width * 0.5, height))
            font = QFont(theme.FONT_FAMILY)
            font.setPixelSize(max(9, int(width * 0.15)))
            font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2)
            painter.setFont(font)
            painter.setPen(QColor(theme.FAINT))
            painter.drawText(
                QRectF(0, 0, width, height),
                Qt.AlignmentFlag.AlignCenter,
                "◇",
            )

        painter.setPen(QPen(QColor(theme.CHROME), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(frame)

        # Technical corner mark.
        accent = QColor(theme.ACCENT)
        accent.setAlpha(180)
        painter.setPen(QPen(accent, 1))
        mark = max(4.0, min(10.0, width * 0.10))
        painter.drawLine(QPointF(0.5, 0.5), QPointF(0.5 + mark, 0.5))
        painter.drawLine(QPointF(0.5, 0.5), QPointF(0.5, 0.5 + mark))
        painter.end()


class PlayButton(QAbstractButton):
    """Rectangular gradient play/pause control."""

    def __init__(self, size: int = 54, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._playing = False
        self._hover = False
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def set_playing(self, playing: bool) -> None:
        if playing != self._playing:
            self._playing = playing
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

        side = self.width()
        rect = QRectF(0.5, 0.5, side - 1, side - 1)

        if self._hover and self.isEnabled():
            glow = QRectF(-2, -2, side + 4, side + 4)
            glow_color = QColor(theme.ACCENT)
            glow_color.setAlpha(45)
            painter.setPen(QPen(glow_color, 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(glow)

        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        if not self.isEnabled():
            gradient.setColorAt(0.0, QColor(theme.PANEL_ALT))
            gradient.setColorAt(1.0, QColor(theme.PANEL))
        elif self._hover:
            gradient.setColorAt(0.0, QColor(theme.ACCENT_HOVER))
            gradient.setColorAt(1.0, QColor(theme.VIOLET_HOVER))
        else:
            gradient.setColorAt(0.0, QColor(theme.ACCENT))
            gradient.setColorAt(1.0, QColor(theme.VIOLET))
        painter.setPen(QPen(QColor(theme.ACCENT_HOVER), 1))
        painter.setBrush(gradient)
        painter.drawRect(rect)

        painter.setPen(Qt.PenStyle.NoPen)
        icon = QColor(theme.ON_ACCENT) if self.isEnabled() else QColor(theme.FAINT)
        painter.setBrush(icon)
        if self._playing:
            bar_width = side * 0.13
            bar_height = side * 0.34
            gap = side * 0.10
            left = side / 2 - gap / 2 - bar_width
            top = (side - bar_height) / 2
            painter.drawRect(QRectF(left, top, bar_width, bar_height))
            painter.drawRect(
                QRectF(left + bar_width + gap, top, bar_width, bar_height)
            )
        else:
            path = QPainterPath()
            path.moveTo(side * 0.38, side * 0.29)
            path.lineTo(side * 0.73, side * 0.50)
            path.lineTo(side * 0.38, side * 0.71)
            path.closeSubpath()
            painter.drawPath(path)
        painter.end()


class IconButton(QAbstractButton):
    """Square line-icon control for shuffle / previous / next / repeat / star."""

    rightClicked = Signal()

    def __init__(self, kind: str, size: int = 30, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.kind = kind
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._hover = False
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            self.rightClicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)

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

        if self._hover and self.isEnabled():
            pen = QColor(theme.CHROME)
            bg = QColor(theme.SURFACE_RAISED)
            bg.setAlpha(220)
            painter.setPen(QPen(pen, 1))
            painter.setBrush(bg)
            painter.drawRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1))

        if not self.isEnabled():
            color = QColor(theme.FAINT)
        elif self.isChecked():
            color = QColor(theme.ACCENT)
        elif self._hover:
            color = QColor(theme.TEXT)
        else:
            color = QColor(theme.MUTED)

        side = min(self.width(), self.height())
        scale = side / 24.0
        painter.translate((self.width() - 24 * scale) / 2, (self.height() - 24 * scale) / 2)
        painter.scale(scale, scale)

        if self.isChecked() and self.isEnabled():
            painter.setPen(Qt.PenStyle.NoPen)
            glow = QColor(theme.ACCENT)
            glow.setAlpha(32)
            painter.setBrush(glow)
            painter.drawRect(QRectF(1, 1, 22, 22))

        pen = QPen(color, 1.7)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        if self.kind == "prev":
            path = QPainterPath()
            path.moveTo(18, 5)
            path.lineTo(8, 12)
            path.lineTo(18, 19)
            path.closeSubpath()
            painter.fillPath(path, color)
            painter.drawLine(5, 5, 5, 19)
        elif self.kind == "next":
            path = QPainterPath()
            path.moveTo(6, 5)
            path.lineTo(16, 12)
            path.lineTo(6, 19)
            path.closeSubpath()
            painter.fillPath(path, color)
            painter.drawLine(19, 5, 19, 19)
        elif self.kind == "shuffle":
            painter.drawLine(4, 20, 21, 3)
            painter.drawPolyline(QPolygonF([QPointF(16, 3), QPointF(21, 3), QPointF(21, 8)]))
            painter.drawLine(4, 4, 15, 15)
            painter.drawLine(15, 15, 21, 21)
            painter.drawPolyline(QPolygonF([QPointF(16, 21), QPointF(21, 21), QPointF(21, 16)]))
        elif self.kind == "star":
            path = star_path(12, 12, 9.0, 4.2)
            if self.isChecked():
                painter.fillPath(path, color)
            else:
                painter.drawPath(path)
        elif self.kind == "volume":
            speaker = QPainterPath()
            speaker.moveTo(3, 9)
            speaker.lineTo(7, 9)
            speaker.lineTo(11, 5)
            speaker.lineTo(11, 19)
            speaker.lineTo(7, 15)
            speaker.lineTo(3, 15)
            speaker.closeSubpath()
            painter.fillPath(speaker, color)
            if not self.isChecked():
                painter.drawArc(QRectF(9, 7, 10, 10), -50 * 16, 100 * 16)
                painter.drawArc(QRectF(7, 4, 15, 16), -45 * 16, 90 * 16)
            else:
                painter.drawLine(16, 8, 22, 16)
                painter.drawLine(22, 8, 16, 16)
        elif self.kind == "repeat":
            painter.drawPolyline(QPolygonF([QPointF(17, 1), QPointF(21, 5), QPointF(17, 9)]))
            top = QPainterPath()
            top.moveTo(3, 11)
            top.lineTo(3, 9)
            top.quadTo(3, 5, 7, 5)
            top.lineTo(21, 5)
            painter.drawPath(top)

            painter.drawPolyline(QPolygonF([QPointF(7, 23), QPointF(3, 19), QPointF(7, 15)]))
            bottom = QPainterPath()
            bottom.moveTo(21, 13)
            bottom.lineTo(21, 15)
            bottom.quadTo(21, 19, 17, 19)
            bottom.lineTo(3, 19)
            painter.drawPath(bottom)

            if self.isChecked() and self.property("repeatMode") == "one":
                font = QFont(theme.FONT_FAMILY)
                font.setPixelSize(9)
                font.setWeight(QFont.Weight.Bold)
                painter.setFont(font)
                painter.setPen(color)
                painter.drawText(
                    QRectF(0, 6, 24, 12), Qt.AlignmentFlag.AlignCenter, "1"
                )

        elif self.kind == "menu":
            for offset in (-4.0, 0.0, 4.0):
                y = 12.0 + offset
                painter.drawLine(QPointF(6.5, y), QPointF(17.5, y))
        painter.end()


class ElidedLabel(QLabel):
    """Single-line label that appends an ellipsis instead of overflowing."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._full_text = ""
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)
        self.setText(text)

    def setText(self, text: str) -> None:
        self._full_text = str(text)
        self._apply_elide()

    def fullText(self) -> str:
        return self._full_text

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._apply_elide()

    def _apply_elide(self) -> None:
        metrics = QFontMetrics(self.font())
        width = max(0, self.width())
        text = metrics.elidedText(
            self._full_text, Qt.TextElideMode.ElideRight, width
        )
        super().setText(text)

"""Track table with artwork thumbnails, selection and context menu."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QIcon,
    QImage,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHeaderView,
    QStyle,
    QStyledItemDelegate,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from . import theme
from .library import Track
from .metadata import format_duration
from .thumbs import ThumbnailManager

THUMB_ICON = 34


def _placeholder_icon() -> QIcon:
    pixmap = QPixmap(THUMB_ICON, THUMB_ICON)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    gradient = QLinearGradient(0, 0, THUMB_ICON, THUMB_ICON)
    gradient.setColorAt(0.0, QColor(theme.PANEL_ALT))
    gradient.setColorAt(1.0, QColor(theme.PANEL))
    painter.fillRect(QRectF(0, 0, THUMB_ICON, THUMB_ICON), gradient)
    painter.setPen(QPen(QColor(theme.CHROME_STRONG), 1))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRect(QRectF(0.5, 0.5, THUMB_ICON - 1, THUMB_ICON - 1))
    font = QFont(theme.FONT_FAMILY)
    font.setPixelSize(14)
    painter.setFont(font)
    painter.setPen(QColor(theme.FAINT))
    painter.drawText(
        QRectF(0, 0, THUMB_ICON, THUMB_ICON), Qt.AlignmentFlag.AlignCenter, "◇"
    )
    painter.end()
    return QIcon(pixmap)


def _square_icon(image: QImage) -> QIcon:
    pixmap = QPixmap.fromImage(image).scaled(
        THUMB_ICON,
        THUMB_ICON,
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation,
    )
    square = QPixmap(THUMB_ICON, THUMB_ICON)
    square.fill(Qt.GlobalColor.transparent)
    painter = QPainter(square)
    painter.drawPixmap(0, 0, pixmap)
    painter.setPen(QPen(QColor(theme.CHROME_STRONG), 1))
    painter.drawRect(QRectF(0.5, 0.5, THUMB_ICON - 1, THUMB_ICON - 1))
    painter.end()
    return QIcon(square)


class _TrackDelegate(QStyledItemDelegate):
    """Paints sharp, atmospheric rows with distinct playing and selection states."""

    def __init__(self, table: "TrackTable") -> None:
        super().__init__(table)
        self._table = table

    def paint(self, painter: QPainter, option, index) -> None:
        painter.save()
        rect = option.rect
        row = index.row()
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        playing = row in self._table.playing_rows()
        hovered = row == self._table.hovered_row()

        accent = QColor(theme.ACCENT)
        indigo = QColor(theme.INDIGO)
        violet = QColor(theme.VIOLET)

        if selected or playing:
            # Opaque base so the style's default selection color never bleeds through.
            base = QColor(theme.SELECTION_BG) if selected else QColor(theme.SURFACE_RAISED)
            painter.fillRect(rect, base)
            gradient = QLinearGradient(0, 0, self._table.viewport().width(), 0)
            if selected:
                # Neutral selection (no blue wash on any theme).
                c0 = QColor(theme.TEXT); c0.setAlpha(16)
                c1 = QColor(theme.TEXT); c1.setAlpha(5)
                c2 = QColor(theme.TEXT); c2.setAlpha(0)
                gradient.setColorAt(0.0, c0)
                gradient.setColorAt(0.35, c1)
                gradient.setColorAt(1.0, c2)
            else:
                c0 = QColor(accent); c0.setAlpha(26)
                c1 = QColor(violet); c1.setAlpha(18)
                gradient.setColorAt(0.0, c0)
                gradient.setColorAt(1.0, c1)
            painter.fillRect(rect, gradient)
        elif hovered:
            painter.fillRect(rect, QColor(theme.ROW_HOVER))
        elif row % 2 == 1:
            painter.fillRect(rect, QColor(theme.ROW_ALT))

        if index.column() == 0 and (selected or playing):
            bar = accent if selected else violet
            painter.fillRect(QRectF(rect.left(), rect.top(), 2, rect.height()), bar)

        sep = QColor(theme.BORDER_SOFT)
        sep.setAlpha(200)
        painter.setPen(sep)
        painter.drawLine(rect.left(), rect.bottom(), rect.right(), rect.bottom())

        if index.column() == 0:
            icon = index.data(Qt.ItemDataRole.DecorationRole)
            if isinstance(icon, QIcon):
                pixmap = icon.pixmap(THUMB_ICON, THUMB_ICON)
                x = rect.x() + (rect.width() - THUMB_ICON) // 2
                y = rect.y() + (rect.height() - THUMB_ICON) // 2
                painter.drawPixmap(x, y, pixmap)
        else:
            text = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
            brush = index.data(Qt.ItemDataRole.ForegroundRole)
            base_color = brush.color() if isinstance(brush, QBrush) else QColor(theme.TEXT)
            if selected:
                color = QColor(theme.TEXT)
            elif playing:
                color = QColor(theme.ACCENT)
            else:
                color = base_color
            font = QFont(option.font)
            if index.column() == 1:
                font.setWeight(QFont.Weight.DemiBold)
                font.setPixelSize(12)
            elif index.column() == 2:
                font.setPixelSize(11)
            else:
                font.setPixelSize(10)
            painter.setFont(font)
            painter.setPen(color)
            padding = 8
            text_rect = rect.adjusted(padding, 0, -padding, 0)
            text = QFontMetrics(font).elidedText(
                text, Qt.TextElideMode.ElideRight, text_rect.width()
            )
            alignment = (
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                if index.column() == 4
                else Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            )
            painter.drawText(text_rect, int(alignment), text)
        painter.restore()


class TrackTable(QTableWidget):
    playRequested = Signal(int)
    rowMenuRequested = Signal(int, QPoint)

    def __init__(self, thumbs: ThumbnailManager, parent: QWidget | None = None) -> None:
        super().__init__(0, 5, parent)
        self._thumbs = thumbs
        self._tracks: list[Track] = []
        self._rows_for_path: dict[str, list[int]] = {}
        self._thumb_state: dict[str, str] = {}
        self._playing_path = ""
        self._playing_rows: list[int] = []
        self._hover_row = -1
        self._placeholder = _placeholder_icon()
        self._icon_cache: dict[str, QIcon] = {}

        self.setHorizontalHeaderLabels(["ART", "TITLE", "ARTIST", "ALBUM", "TIME"])
        self.setShowGrid(False)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWordWrap(False)
        self.setAlternatingRowColors(False)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setIconSize(QSize(THUMB_ICON, THUMB_ICON))
        self.setItemDelegate(_TrackDelegate(self))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setTabKeyNavigation(False)
        self.setSortingEnabled(False)
        self.setCornerButtonEnabled(False)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(48)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)

        pal = self.palette()
        pal.setColor(pal.ColorRole.Highlight, QColor(0, 0, 0, 0))
        pal.setColor(pal.ColorRole.HighlightedText, QColor(theme.TEXT))
        self.setPalette(pal)
        self.viewport().setPalette(pal)

        header = self.horizontalHeader()
        header.setHighlightSections(False)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setFixedHeight(32)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(0, 58)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        header.resizeSection(1, 560)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        header.resizeSection(2, 210)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        header.resizeSection(3, 230)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(4, 76)
        header_item = self.horizontalHeaderItem(4)
        if header_item is not None:
            header_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        first = self.horizontalHeaderItem(0)
        if first is not None:
            first.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

        self.doubleClicked.connect(self._on_double_clicked)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._on_context_menu)
        self.entered.connect(self._on_entered)
        self.verticalScrollBar().valueChanged.connect(self._request_visible_thumbs)
        self._thumbs.ready.connect(self._on_thumb_ready)

    # -- contents ------------------------------------------------------------
    def set_tracks(self, tracks: list[Track]) -> None:
        selected_path = ""
        current = self.currentRow()
        if current >= 0:
            selected_path = self.path_for_row(current)
        scroll_value = self.verticalScrollBar().value()
        self._tracks = list(tracks)
        self._rows_for_path = {}
        self._thumb_state = {}
        self._playing_rows = []

        self.setUpdatesEnabled(False)
        self.clearContents()
        self.setRowCount(len(self._tracks))
        for row, track in enumerate(self._tracks):
            self._rows_for_path.setdefault(track.path, []).append(row)

            art = QTableWidgetItem()
            art.setIcon(self._placeholder)
            art.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            art.setData(Qt.ItemDataRole.UserRole, track.path)

            title = QTableWidgetItem(track.display_title)
            title.setToolTip(track.path)
            title.setForeground(QColor(theme.TEXT))

            artist = QTableWidgetItem(track.display_artist)
            artist.setForeground(QColor(theme.TEXT_DIM))

            album = QTableWidgetItem(track.album or "—")
            album.setForeground(QColor(theme.FAINT))

            duration = QTableWidgetItem(
                format_duration(track.duration_ms) if track.duration_ms else "—"
            )
            duration.setForeground(QColor(theme.MUTED))
            duration.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )

            self.setItem(row, 0, art)
            self.setItem(row, 1, title)
            self.setItem(row, 2, artist)
            self.setItem(row, 3, album)
            self.setItem(row, 4, duration)

        self.setUpdatesEnabled(True)
        if selected_path:
            rows = self._rows_for_path.get(selected_path) or []
            if rows:
                self.selectRow(rows[0])
        if self._playing_path:
            self._paint_playing(self._playing_path, True)
        self.verticalScrollBar().setValue(scroll_value)
        QTimer.singleShot(0, self._request_visible_thumbs)

    def tracks(self) -> list[Track]:
        return list(self._tracks)

    def _layout_columns(self) -> None:
        """Let the title grow on wide windows, then give extra room to album."""
        width = self.viewport().width()
        if width <= 0:
            return
        header = self.horizontalHeader()
        fixed = (
            header.sectionSize(0) + header.sectionSize(2) + header.sectionSize(4)
        )
        title = max(280, min(760, width - fixed - 230))
        album = max(160, width - fixed - title)
        if header.sectionSize(1) != title:
            header.resizeSection(1, title)
        if header.sectionSize(3) != album:
            header.resizeSection(3, album)

    def playing_rows(self) -> list[int]:
        return self._playing_rows

    def refresh_theme(self) -> None:
        pal = self.palette()
        pal.setColor(pal.ColorRole.Highlight, QColor(0, 0, 0, 0))
        pal.setColor(pal.ColorRole.HighlightedText, QColor(theme.TEXT))
        self.setPalette(pal)
        self.viewport().setPalette(pal)
        self.viewport().update()

    def hovered_row(self) -> int:
        return self._hover_row

    def _on_entered(self, index) -> None:
        row = index.row()
        if row != self._hover_row:
            self._hover_row = row
            self.viewport().update()

    def leaveEvent(self, event) -> None:
        if self._hover_row != -1:
            self._hover_row = -1
            self.viewport().update()
        super().leaveEvent(event)

    def track_at(self, row: int) -> Track | None:
        if 0 <= row < len(self._tracks):
            return self._tracks[row]
        return None

    def path_for_row(self, row: int) -> str:
        item = self.item(row, 0)
        return str(item.data(Qt.ItemDataRole.UserRole)) if item else ""

    # -- playing highlight ---------------------------------------------------
    def set_playing_path(self, path: str, reveal: bool = True) -> None:
        if path == self._playing_path:
            if reveal:
                self._reveal_path(path)
            return
        if self._playing_path:
            self._paint_playing(self._playing_path, False)
        self._playing_path = path
        self._paint_playing(path, True)
        if reveal:
            self._reveal_path(path)

    def clear_playing(self) -> None:
        if self._playing_path:
            self._paint_playing(self._playing_path, False)
        self._playing_path = ""

    def refresh_accent(self) -> None:
        for row in self._playing_rows:
            title = self.item(row, 1)
            if title is not None:
                title.setForeground(QColor(theme.ACCENT))
        self.viewport().update()

    def _paint_playing(self, path: str, active: bool) -> None:
        rows = self._rows_for_path.get(path, [])
        if active and path == self._playing_path:
            self._playing_rows = list(rows)
        else:
            self._playing_rows = [row for row in self._playing_rows if row not in rows]
        for row in rows:
            title = self.item(row, 1)
            if title is not None:
                title.setForeground(
                    QColor(theme.ACCENT) if active else QColor(theme.TEXT)
                )
        self.viewport().update()

    def _reveal_path(self, path: str) -> None:
        rows = self._rows_for_path.get(path)
        if not rows:
            return
        row = rows[0]
        top = self.rowAt(0)
        bottom = self.rowAt(self.viewport().height() - 1)
        if top < 0 or row < top or row > bottom:
            self.scrollToItem(
                self.item(row, 1), QAbstractItemView.ScrollHint.PositionAtCenter
            )

    # -- thumbnails ----------------------------------------------------------
    def _request_visible_thumbs(self) -> None:
        if not self._tracks:
            return
        top = self.rowAt(0)
        if top < 0:
            top = 0
        bottom = self.rowAt(self.viewport().height() - 1)
        if bottom < 0:
            bottom = min(len(self._tracks) - 1, top + 16)
        for row in range(max(0, top - 3), min(len(self._tracks), bottom + 4)):
            self._ensure_thumbnail(row)

    def _ensure_thumbnail(self, row: int) -> None:
        path = self.path_for_row(row)
        if not path or path in self._thumb_state:
            return
        if self._thumbs.known(path):
            image = self._thumbs.peek(path)
            self._thumb_state[path] = "done"
            if image is not None:
                self._apply_icon(path, image)
            return
        self._thumb_state[path] = "pending"
        self._thumbs.request(path)

    def _on_thumb_ready(self, path: str, image: QImage) -> None:
        self._thumb_state[path] = "done"
        if image.isNull():
            return
        self._apply_icon(path, image)

    def _apply_icon(self, path: str, image: QImage) -> None:
        icon = self._icon_cache.get(path)
        if icon is None:
            icon = _square_icon(image)
            self._icon_cache[path] = icon
        for row in self._rows_for_path.get(path, []):
            item = self.item(row, 0)
            if item is not None:
                item.setIcon(icon)

    # -- interaction ---------------------------------------------------------
    def _on_double_clicked(self, index) -> None:
        self.playRequested.emit(index.row())

    def _on_context_menu(self, position: QPoint) -> None:
        row = self.rowAt(position.y())
        if row < 0:
            return
        self.selectRow(row)
        self.rowMenuRequested.emit(row, self.viewport().mapToGlobal(position))

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            row = self.currentRow()
            if row >= 0:
                self.playRequested.emit(row)
            return
        super().keyPressEvent(event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._layout_columns()
        self.setColumnHidden(3, self.viewport().width() < 700)
        self._request_visible_thumbs()

"""Right-side drawer showing the explicit "Playing Next" queue."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .library import Track
from .metadata import format_duration


class QueuePanel(QWidget):
    playRequested = Signal(int)
    removeRequested = Signal(int)
    moveRequested = Signal(int, int)  # source, target
    clearRequested = Signal()
    modeChanged = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("queuePanel")
        self.setMinimumWidth(280)
        self.setMaximumWidth(360)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 12)
        layout.setSpacing(10)

        header = QHBoxLayout()
        header.setSpacing(8)
        title = QLabel("PLAYING NEXT")
        title.setObjectName("queueTitle")
        self.count_label = QLabel("0")
        self.count_label.setObjectName("queueCount")
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(self.count_label)
        layout.addLayout(header)

        mode_row = QHBoxLayout()
        mode_row.setSpacing(6)
        self.manual_button = self._action_button("MANUAL")
        self.auto_button = self._action_button("AUTO")
        self.manual_button.setCheckable(True)
        self.auto_button.setCheckable(True)
        self.manual_button.clicked.connect(lambda: self.set_mode("manual"))
        self.auto_button.clicked.connect(lambda: self.set_mode("auto"))
        mode_row.addWidget(self.manual_button)
        mode_row.addWidget(self.auto_button)
        mode_row.addStretch(1)
        layout.addLayout(mode_row)

        self.now_playing = QLabel("NOW PLAYING: —")
        self.now_playing.setObjectName("queueNowPlaying")
        self.now_playing.setWordWrap(True)
        layout.addWidget(self.now_playing)

        self.hint = QLabel("")
        self.hint.setObjectName("queueHint")
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)

        self.list = QListWidget()
        self.list.setObjectName("queueList")
        self.list.setFrameShape(QFrame.Shape.NoFrame)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setDragEnabled(True)
        self.list.setAcceptDrops(True)
        self.list.setDropIndicatorShown(True)
        self.list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list.setUniformItemSizes(True)
        self.list.setAlternatingRowColors(False)
        self.list.setSpacing(2)
        self.list.itemDoubleClicked.connect(self._on_double_clicked)
        self.list.model().rowsMoved.connect(self._on_rows_moved)
        layout.addWidget(self.list, 1)

        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.up_button = self._action_button("UP")
        self.down_button = self._action_button("DOWN")
        self.remove_button = self._action_button("REMOVE")
        self.clear_button = self._action_button("CLEAR")
        self.up_button.clicked.connect(lambda: self._move_selected(-1))
        self.down_button.clicked.connect(lambda: self._move_selected(1))
        self.remove_button.clicked.connect(self._remove_selected)
        self.clear_button.clicked.connect(self.clearRequested)
        actions.addWidget(self.up_button)
        actions.addWidget(self.down_button)
        actions.addStretch(1)
        actions.addWidget(self.remove_button)
        actions.addWidget(self.clear_button)
        layout.addLayout(actions)

        self._mode = "manual"
        self._apply_mode()
        self._refresh_buttons()
        self.list.itemSelectionChanged.connect(self._refresh_buttons)

    def _action_button(self, text: str) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName("queueAction")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return button

    @property
    def mode(self) -> str:
        return self._mode

    def set_mode(self, mode: str) -> None:
        mode = "auto" if mode == "auto" else "manual"
        changed = mode != self._mode
        self._mode = mode
        self._apply_mode()
        if changed:
            self.modeChanged.emit(self._mode)

    def _apply_mode(self) -> None:
        manual = self._mode == "manual"
        self.manual_button.setChecked(manual)
        self.auto_button.setChecked(not manual)
        self.list.setDragEnabled(manual)
        self.list.setAcceptDrops(manual)
        self.list.setDragDropMode(
            QAbstractItemView.DragDropMode.InternalMove if manual
            else QAbstractItemView.DragDropMode.NoDragDrop
        )
        self.hint.setText(
            "Tracks you add with Play Next appear here. Drag or use arrows to reorder."
            if manual
            else "Shows what will play next in the current order (including shuffle)."
        )
        self._refresh_buttons()

    def set_now_playing(self, track: Track | None) -> None:
        if track is None:
            self.now_playing.setText("NOW PLAYING: —")
            self.now_playing.setToolTip("")
            return
        artist = track.display_artist
        text = track.display_title
        if artist:
            text = f"{text} — {artist}"
        self.now_playing.setText(f"NOW PLAYING: {text}")
        self.now_playing.setToolTip(text)

    def set_tracks(self, tracks: list[Track]) -> None:
        selected = self.list.currentRow()
        self.list.blockSignals(True)
        self.list.clear()
        for track in tracks:
            artist = track.display_artist
            label = f"{track.display_title}"
            if artist:
                label = f"{label}\n{artist}"
            duration = format_duration(track.duration_ms)
            item = QListWidgetItem(label)
            item.setToolTip(f"{track.display_title} — {artist}" if artist else track.display_title)
            item.setData(Qt.ItemDataRole.UserRole, track.path)
            item.setData(Qt.ItemDataRole.UserRole + 1, duration)
            item.setSizeHint(item.sizeHint().expandedTo(self._item_min_size()))
            item.setText(f"{track.display_title}  [{duration}]\n{artist}")
            self.list.addItem(item)
        self.list.blockSignals(False)
        if tracks:
            selected = min(max(0, selected), len(tracks) - 1)
            self.list.setCurrentRow(selected)
        self.count_label.setText(str(len(tracks)))
        self.hint.setVisible(not tracks)
        self._refresh_buttons()

    def _item_min_size(self):
        from PySide6.QtCore import QSize

        return QSize(0, 42)

    def _refresh_buttons(self) -> None:
        row = self.list.currentRow()
        count = self.list.count()
        has = row >= 0
        manual = getattr(self, "_mode", "manual") == "manual"
        self.up_button.setEnabled(manual and has and row > 0)
        self.down_button.setEnabled(manual and has and row < count - 1)
        self.remove_button.setEnabled(manual and has)
        self.clear_button.setEnabled(manual and count > 0)

    def _on_double_clicked(self, item: QListWidgetItem) -> None:
        row = self.list.row(item)
        if row >= 0 and self._mode == "manual":
            self.playRequested.emit(row)

    def _remove_selected(self) -> None:
        if self._mode != "manual":
            return
        row = self.list.currentRow()
        if row >= 0:
            self.removeRequested.emit(row)

    def _move_selected(self, delta: int) -> None:
        if self._mode != "manual":
            return
        row = self.list.currentRow()
        target = row + delta
        if row < 0 or target < 0 or target >= self.list.count():
            return
        self.moveRequested.emit(row, target)
        self.list.setCurrentRow(target)

    def _on_rows_moved(self, _parent, start: int, end: int, _dest, row: int) -> None:
        # Qt reports destination row in the post-removal coordinate space.
        if self._mode != "manual":
            return
        if start != end:
            # Single-row moves only; fall back to full refresh by ignoring.
            return
        target = row
        if start < row:
            target = row - 1
        if target == start:
            return
        self.moveRequested.emit(start, target)

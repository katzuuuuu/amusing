"""Content pages and dialogs for collections, smart rules and settings."""

from __future__ import annotations

import os

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from . import theme
from .library import Track
from .metadata import format_duration, human_size, read_track
from .store import NUMBER_OPS, SMART_FIELDS, TEXT_OPS
from .thumbs import ThumbnailManager
from .tracktable import TrackTable
from .widgets import CoverArt, ElidedLabel


def summarize_tracks(tracks: list[Track]) -> str:
    count = len(tracks)
    total_ms = sum(track.duration_ms for track in tracks)
    if total_ms <= 0:
        return f"{count:03d} TRACKS"
    minutes_total = int(round(total_ms / 60000))
    if minutes_total >= 60:
        hours, minutes = divmod(minutes_total, 60)
        length = f"{hours}H {minutes:02d}M"
    elif minutes_total >= 1:
        length = f"{minutes_total}M"
    else:
        length = "<1M"
    noun = "TRACK" if count == 1 else "TRACKS"
    return f"{count:03d} {noun}  //  {length}"


def _group_summary(tracks: list[Track], mode: str) -> str:
    """Track summary with a group count for album/artist views."""
    if mode == "albums":
        groups = len({(track.album.strip().casefold() or "~untagged") for track in tracks})
        noun = "ALBUM" if groups == 1 else "ALBUMS"
        return f"{groups:03d} {noun}  //  {summarize_tracks(tracks)}"
    if mode == "artists":
        groups = len({track.display_artist.casefold() for track in tracks})
        noun = "ARTIST" if groups == 1 else "ARTISTS"
        return f"{groups:03d} {noun}  //  {summarize_tracks(tracks)}"
    return summarize_tracks(tracks)


class CollectionPage(QWidget):
    addTracksRequested = Signal()
    editRulesRequested = Signal()
    rerollRequested = Signal()
    rescanRequested = Signal()
    backRequested = Signal()
    playAllRequested = Signal()
    shuffleAllRequested = Signal()
    trackPlayRequested = Signal(int)
    trackMenuRequested = Signal(object, object)  # Track, global QPoint

    def __init__(self, thumbs: ThumbnailManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("collectionPage")
        self.mode = "all"
        self.tracks: list[Track] = []
        self._all_tracks: list[Track] = []
        self.playlist_id = ""
        self._empty_title = "Nothing here yet"
        self._empty_body = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 28, 36, 14)
        layout.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(10)
        titles = QVBoxLayout()
        titles.setSpacing(4)
        self.eyebrow = QLabel("DATABASE // LOCAL INDEX")
        self.eyebrow.setObjectName("eyebrow")
        self.title_label = ElidedLabel("LIBRARY")
        self.title_label.setObjectName("pageTitle")
        self.subtitle_label = QLabel("")
        self.subtitle_label.setObjectName("pageSubtitle")
        titles.addWidget(self.eyebrow)
        titles.addWidget(self.title_label)
        titles.addWidget(self.subtitle_label)
        header.addLayout(titles, 1)

        self.back_button = self._ghost("‹ BACK")
        self.back_button.setObjectName("ghostSmall")
        self.back_button.setVisible(False)
        self.back_button.clicked.connect(self.backRequested)

        self.play_all_button = QPushButton("▶  PLAY ALL")
        self.play_all_button.setObjectName("playAll")
        self.play_all_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.play_all_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.play_all_button.setToolTip("Play every track in this view")
        self.play_all_button.clicked.connect(
            lambda checked=False: self.playAllRequested.emit()
        )

        self.shuffle_all_button = self._ghost("SHUFFLE")
        self.shuffle_all_button.setObjectName("ghostSmall")
        self.shuffle_all_button.setToolTip("Start a shuffled queue for this view")
        self.shuffle_all_button.clicked.connect(
            lambda checked=False: self.shuffleAllRequested.emit()
        )

        self.add_button = self._ghost("+ ADD TRACKS")
        self.edit_button = self._ghost("EDIT RULES")
        self.reroll_button = self._ghost("NEW PICKS")
        self.rescan_button = self._ghost("RESCAN")

        self.add_button.clicked.connect(self.addTracksRequested)
        self.edit_button.clicked.connect(self.editRulesRequested)
        self.reroll_button.clicked.connect(self.rerollRequested)
        self.rescan_button.clicked.connect(self.rescanRequested)

        header.addWidget(self.back_button, 0, Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(self.play_all_button, 0, Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(self.shuffle_all_button, 0, Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(self.add_button, 0, Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(self.edit_button, 0, Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(self.reroll_button, 0, Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(self.rescan_button, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(header)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(14)
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText("SEARCH LIBRARY_")
        self.search.setClearButtonEnabled(False)
        self.search.setFixedWidth(330)
        self.search.textChanged.connect(self._apply_filter)
        self.search.returnPressed.connect(self._play_first_match)
        self.note_label = QLabel("")
        self.note_label.setObjectName("pageNote")
        self.note_label.setVisible(False)
        self.meta_label = QLabel("SORT // ALBUM ARTIST")
        self.meta_label.setObjectName("headerMeta")
        toolbar.addWidget(self.search)
        toolbar.addWidget(self.note_label)
        toolbar.addStretch(1)
        toolbar.addWidget(self.meta_label)
        layout.addLayout(toolbar)

        hairline = QFrame()
        hairline.setObjectName("hairline")
        hairline.setFixedHeight(1)
        layout.addWidget(hairline)

        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)

        self.table = TrackTable(thumbs)
        self.table.playRequested.connect(self.trackPlayRequested)
        self.table.rowMenuRequested.connect(self._on_row_menu)
        self.stack.addWidget(self.table)

        empty = QWidget()
        empty_layout = QVBoxLayout(empty)
        empty_layout.setContentsMargins(0, 0, 0, 0)
        empty_layout.addStretch(1)
        self.empty_icon = QLabel("◇")
        self.empty_icon.setObjectName("emptyIcon")
        self.empty_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_title = QLabel("NOTHING HERE YET")
        self.empty_title.setObjectName("emptyTitle")
        self.empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_body = QLabel("")
        self.empty_body.setObjectName("emptyBody")
        self.empty_body.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_body.setWordWrap(True)
        empty_layout.addWidget(self.empty_icon)
        empty_layout.addWidget(self.empty_title)
        empty_layout.addWidget(self.empty_body)
        self.empty_action = QPushButton("CLEAR SEARCH")
        self.empty_action.setObjectName("ghostSmall")
        self.empty_action.setCursor(Qt.CursorShape.PointingHandCursor)
        self.empty_action.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.empty_action.clicked.connect(self.search.clear)
        self.empty_action.setVisible(False)
        empty_layout.addWidget(
            self.empty_action, 0, Qt.AlignmentFlag.AlignHCenter
        )
        empty_layout.addStretch(2)
        self.stack.addWidget(empty)
        self._empty = empty

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        width = self.width()
        top = QLinearGradient(0, 0, width * 0.72, 190)
        c0 = QColor(theme.ACCENT); c0.setAlpha(22)
        c1 = QColor(theme.INDIGO); c1.setAlpha(8)
        c2 = QColor(theme.BG); c2.setAlpha(0)
        top.setColorAt(0.0, c0)
        top.setColorAt(0.55, c1)
        top.setColorAt(1.0, c2)
        painter.fillRect(QRectF(0, 0, width, 190), top)
        right = QLinearGradient(width, 0, width * 0.55, 225)
        r0 = QColor(theme.VIOLET); r0.setAlpha(15)
        r1 = QColor(theme.BG); r1.setAlpha(0)
        right.setColorAt(0.0, r0)
        right.setColorAt(1.0, r1)
        painter.fillRect(QRectF(0, 0, width, 225), right)
        painter.end()

    def _ghost(self, text: str) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName("ghost")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return button

    # -- configuration -------------------------------------------------------
    def configure(self, mode: str, title: str, playlist_id: str = "") -> None:
        self.mode = mode
        self.playlist_id = playlist_id
        self.title_label.setText(title)
        placeholders = {
            "all": "SEARCH LIBRARY_",
            "albums": "SEARCH ALBUMS_",
            "artists": "SEARCH ARTISTS_",
            "favorites": "SEARCH FAVORITES_",
            "album": "SEARCH ALBUM_",
            "artist": "SEARCH ARTIST_",
            "manual": "SEARCH PLAYLIST_",
            "smart": "SEARCH PLAYLIST_",
            "random": "SEARCH PLAYLIST_",
            "folder": "SEARCH FOLDER_",
        }
        self.search.setPlaceholderText(placeholders.get(mode, "SEARCH COLLECTION_"))
        eyebrows = {
            "all": "DATABASE // LOCAL INDEX",
            "albums": "DATABASE // ALBUM INDEX",
            "artists": "DATABASE // ARTIST INDEX",
            "favorites": "DATABASE // FAVORITES",
            "album": "FILTER // ALBUM",
            "artist": "FILTER // ARTIST",
            "manual": "PLAYLIST // MANUAL",
            "smart": "PLAYLIST // SMART",
            "random": "PLAYLIST // RANDOM",
            "folder": "PLAYLIST // FOLDER",
        }
        self.eyebrow.setText(eyebrows.get(mode, "DATABASE // COLLECTION"))
        meta = {
            "all": "SORT // ALBUM ARTIST",
            "albums": "GROUP // ALBUM",
            "artists": "GROUP // ARTIST",
            "favorites": "ORDER // ADDED",
            "album": "FILTER // TRACK ORDER",
            "artist": "FILTER // ALBUM ORDER",
            "manual": "SOURCE // COLLECTION",
            "smart": "SOURCE // COLLECTION",
            "random": "SOURCE // COLLECTION",
            "folder": "SOURCE // FILESYSTEM",
        }
        self.meta_label.setText(meta.get(mode, "SOURCE // COLLECTION"))
        self.back_button.setVisible(mode in ("album", "artist"))
        self.add_button.setVisible(mode == "manual")
        self.edit_button.setVisible(mode == "smart")
        self.reroll_button.setVisible(mode == "random")
        self.rescan_button.setVisible(mode == "folder")

        empty_text = {
            "all": (
                "LIBRARY EMPTY",
                "Add a music folder in Settings, or press Ctrl+O to open a file.",
            ),
            "albums": (
                "NO ALBUMS INDEXED",
                "Add a music folder in Settings to build the album index.",
            ),
            "artists": (
                "NO ARTISTS INDEXED",
                "Add a music folder in Settings to build the artist index.",
            ),
            "favorites": (
                "NO FAVORITES YET",
                "Use the star in the player bar to keep a track here.",
            ),
            "album": (
                "ALBUM EMPTY",
                "No tracks from this album are in the library.",
            ),
            "artist": (
                "ARTIST EMPTY",
                "No tracks from this artist are in the library.",
            ),
            "manual": (
                "PLAYLIST EMPTY",
                "Use Add tracks to pick something from your library.",
            ),
            "smart": (
                "NO MATCHES",
                "Edit the rules to pull tracks from your library automatically.",
            ),
            "random": (
                "NO PICKS",
                "Add a music folder in Settings, or press New picks.",
            ),
            "folder": (
                "NO AUDIO HERE",
                "This folder does not contain any supported audio files.",
            ),
        }
        self._empty_title, self._empty_body = empty_text.get(mode, empty_text["all"])
        self.empty_title.setText(self._empty_title)
        self.empty_body.setText(self._empty_body)

        if self.search.text():
            self.search.blockSignals(True)
            self.search.clear()
            self.search.blockSignals(False)

    def set_tracks(self, tracks: list[Track], playing_path: str = "") -> None:
        self._all_tracks = list(tracks)
        self._apply_filter()
        if playing_path:
            self.table.set_playing_path(playing_path, reveal=False)

    # -- search --------------------------------------------------------------
    @staticmethod
    def _haystack(track: Track) -> str:
        return " ".join(
            (
                track.display_title,
                track.display_artist,
                track.album,
                track.artist,
                track.genre,
                os.path.basename(track.path),
            )
        ).casefold()

    def _apply_filter(self, *args) -> None:
        query = self.search.text().strip()
        needle = query.casefold()
        if needle:
            shown = [track for track in self._all_tracks if needle in self._haystack(track)]
        else:
            shown = list(self._all_tracks)

        self.tracks = shown
        if needle:
            self.subtitle_label.setText(
                f"{len(shown):03d} / {len(self._all_tracks):03d} MATCHES"
            )
        else:
            self.subtitle_label.setText(_group_summary(shown, self.mode))

        has_tracks = bool(shown)
        self.play_all_button.setEnabled(has_tracks)
        self.shuffle_all_button.setEnabled(has_tracks)
        self.empty_action.setVisible(bool(needle))
        self.table.set_tracks(shown)
        if needle:
            self.empty_title.setText("NO MATCHES")
            self.empty_body.setText(f"No track in this collection matches “{query}”.")
        else:
            self.empty_title.setText(self._empty_title)
            self.empty_body.setText(self._empty_body)
        self.stack.setCurrentWidget(self.table if shown else self._empty)
        if needle:
            self.table.scrollToTop()

    def _play_first_match(self) -> None:
        if self.tracks:
            self.trackPlayRequested.emit(0)

    def set_playing_path(self, path: str, reveal: bool = True) -> None:
        self.table.set_playing_path(path, reveal)

    def set_note(self, text: str, error: bool = False) -> None:
        self.note_label.setText(text)
        self.note_label.setProperty("error", error)
        self.note_label.style().unpolish(self.note_label)
        self.note_label.style().polish(self.note_label)
        self.note_label.setVisible(bool(text))

    def refresh_accent(self) -> None:
        self.table.refresh_accent()
        if hasattr(self.table, "refresh_theme"):
            self.table.refresh_theme()

    def _on_row_menu(self, row: int, position) -> None:
        track = self.table.track_at(row)
        if track is not None:
            self.trackMenuRequested.emit(track, position)


class SettingsPage(QWidget):
    addSourceRequested = Signal()
    removeSourceRequested = Signal(str)
    rescanRequested = Signal()
    clearCacheRequested = Signal()
    accentChangeRequested = Signal(str)
    backgroundImageRequested = Signal()
    backgroundClearRequested = Signal()
    backgroundEnabledChanged = Signal(bool)
    backgroundOpacityChanged = Signal(int)
    watchLibraryChanged = Signal(bool)
    autoCacheOnScanChanged = Signal(bool)
    buildCacheRequested = Signal()
    pauseCacheRequested = Signal()
    resumeCacheRequested = Signal()
    cancelCacheRequested = Signal()
    closeToTrayChanged = Signal(bool)
    discordRpcChanged = Signal(bool)
    discordRpcClientIdChanged = Signal(str)
    saveThemeRequested = Signal(str)
    applyThemeRequested = Signal(str)
    deleteThemeRequested = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(scroll)

        body = QWidget()
        scroll.setWidget(body)
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)
        column = QWidget()
        column.setMinimumWidth(860)
        column.setMaximumWidth(920)
        column.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        body_layout.addWidget(
            column,
            0,
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft,
        )
        body_layout.addStretch(1)
        layout = QVBoxLayout(column)
        layout.setContentsMargins(36, 28, 36, 30)
        layout.setSpacing(16)

        eyebrow = QLabel("SYSTEM // PREFERENCES")
        eyebrow.setObjectName("eyebrow")
        layout.addWidget(eyebrow)
        title = QLabel("SETTINGS")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        intro = QLabel("Local configuration. Nothing leaves this machine.")
        intro.setObjectName("pageSubtitle")
        layout.addWidget(intro)

        # Theming card
        theming_card = self._card()
        theming_layout = theming_card.layout()
        theming_heading = QLabel("THEMING")
        theming_heading.setObjectName("cardTitle")
        theming_description = QLabel(
            "Accent colors and background image. Pick a preset, choose a custom color, "
            "or save/load a named theme (colors + background)."
        )
        theming_description.setObjectName("cardBody")
        theming_description.setWordWrap(True)
        theming_layout.addWidget(theming_heading)
        theming_layout.addWidget(theming_description)

        accent_label = QLabel("ACCENT")
        accent_label.setObjectName("sectionTitle")
        theming_layout.addWidget(accent_label)

        preset_row = QHBoxLayout()
        preset_row.setSpacing(8)
        self.accent_presets: list[tuple[str, str, QPushButton]] = []
        for name, value in theme.ACCENT_PRESETS:
            button = QPushButton(name)
            button.setObjectName("ghostSmall")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setToolTip(value)
            button.clicked.connect(
                lambda _checked=False, accent=value: self._commit_accent(accent)
            )
            preset_row.addWidget(button)
            self.accent_presets.append((name, value.upper(), button))
        preset_row.addStretch(1)
        theming_layout.addLayout(preset_row)

        accent_row = QHBoxLayout()
        accent_row.setSpacing(8)
        self.accent_swatch = QPushButton()
        self.accent_swatch.setObjectName("colorSwatch")
        self.accent_swatch.setFixedSize(30, 30)
        self.accent_swatch.setCursor(Qt.CursorShape.PointingHandCursor)
        self.accent_swatch.setToolTip("Choose an accent color")
        self.accent_swatch.clicked.connect(self._choose_accent)
        self.accent_edit = QLineEdit(theme.ACCENT)
        self.accent_edit.setObjectName("accentHex")
        self.accent_edit.setFixedWidth(110)
        self.accent_edit.setMaxLength(9)
        self.accent_edit.setPlaceholderText("#426BFF")
        self.accent_edit.returnPressed.connect(self._apply_accent_text)
        self.accent_apply = QPushButton("SET")
        self.accent_apply.setObjectName("ghostSmall")
        self.accent_apply.setCursor(Qt.CursorShape.PointingHandCursor)
        self.accent_apply.clicked.connect(self._apply_accent_text)
        accent_row.addWidget(self.accent_swatch)
        accent_row.addWidget(self.accent_edit)
        accent_row.addWidget(self.accent_apply)
        accent_row.addStretch(1)
        theming_layout.addLayout(accent_row)

        bg_label = QLabel("BACKGROUND")
        bg_label.setObjectName("sectionTitle")
        theming_layout.addWidget(bg_label)

        path_row = QHBoxLayout()
        path_row.setSpacing(8)
        self.bg_path_label = ElidedLabel("NO IMAGE SELECTED")
        self.bg_path_label.setObjectName("cardBody")
        self.bg_path_label.setMinimumWidth(120)
        self.choose_bg_button = QPushButton("CHOOSE IMAGE")
        self.choose_bg_button.setObjectName("ghostSmall")
        self.choose_bg_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.choose_bg_button.clicked.connect(self.backgroundImageRequested)
        self.clear_bg_button = QPushButton("CLEAR")
        self.clear_bg_button.setObjectName("ghostSmall")
        self.clear_bg_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_bg_button.clicked.connect(self.backgroundClearRequested)
        path_row.addWidget(self.bg_path_label, 1)
        path_row.addWidget(self.choose_bg_button)
        path_row.addWidget(self.clear_bg_button)
        theming_layout.addLayout(path_row)

        toggle_row = QHBoxLayout()
        toggle_row.setSpacing(12)
        self.bg_enabled = QCheckBox("ENABLE BACKGROUND")
        self.bg_enabled.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bg_enabled.toggled.connect(self.backgroundEnabledChanged)
        toggle_row.addWidget(self.bg_enabled)
        toggle_row.addStretch(1)
        theming_layout.addLayout(toggle_row)

        opacity_row = QHBoxLayout()
        opacity_row.setSpacing(10)
        opacity_label = QLabel("DIM")
        opacity_label.setObjectName("cardBody")
        self.bg_opacity = QSlider(Qt.Orientation.Horizontal)
        self.bg_opacity.setRange(0, 90)
        self.bg_opacity.setSingleStep(5)
        self.bg_opacity.setPageStep(10)
        self.bg_opacity.valueChanged.connect(self.backgroundOpacityChanged)
        self.bg_opacity_value = QLabel("35%")
        self.bg_opacity_value.setObjectName("cardBody")
        self.bg_opacity_value.setMinimumWidth(44)
        opacity_row.addWidget(opacity_label)
        opacity_row.addWidget(self.bg_opacity, 1)
        opacity_row.addWidget(self.bg_opacity_value)
        theming_layout.addLayout(opacity_row)

        self.bg_status = QLabel("")
        self.bg_status.setObjectName("pageNote")
        self.bg_status.setVisible(False)
        theming_layout.addWidget(self.bg_status)

        saved_label = QLabel("SAVED THEMES")
        saved_label.setObjectName("sectionTitle")
        theming_layout.addWidget(saved_label)

        saved_row = QHBoxLayout()
        saved_row.setSpacing(8)
        self.theme_preset_combo = QComboBox()
        self.theme_preset_combo.setMinimumWidth(220)
        self.save_theme_button = QPushButton("SAVE THEME")
        self.save_theme_button.setObjectName("ghostSmall")
        self.save_theme_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_theme_button.clicked.connect(self._save_theme_clicked)
        self.apply_theme_button = QPushButton("APPLY")
        self.apply_theme_button.setObjectName("ghostSmall")
        self.apply_theme_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.apply_theme_button.clicked.connect(self._apply_theme_clicked)
        self.delete_theme_button = QPushButton("DELETE")
        self.delete_theme_button.setObjectName("ghostSmall")
        self.delete_theme_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.delete_theme_button.clicked.connect(self._delete_theme_clicked)
        saved_row.addWidget(self.theme_preset_combo, 1)
        saved_row.addWidget(self.save_theme_button)
        saved_row.addWidget(self.apply_theme_button)
        saved_row.addWidget(self.delete_theme_button)
        theming_layout.addLayout(saved_row)

        self.theme_status = QLabel("")
        self.theme_status.setObjectName("pageNote")
        self.theme_status.setVisible(False)
        theming_layout.addWidget(self.theme_status)

        layout.addWidget(theming_card)
        self.set_accent(theme.ACCENT)



        # Sources card
        sources_card = self._card()
        sources_layout = sources_card.layout()
        heading = QLabel("LIBRARY SOURCES")
        heading.setObjectName("cardTitle")
        description = QLabel(
            "Folders that make up your library. They are remembered between launches "
            "and scanned in the background."
        )
        description.setObjectName("cardBody")
        description.setWordWrap(True)
        sources_layout.addWidget(heading)
        sources_layout.addWidget(description)

        self.sources_box = QVBoxLayout()
        self.sources_box.setSpacing(6)
        sources_layout.addLayout(self.sources_box)

        self.no_sources_label = QLabel("NO SOURCE FOLDERS CONFIGURED")
        self.no_sources_label.setObjectName("cardBody")
        self.sources_box.addWidget(self.no_sources_label)

        source_actions = QHBoxLayout()
        source_actions.setSpacing(8)
        self.add_source_button = QPushButton("ADD FOLDER")
        self.add_source_button.setObjectName("primary")
        self.add_source_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_source_button.clicked.connect(self.addSourceRequested)
        self.rescan_button = QPushButton("RESCAN")
        self.rescan_button.setObjectName("ghost")
        self.rescan_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.rescan_button.clicked.connect(self.rescanRequested)
        source_actions.addWidget(self.add_source_button)
        source_actions.addWidget(self.rescan_button)
        source_actions.addStretch(1)
        sources_layout.addLayout(source_actions)

        self.watch_library = QCheckBox("AUTO-UPDATE LIBRARY WHEN FILES CHANGE")
        self.watch_library.setCursor(Qt.CursorShape.PointingHandCursor)
        self.watch_library.toggled.connect(self.watchLibraryChanged)
        sources_layout.addWidget(self.watch_library)

        self.auto_cache_scan = QCheckBox("AUTO-CACHE NEW TRACKS FOUND BY WATCHER")
        self.auto_cache_scan.setCursor(Qt.CursorShape.PointingHandCursor)
        self.auto_cache_scan.toggled.connect(self.autoCacheOnScanChanged)
        sources_layout.addWidget(self.auto_cache_scan)

        self.scan_status = QLabel("")
        self.scan_status.setObjectName("pageNote")
        self.scan_status.setVisible(False)
        sources_layout.addWidget(self.scan_status)
        layout.addWidget(sources_card)

        # Cache card
        cache_card = self._card()
        cache_layout = cache_card.layout()
        cache_heading = QLabel("LOCAL CACHE")
        cache_heading.setObjectName("cardTitle")
        cache_description = QLabel(
            "Waveform peaks and artwork thumbnails are cached so reopening a track "
            "is instant. Clearing them is safe; they rebuild on demand."
        )
        cache_description.setObjectName("cardBody")
        cache_description.setWordWrap(True)
        cache_layout.addWidget(cache_heading)
        cache_layout.addWidget(cache_description)

        cache_row = QHBoxLayout()
        cache_row.setSpacing(8)
        self.cache_label = QLabel("0 B")
        self.cache_label.setObjectName("cardBody")
        self.clear_cache_button = QPushButton("CLEAR CACHE")
        self.clear_cache_button.setObjectName("ghost")
        self.clear_cache_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_cache_button.clicked.connect(self.clearCacheRequested)
        cache_row.addWidget(self.cache_label)
        cache_row.addStretch(1)
        cache_row.addWidget(self.clear_cache_button)
        cache_layout.addLayout(cache_row)

        build_row = QHBoxLayout()
        build_row.setSpacing(8)
        self.build_cache_button = QPushButton("BUILD CACHE")
        self.build_cache_button.setObjectName("ghost")
        self.build_cache_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.build_cache_button.clicked.connect(self.buildCacheRequested)
        self.pause_cache_button = QPushButton("PAUSE")
        self.pause_cache_button.setObjectName("ghost")
        self.pause_cache_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pause_cache_button.clicked.connect(self._toggle_pause_cache)
        self.cancel_cache_button = QPushButton("CANCEL")
        self.cancel_cache_button.setObjectName("ghostSmall")
        self.cancel_cache_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_cache_button.clicked.connect(self.cancelCacheRequested)
        build_row.addWidget(self.build_cache_button)
        build_row.addWidget(self.pause_cache_button)
        build_row.addWidget(self.cancel_cache_button)
        build_row.addStretch(1)
        cache_layout.addLayout(build_row)

        self.cache_progress = QProgressBar()
        self.cache_progress.setRange(0, 100)
        self.cache_progress.setValue(0)
        self.cache_progress.setTextVisible(False)
        self.cache_progress.setVisible(False)
        self.cache_progress.setFixedHeight(8)
        cache_layout.addWidget(self.cache_progress)

        self.cache_status = QLabel("")
        self.cache_status.setObjectName("pageNote")
        self.cache_status.setVisible(False)
        cache_layout.addWidget(self.cache_status)
        layout.addWidget(cache_card)

        self._cache_paused = False

        # Behavior card
        behavior_card = self._card()
        behavior_layout = behavior_card.layout()
        behavior_heading = QLabel("BEHAVIOR")
        behavior_heading.setObjectName("cardTitle")
        behavior_description = QLabel(
            "Desktop integration options. Close-to-tray keeps playback and MPRIS active "
            "when the window is hidden."
        )
        behavior_description.setObjectName("cardBody")
        behavior_description.setWordWrap(True)
        behavior_layout.addWidget(behavior_heading)
        behavior_layout.addWidget(behavior_description)

        self.close_to_tray = QCheckBox("CLOSE TO TRAY (KEEP PLAYING IN BACKGROUND)")
        self.close_to_tray.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_to_tray.toggled.connect(self.closeToTrayChanged)
        behavior_layout.addWidget(self.close_to_tray)

        self.close_to_tray_status = QLabel("")
        self.close_to_tray_status.setObjectName("pageNote")
        self.close_to_tray_status.setVisible(False)
        behavior_layout.addWidget(self.close_to_tray_status)

        layout.addWidget(behavior_card)

        # Experimental / optional integrations card
        experimental_card = self._card()
        experimental_layout = experimental_card.layout()
        experimental_heading = QLabel("EXPERIMENTAL / OPTIONAL")
        experimental_heading.setObjectName("cardTitle")
        experimental_description = QLabel(
            "Optional integrations that depend on external apps. Kept experimental; "
            "behavior may vary across clients/environments."
        )
        experimental_description.setObjectName("cardBody")
        experimental_description.setWordWrap(True)
        experimental_layout.addWidget(experimental_heading)
        experimental_layout.addWidget(experimental_description)

        self.discord_rpc = QCheckBox("DISCORD RICH PRESENCE (LOCAL DISCORD IPC)")
        self.discord_rpc.setCursor(Qt.CursorShape.PointingHandCursor)
        self.discord_rpc.toggled.connect(self.discordRpcChanged)
        experimental_layout.addWidget(self.discord_rpc)

        discord_row = QHBoxLayout()
        discord_row.setSpacing(8)
        discord_label = QLabel("CLIENT ID")
        discord_label.setObjectName("cardBody")
        self.discord_client_id = QLineEdit()
        self.discord_client_id.setPlaceholderText("DISCORD APPLICATION CLIENT ID")
        self.discord_client_id.editingFinished.connect(self._emit_discord_client_id)
        discord_row.addWidget(discord_label)
        discord_row.addWidget(self.discord_client_id, 1)
        experimental_layout.addLayout(discord_row)

        self.discord_status = QLabel(
            "Optional/local. Uses the Discord app client ID you provide (no verification needed, "
            "but the app name/assets come from that Discord app)."
        )
        self.discord_status.setObjectName("pageNote")
        self.discord_status.setVisible(True)
        experimental_layout.addWidget(self.discord_status)
        layout.addWidget(experimental_card)

        # Library stats card
        stats_card = self._card()
        stats_layout = stats_card.layout()
        stats_heading = QLabel("DATABASE")
        stats_heading.setObjectName("cardTitle")
        stats_layout.addWidget(stats_heading)
        self.library_label = QLabel("0 tracks")
        self.library_label.setObjectName("cardBody")
        stats_layout.addWidget(self.library_label)
        layout.addWidget(stats_card)

        layout.addStretch(1)

    def _card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(10)
        return card

    # -- updates -------------------------------------------------------------
    def _save_theme_clicked(self) -> None:
        name, ok = QInputDialog.getText(self, "Save theme", "Theme name:")
        if not ok:
            return
        name = (name or "").strip()
        if not name:
            self.set_theme_status("THEME NAME REQUIRED")
            return
        self.saveThemeRequested.emit(name)

    def _apply_theme_clicked(self) -> None:
        name = str(self.theme_preset_combo.currentData() or "").strip()
        if not name:
            self.set_theme_status("NO SAVED THEME SELECTED")
            return
        self.applyThemeRequested.emit(name)

    def _delete_theme_clicked(self) -> None:
        name = str(self.theme_preset_combo.currentData() or "").strip()
        if not name:
            self.set_theme_status("NO SAVED THEME SELECTED")
            return
        self.deleteThemeRequested.emit(name)

    def set_theme_presets(self, names: list[str], current: str = "") -> None:
        self.theme_preset_combo.blockSignals(True)
        self.theme_preset_combo.clear()
        for name in names:
            self.theme_preset_combo.addItem(name, name)
        if current:
            idx = self.theme_preset_combo.findData(current)
            if idx >= 0:
                self.theme_preset_combo.setCurrentIndex(idx)
        self.theme_preset_combo.blockSignals(False)
        has = self.theme_preset_combo.count() > 0
        self.apply_theme_button.setEnabled(has)
        self.delete_theme_button.setEnabled(has)

    def set_theme_status(self, text: str) -> None:
        self.theme_status.setText(text)
        self.theme_status.setVisible(bool(text))

    def set_accent(self, value: str) -> None:
        accent = theme.normalize_hex(value) or theme.DEFAULT_ACCENT
        self.accent_edit.blockSignals(True)
        self.accent_edit.setText(accent)
        self.accent_edit.blockSignals(False)
        self._set_accent_invalid(False)
        self.accent_swatch.setStyleSheet(
            "QPushButton#colorSwatch {"
            f"background: {accent};"
            f"border: 1px solid {theme.BORDER};"
            "border-radius: 0px;"
            "}"
            "QPushButton#colorSwatch:hover {"
            f"border-color: {theme.TEXT};"
            "}"
        )
        for _name, value, button in getattr(self, "accent_presets", []):
            active = value == accent.upper()
            if active:
                button.setStyleSheet(
                    f"QPushButton#ghostSmall {{ color: {theme.TEXT}; border-color: {accent}; }}"
                )
            else:
                button.setStyleSheet("")

    def _set_accent_invalid(self, invalid: bool) -> None:
        self.accent_edit.setProperty("invalid", invalid)
        self.accent_edit.style().unpolish(self.accent_edit)
        self.accent_edit.style().polish(self.accent_edit)

    def _apply_accent_text(self) -> None:
        self._commit_accent(self.accent_edit.text())

    def _choose_accent(self) -> None:
        current = QColor(self.accent_edit.text())
        if not current.isValid():
            current = QColor(theme.ACCENT)
        dialog = QColorDialog(current, self)
        dialog.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog)
        dialog.setWindowTitle("ACCENT SIGNAL")
        dialog.setFont(QFont(theme.FONT_FAMILY, 10))
        for label in dialog.findChildren(QLabel):
            label.setText(label.text().upper())
        if dialog.exec() == QDialog.DialogCode.Accepted:
            color = dialog.selectedColor()
            if color.isValid():
                self._commit_accent(color.name())
        dialog.deleteLater()

    def _commit_accent(self, value: str) -> None:
        accent = theme.normalize_hex(value)
        if accent is None:
            self._set_accent_invalid(True)
            return
        self._set_accent_invalid(False)
        self.set_accent(accent)
        self.accentChangeRequested.emit(accent)

    def set_sources(self, sources: list[str]) -> None:
        while self.sources_box.count():
            item = self.sources_box.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

        if not sources:
            label = QLabel("NO SOURCE FOLDERS CONFIGURED")
            label.setObjectName("cardBody")
            self.sources_box.addWidget(label)
        else:
            for source in sources:
                row = QWidget()
                row.setObjectName("cardRow")
                row_layout = QHBoxLayout(row)
                row_layout.setContentsMargins(0, 0, 0, 0)
                row_layout.setSpacing(10)
                path_label = QLabel(source)
                path_label.setObjectName("sourcePath")
                path_label.setWordWrap(True)
                path_label.setSizePolicy(
                    QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
                )
                remove = QPushButton("REMOVE")
                remove.setObjectName("ghostSmall")
                remove.setCursor(Qt.CursorShape.PointingHandCursor)
                remove.clicked.connect(
                    lambda checked=False, path=source: self.removeSourceRequested.emit(path)
                )
                row_layout.addWidget(path_label, 1)
                row_layout.addWidget(remove, 0, Qt.AlignmentFlag.AlignTop)
                self.sources_box.addWidget(row)

        self.rescan_button.setEnabled(bool(sources))

    def set_library_count(self, count: int) -> None:
        self.library_label.setText(f"{count:03d} TRACK{'S' if count != 1 else ''} IN LIBRARY")

    def set_cache_size(self, text: str) -> None:
        self.cache_label.setText(text)

    def set_scan_status(self, text: str) -> None:
        self.scan_status.setText(text)
        self.scan_status.setProperty("error", False)
        self.scan_status.style().unpolish(self.scan_status)
        self.scan_status.style().polish(self.scan_status)
        self.scan_status.setVisible(bool(text))

    def set_status(self, text: str) -> None:
        self.scan_status.setText(text)
        self.scan_status.setProperty("error", bool(text))
        self.scan_status.style().unpolish(self.scan_status)
        self.scan_status.style().polish(self.scan_status)
        self.scan_status.setVisible(bool(text))

    def set_background(self, path: str, enabled: bool, opacity: int) -> None:
        self.bg_path_label.setText(path or "NO IMAGE SELECTED")
        self.bg_path_label.setToolTip(path or "")
        self.bg_enabled.blockSignals(True)
        self.bg_enabled.setChecked(bool(enabled))
        self.bg_enabled.blockSignals(False)
        opacity = max(0, min(90, int(opacity)))
        self.bg_opacity.blockSignals(True)
        self.bg_opacity.setValue(opacity)
        self.bg_opacity.blockSignals(False)
        self.bg_opacity_value.setText(f"{opacity}%")

    def set_background_status(self, text: str) -> None:
        self.bg_status.setText(text)
        self.bg_status.setProperty("error", bool(text))
        self.bg_status.style().unpolish(self.bg_status)
        self.bg_status.style().polish(self.bg_status)
        self.bg_status.setVisible(bool(text))

    def set_watch_library(self, enabled: bool) -> None:
        self.watch_library.blockSignals(True)
        self.watch_library.setChecked(bool(enabled))
        self.watch_library.blockSignals(False)

    def set_auto_cache_on_scan(self, enabled: bool) -> None:
        self.auto_cache_scan.blockSignals(True)
        self.auto_cache_scan.setChecked(bool(enabled))
        self.auto_cache_scan.blockSignals(False)

    def set_close_to_tray(self, enabled: bool, *, available: bool = True) -> None:
        self.close_to_tray.blockSignals(True)
        self.close_to_tray.setChecked(bool(enabled))
        self.close_to_tray.blockSignals(False)
        self.close_to_tray.setEnabled(bool(available))
        if not available:
            self.close_to_tray_status.setText("SYSTEM TRAY NOT AVAILABLE ON THIS SESSION")
            self.close_to_tray_status.setVisible(True)
        else:
            self.close_to_tray_status.setText("")
            self.close_to_tray_status.setVisible(False)

    def _emit_discord_client_id(self) -> None:
        self.discordRpcClientIdChanged.emit(self.discord_client_id.text().strip())

    def set_discord_rpc(self, enabled: bool, client_id: str = "") -> None:
        self.discord_rpc.blockSignals(True)
        self.discord_rpc.setChecked(bool(enabled))
        self.discord_rpc.blockSignals(False)
        current = self.discord_client_id.text().strip()
        wanted = str(client_id or "").strip()
        if current != wanted:
            self.discord_client_id.blockSignals(True)
            self.discord_client_id.setText(wanted)
            self.discord_client_id.blockSignals(False)
        self.discord_rpc.setToolTip(
            "Experimental / optional. Uses your local Discord client + the client ID you provide."
        )

    def _toggle_pause_cache(self) -> None:
        if self._cache_paused:
            self.resumeCacheRequested.emit()
        else:
            self.pauseCacheRequested.emit()

    def set_cache_build_state(
        self,
        *,
        running: bool,
        paused: bool = False,
        done: int = 0,
        total: int = 0,
        text: str = "",
    ) -> None:
        self._cache_paused = bool(paused)
        self.build_cache_button.setEnabled(not running)
        self.pause_cache_button.setVisible(running)
        self.pause_cache_button.setEnabled(running)
        self.pause_cache_button.setText("RESUME" if paused else "PAUSE")
        self.cancel_cache_button.setVisible(running)
        self.cancel_cache_button.setEnabled(running)
        self.cache_progress.setVisible(running)
        if total > 0:
            self.cache_progress.setRange(0, total)
            self.cache_progress.setValue(max(0, min(done, total)))
        else:
            self.cache_progress.setRange(0, 100)
            self.cache_progress.setValue(0)
        self.cache_status.setText(text)
        self.cache_status.setVisible(bool(text))


class RuleRow(QWidget):
    removed = Signal(object)

    def __init__(self, rule: dict | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("cardRow")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.field_combo = QComboBox()
        for field_name, label in SMART_FIELDS:
            self.field_combo.addItem(label.upper(), field_name)
        self.op_combo = QComboBox()
        self.value_edit = QLineEdit()
        self.value_edit.setPlaceholderText("VALUE")
        remove = QPushButton("×")
        remove.setObjectName("ghostIcon")
        remove.setFixedSize(30, 30)
        remove.setCursor(Qt.CursorShape.PointingHandCursor)
        remove.clicked.connect(lambda: self.removed.emit(self))

        layout.addWidget(self.field_combo, 0)
        layout.addWidget(self.op_combo, 0)
        layout.addWidget(self.value_edit, 1)
        layout.addWidget(remove, 0)

        self.field_combo.currentIndexChanged.connect(
            lambda index: self._update_ops(None)
        )
        self._update_ops()

        if rule:
            index = self.field_combo.findData(rule.get("field", "title"))
            if index >= 0:
                self.field_combo.setCurrentIndex(index)
            self._update_ops(rule.get("op", "contains"))
            self.value_edit.setText(str(rule.get("value", "")))

    def _update_ops(self, selected: str | None = None) -> None:
        if selected is None:
            selected = self.op_combo.currentData() or "contains"
        field_name = self.field_combo.currentData()
        ops = NUMBER_OPS if field_name in ("year", "duration") else TEXT_OPS
        self.op_combo.blockSignals(True)
        self.op_combo.clear()
        for op in ops:
            self.op_combo.addItem(op.upper(), op)
        index = self.op_combo.findData(selected)
        if index < 0:
            index = 0
        self.op_combo.setCurrentIndex(index)
        self.op_combo.blockSignals(False)

    def data(self) -> dict:
        return {
            "field": self.field_combo.currentData(),
            "op": self.op_combo.currentData(),
            "value": self.value_edit.text().strip(),
        }


class SmartPlaylistDialog(QDialog):
    def __init__(self, parent: QWidget, playlist=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Smart playlist")
        self.resize(620, 520)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(12)

        title = QLabel("SMART PLAYLIST")
        title.setObjectName("dialogTitle")
        title.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(title)

        name_row = QHBoxLayout()
        name_caption = QLabel("NAME")
        name_caption.setObjectName("small")
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("e.g. LATE NIGHT AMBIENT")
        if playlist:
            self.name_edit.setText(playlist.name)
        name_row.addWidget(name_caption)
        name_row.addWidget(self.name_edit, 1)
        layout.addLayout(name_row)

        match_row = QHBoxLayout()
        match_caption = QLabel("MATCH")
        match_caption.setObjectName("small")
        self.match_combo = QComboBox()
        self.match_combo.addItem("ALL RULES", "all")
        self.match_combo.addItem("ANY RULE", "any")
        if playlist and playlist.match == "any":
            self.match_combo.setCurrentIndex(1)
        match_row.addWidget(match_caption)
        match_row.addWidget(self.match_combo, 1)
        layout.addLayout(match_row)

        rules_card = QFrame()
        rules_card.setObjectName("card")
        self.rules_layout = QVBoxLayout(rules_card)
        self.rules_layout.setContentsMargins(14, 14, 14, 14)
        self.rules_layout.setSpacing(8)
        layout.addWidget(rules_card, 1)

        self.rules: list[RuleRow] = []
        self.add_rule_button = QPushButton("+ ADD RULE")
        self.add_rule_button.setObjectName("ghost")
        self.add_rule_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_rule_button.clicked.connect(self._add_rule)
        self.rules_layout.addWidget(
            self.add_rule_button, 0, Qt.AlignmentFlag.AlignLeft
        )
        self.rules_layout.addStretch(1)

        if playlist:
            for rule in playlist.rules:
                self._add_rule(rule)
        else:
            self._add_rule()

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("CANCEL")
        cancel.setObjectName("ghost")
        cancel.clicked.connect(self.reject)
        save = QPushButton("SAVE")
        save.setObjectName("primary")
        save.clicked.connect(self._accept)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        layout.addLayout(buttons)

    def _add_rule(self, rule: dict | None = None) -> None:
        row = RuleRow(rule)
        row.removed.connect(self._remove_rule)
        self.rules.append(row)
        self.rules_layout.insertWidget(self.rules_layout.count() - 2, row)

    def _remove_rule(self, row: RuleRow) -> None:
        if row in self.rules:
            self.rules.remove(row)
        row.setParent(None)
        row.deleteLater()

    def _accept(self) -> None:
        if not self.name_edit.text().strip():
            self.name_edit.setFocus()
            return
        self.accept()

    def result_data(self) -> tuple[str, str, list[dict]]:
        rules = [
            rule
            for rule in (row.data() for row in self.rules)
            if rule.get("value")
        ]
        return (
            self.name_edit.text().strip(),
            self.match_combo.currentData(),
            rules,
        )


class AddTracksDialog(QDialog):
    def __init__(
        self, parent: QWidget, tracks: list[Track], existing_paths: set[str]
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Add tracks")
        self.resize(680, 560)
        self._candidates = [t for t in tracks if t.path not in existing_paths]

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(10)

        title = QLabel("ADD TRACKS")
        title.setObjectName("dialogTitle")
        layout.addWidget(title)

        self.search = QLineEdit()
        self.search.setPlaceholderText("FILTER BY TITLE / ARTIST / ALBUM_")
        self.search.textChanged.connect(self._filter)
        layout.addWidget(self.search)

        self.list = QListWidget()
        self.list.setObjectName("picker")
        self.list.setAlternatingRowColors(False)
        for track in self._candidates:
            item = QListWidgetItem(f"{track.display_title} — {track.display_artist}")
            item.setData(Qt.ItemDataRole.UserRole, track.path)
            item.setToolTip(f"{track.album}\n{track.path}")
            item.setFlags(
                Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
                | Qt.ItemFlag.ItemIsUserCheckable
            )
            item.setCheckState(Qt.CheckState.Unchecked)
            item.setData(
                Qt.ItemDataRole.UserRole + 1,
                f"{track.display_title} {track.display_artist} {track.album}".casefold(),
            )
            self.list.addItem(item)
        self.list.itemChanged.connect(self._update_count)
        if not self._candidates:
            message = (
                "LIBRARY EMPTY — ADD A MUSIC FOLDER IN SETTINGS FIRST"
                if not tracks
                else "EVERY LIBRARY TRACK IS ALREADY IN THIS PLAYLIST"
            )
            empty = QListWidgetItem(message)
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list.addItem(empty)
        layout.addWidget(self.list, 1)

        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        self.count_label = QLabel("000 SELECTED")
        self.count_label.setObjectName("small")
        self.select_all = QPushButton("SELECT ALL")
        self.select_all.setObjectName("ghost")
        self.select_all.clicked.connect(self._select_visible)
        bottom.addWidget(self.count_label)
        bottom.addStretch(1)
        bottom.addWidget(self.select_all)
        cancel = QPushButton("CANCEL")
        cancel.setObjectName("ghost")
        cancel.clicked.connect(self.reject)
        self.add_button = QPushButton("ADD SELECTED")
        self.add_button.setObjectName("primary")
        self.add_button.setEnabled(False)
        self.add_button.clicked.connect(self.accept)
        bottom.addWidget(cancel)
        bottom.addWidget(self.add_button)
        layout.addLayout(bottom)

    def _filter(self, text: str) -> None:
        needle = text.strip().casefold()
        for row in range(self.list.count()):
            item = self.list.item(row)
            haystack = str(item.data(Qt.ItemDataRole.UserRole + 1) or "")
            item.setHidden(bool(needle) and needle not in haystack)
        self._update_count()

    def _visible_items(self):
        for row in range(self.list.count()):
            item = self.list.item(row)
            if not item.isHidden() and item.flags() & Qt.ItemFlag.ItemIsUserCheckable:
                yield item

    def _select_visible(self) -> None:
        for item in self._visible_items():
            item.setCheckState(Qt.CheckState.Checked)

    def _update_count(self) -> None:
        selected = sum(
            1
            for row in range(self.list.count())
            if self.list.item(row).checkState() == Qt.CheckState.Checked
        )
        self.count_label.setText(f"{selected:03d} SELECTED")
        self.add_button.setEnabled(selected > 0)

    def selected_paths(self) -> list[str]:
        selected = []
        for row in range(self.list.count()):
            item = self.list.item(row)
            if item.checkState() == Qt.CheckState.Checked:
                selected.append(str(item.data(Qt.ItemDataRole.UserRole)))
        return selected


class TrackInfoDialog(QDialog):
    """Technical info plus every raw tag for one track."""

    def __init__(self, parent: QWidget, track: Track) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Track info — {track.display_title}")
        self.resize(720, 620)
        info = read_track(track.path)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(16)
        cover = CoverArt(120)
        cover.set_image(info.cover)
        text = QVBoxLayout()
        text.setSpacing(2)
        title = QLabel(info.title)
        title.setObjectName("dialogTitle")
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setWordWrap(True)
        artist = QLabel(info.artist or "UNKNOWN ARTIST")
        artist.setObjectName("artist")
        album = QLabel(info.album or "NO ALBUM")
        album.setObjectName("album")
        text.addWidget(title)
        text.addWidget(artist)
        text.addWidget(album)
        text.addStretch(1)
        header.addWidget(cover, 0, Qt.AlignmentFlag.AlignTop)
        header.addLayout(text, 1)
        layout.addLayout(header)

        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(5)
        grid.setColumnStretch(1, 1)
        rows = [
            ("DURATION", format_duration(info.duration_ms)),
            ("FORMAT", info.container),
            ("CODEC", info.codec),
            ("BITRATE", info.bitrate),
            ("SAMPLE RATE", info.sample_rate),
            ("CHANNELS", info.channels),
            ("BIT DEPTH", info.bit_depth),
            ("FILE SIZE", info.size or human_size(track.size)),
            ("PATH", info.path),
        ]
        row = 0
        for label, value in rows:
            if not value:
                continue
            key_label = QLabel(label)
            key_label.setObjectName("metaKey")
            key_label.setFixedWidth(90)
            value_label = QLabel(value)
            value_label.setObjectName("metaValue")
            value_label.setTextFormat(Qt.TextFormat.PlainText)
            value_label.setWordWrap(True)
            grid.addWidget(key_label, row, 0)
            grid.addWidget(value_label, row, 1)
            row += 1
        layout.addLayout(grid)

        tags_label = QLabel("RAW TAGS")
        tags_label.setObjectName("small")
        layout.addWidget(tags_label)
        tags_view = QTextEdit()
        tags_view.setObjectName("tags")
        tags_view.setReadOnly(True)
        font = QFont(theme.FONT_FAMILY)
        font.setPixelSize(11)
        tags_view.setFont(font)
        lines = []
        for key, value in info.tags:
            if len(key) <= 28:
                lines.append(f"{key:<28}  {value}")
            else:
                lines.append(f"{key}\n{'':30}{value}")
        tags_view.setPlainText("\n".join(lines) or "NO EMBEDDED TAGS")
        layout.addWidget(tags_view, 1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        close = QPushButton("CLOSE")
        close.setObjectName("ghost")
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        layout.addLayout(buttons)


class AboutPage(QWidget):
    """Kept for a future about view; currently unused."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        label = QLabel("amusing")
        label.setObjectName("pageTitle")
        layout.addWidget(label)
        body = QLabel("A local music player prototype.")
        body.setObjectName("pageSubtitle")
        layout.addWidget(body)
        layout.addStretch(1)


__all__ = [
    "AddTracksDialog",
    "CollectionPage",
    "RuleRow",
    "SettingsPage",
    "SmartPlaylistDialog",
    "TrackInfoDialog",
    "summarize_tracks",
]

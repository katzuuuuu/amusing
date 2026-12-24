"""Playback queue with next/previous, shuffle and repeat modes."""

from __future__ import annotations

import os
import random

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

from .library import Track


class PlaybackEngine(QObject):
    trackChanged = Signal(object)
    playingChanged = Signal(bool)
    positionChanged = Signal(int)
    durationChanged = Signal(int)
    error = Signal(str)
    volumeChanged = Signal(int)
    shuffleChanged = Signal(bool)
    repeatChanged = Signal(str)
    seeked = Signal(int)
    queueChanged = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.output = QAudioOutput(self)
        self.output.setVolume(0.75)
        self.player = QMediaPlayer(self)
        self.player.setAudioOutput(self.output)

        self.queue: list[Track] = []
        self.order: list[int] = []
        self.order_index = -1
        self.current: Track | None = None
        self.shuffle = False
        self.repeat = "off"
        self._ended = False
        self._volume = 75
        self.up_next: list[Track] = []
        self._playing_from_up_next = False

        self.player.positionChanged.connect(
            lambda value: self.positionChanged.emit(int(value))
        )
        self.player.durationChanged.connect(lambda value: self._on_duration(int(value)))
        self.player.playbackStateChanged.connect(self._on_state)
        self.player.mediaStatusChanged.connect(self._on_media_status)
        self.player.errorOccurred.connect(self._on_error)

    # -- state ---------------------------------------------------------------
    @property
    def is_playing(self) -> bool:
        return self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState

    @property
    def position(self) -> int:
        return self.player.position()

    @property
    def duration(self) -> int:
        reported = self.player.duration()
        if reported > 0:
            return reported
        return self.current.duration_ms if self.current else 0

    @property
    def volume(self) -> int:
        return self._volume

    @property
    def playback_status(self) -> str:
        state = self.player.playbackState()
        if state == QMediaPlayer.PlaybackState.PlayingState:
            return "Playing"
        if state == QMediaPlayer.PlaybackState.PausedState:
            return "Paused"
        return "Stopped"

    def set_volume(self, value: int) -> None:
        value = max(0, min(100, int(value)))
        changed = value != self._volume
        self._volume = value
        self.output.setVolume(self._volume / 100)
        if changed:
            self.volumeChanged.emit(value)

    def set_repeat(self, mode: str) -> None:
        if mode in ("off", "all", "one") and mode != self.repeat:
            self.repeat = mode
            self.repeatChanged.emit(mode)

    def set_shuffle(self, enabled: bool) -> None:
        enabled = bool(enabled)
        if enabled == self.shuffle:
            return
        self.shuffle = enabled
        self._rebuild_order()
        self.shuffleChanged.emit(enabled)
        self.queueChanged.emit()

    def _current_queue_index(self) -> int:
        if self.current is None:
            return -1
        for index, track in enumerate(self.queue):
            if track.path == self.current.path:
                return index
        return -1

    def _rebuild_order(self) -> None:
        current_index = self._current_queue_index()
        if current_index < 0:
            return
        if self.shuffle:
            rest = [i for i in range(len(self.queue)) if i != current_index]
            random.shuffle(rest)
            self.order = [current_index] + rest
            self.order_index = 0
        else:
            self.order = list(range(len(self.queue)))
            self.order_index = current_index

    # -- queue ---------------------------------------------------------------
    def play_tracks(self, tracks: list[Track], start: int = 0) -> None:
        if not tracks:
            return
        self.queue = list(tracks)
        start = max(0, min(len(self.queue) - 1, start))
        if self.shuffle:
            rest = [i for i in range(len(self.queue)) if i != start]
            random.shuffle(rest)
            self.order = [start] + rest
            self.order_index = 0
        else:
            self.order = list(range(len(self.queue)))
            self.order_index = start
        self._play_current()
        self.queueChanged.emit()

    def _play_current(self) -> None:
        if not self.order or self.order_index < 0:
            return
        self._play_track(self.queue[self.order[self.order_index]], from_up_next=False)

    def _play_track(self, track: Track, from_up_next: bool) -> None:
        self.current = track
        self._playing_from_up_next = from_up_next
        self._ended = False
        self.player.setSource(QUrl.fromLocalFile(track.path))
        self.player.play()
        self.trackChanged.emit(track)
        self.durationChanged.emit(track.duration_ms)
        self.queueChanged.emit()

    # -- up next -------------------------------------------------------------
    def up_next_tracks(self) -> list[Track]:
        return list(self.up_next)

    def upcoming_tracks(self) -> list[Track]:
        """Current track + explicit up-next + remaining order (auto view)."""
        result: list[Track] = []
        if self.current is not None:
            result.append(self.current)
        result.extend(self.up_next)
        if not self.order or self.order_index < 0:
            return result
        start = self.order_index + (0 if self._playing_from_up_next else 1)
        for pos in range(max(0, start), len(self.order)):
            queue_index = self.order[pos]
            if 0 <= queue_index < len(self.queue):
                result.append(self.queue[queue_index])
        return result

    def enqueue_next(self, track: Track) -> None:
        self.up_next.insert(0, track)
        self.queueChanged.emit()

    def remove_up_next(self, index: int) -> None:
        if 0 <= index < len(self.up_next):
            del self.up_next[index]
            self.queueChanged.emit()

    def move_up_next(self, source: int, target: int) -> None:
        if not (0 <= source < len(self.up_next)):
            return
        if target < 0:
            target = 0
        if target >= len(self.up_next):
            target = len(self.up_next) - 1
        if source == target:
            return
        track = self.up_next.pop(source)
        self.up_next.insert(target, track)
        self.queueChanged.emit()

    def clear_up_next(self) -> None:
        if not self.up_next:
            return
        self.up_next.clear()
        self.queueChanged.emit()

    def prune_missing_paths(self, existing_paths: set[str] | None = None) -> None:
        """Drop tracks whose files no longer exist (used after library reconcile)."""
        def exists(path: str) -> bool:
            if existing_paths is not None:
                # Fast path when caller already knows existing library paths.
                # For non-library/ad-hoc paths, fall back to filesystem.
                if path in existing_paths:
                    return True
            try:
                return os.path.exists(path)
            except OSError:
                return False

        changed = False
        kept_up_next = [t for t in self.up_next if exists(t.path)]
        if len(kept_up_next) != len(self.up_next):
            self.up_next = kept_up_next
            changed = True

        current_missing = self.current is not None and not exists(self.current.path)
        if current_missing:
            self.player.stop()
            self.current = None
            self._playing_from_up_next = False
            self._ended = False
            changed = True

        if self.queue:
            kept_indices = [i for i, t in enumerate(self.queue) if exists(t.path)]
            if len(kept_indices) != len(self.queue):
                old_to_new = {old: new for new, old in enumerate(kept_indices)}
                self.queue = [self.queue[i] for i in kept_indices]
                if self.order:
                    new_order: list[int] = []
                    seen: set[int] = set()
                    for old_idx in self.order:
                        mapped = old_to_new.get(old_idx)
                        if mapped is None or mapped in seen:
                            continue
                        new_order.append(mapped)
                        seen.add(mapped)
                    for idx in range(len(self.queue)):
                        if idx not in seen:
                            new_order.append(idx)
                    self.order = new_order
                else:
                    self.order = list(range(len(self.queue)))

                if self.current is not None:
                    current_path = self.current.path
                    found = None
                    for pos, queue_idx in enumerate(self.order):
                        if 0 <= queue_idx < len(self.queue) and self.queue[queue_idx].path == current_path:
                            found = pos
                            break
                    if found is not None:
                        self.order_index = found
                    elif self.order:
                        self.order_index = min(max(0, self.order_index), len(self.order) - 1)
                    else:
                        self.order_index = -1
                else:
                    self.order_index = -1 if not self.order else min(max(0, self.order_index), len(self.order) - 1)
                changed = True
            elif current_missing:
                self.order_index = -1 if not self.order else min(max(0, self.order_index), len(self.order) - 1)

        if current_missing:
            self.player.setSource(QUrl())

        if changed:
            self.queueChanged.emit()

    def play_up_next_index(self, index: int) -> None:
        if not (0 <= index < len(self.up_next)):
            return
        track = self.up_next.pop(index)
        self.queueChanged.emit()
        self._play_track(track, from_up_next=True)

    def _consume_up_next(self) -> bool:
        if not self.up_next:
            return False
        track = self.up_next.pop(0)
        self.queueChanged.emit()
        self._play_track(track, from_up_next=True)
        return True

    def play(self) -> bool:
        if self.current is None:
            return False
        if self._ended:
            self._ended = False
            self.player.setPosition(0)
            self.seeked.emit(0)
        self.player.play()
        return True

    def pause(self) -> None:
        self.player.pause()

    def stop(self) -> None:
        self._ended = True
        self.player.stop()

    def toggle(self) -> None:
        if self.is_playing:
            self.pause()
        else:
            self.play()

    def next(self, manual: bool = True) -> None:
        if self.current is None:
            return
        if not manual and self.repeat == "one":
            self.player.setPosition(0)
            self._ended = False
            self.player.play()
            self.seeked.emit(0)
            return
        if not manual and self._playing_from_up_next:
            # Explicit up-next item finished: resume normal order without skipping.
            self._playing_from_up_next = False
            if self._consume_up_next():
                return
            self._move(0)
            return
        if self._consume_up_next():
            return
        self._move(1)

    def previous(self) -> None:
        if self.current is None:
            return
        if self.player.position() > 3000:
            self.player.setPosition(0)
            self._ended = False
            self.seeked.emit(0)
            return
        if self._playing_from_up_next:
            # Replaying from an up-next item: restart/stop rather than mutating
            # the main library/playlist order.
            self.player.setPosition(0)
            self._ended = False
            self.seeked.emit(0)
            return
        self._move(-1)

    def _move(self, delta: int) -> None:
        if not self.order:
            return
        if delta == 0:
            target = self.order_index
        else:
            target = self.order_index + delta

        if 0 <= target < len(self.order):
            self.order_index = target
            self._play_current()
            return

        if delta < 0:
            if self.repeat == "all":
                self.order_index = len(self.order) - 1
                self._play_current()
            else:
                self.player.setPosition(0)
            return

        if self.repeat == "all":
            if self.shuffle:
                self._reshuffle()
                self.queueChanged.emit()
            self.order_index = 0
            self._play_current()
            return

        self._ended = True
        self.player.stop()
        self.queueChanged.emit()

    def _reshuffle(self) -> None:
        order = list(range(len(self.queue)))
        random.shuffle(order)
        current_index = self._current_queue_index()
        if (
            current_index >= 0
            and len(order) > 1
            and order[0] == current_index
        ):
            order[0], order[1] = order[1], order[0]
        self.order = order

    # -- seeking -------------------------------------------------------------
    def seek(self, position_ms: int) -> None:
        if self.current is None:
            return
        position = max(0, min(max(0, self.duration), int(position_ms)))
        self.player.setPosition(position)
        self._ended = False
        self.seeked.emit(position)

    def seek_ratio(self, ratio: float) -> None:
        if self.duration <= 0:
            return
        self.seek(int(max(0.0, min(1.0, ratio)) * self.duration))

    # -- signals -------------------------------------------------------------
    def _on_duration(self, duration_ms: int) -> None:
        if duration_ms > 0:
            self.durationChanged.emit(duration_ms)

    def _on_state(self, state: QMediaPlayer.PlaybackState) -> None:
        self.playingChanged.emit(state == QMediaPlayer.PlaybackState.PlayingState)

    def _on_media_status(self, status: QMediaPlayer.MediaStatus) -> None:
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            self.next(manual=False)

    def _on_error(self, error, message: str) -> None:
        if error != QMediaPlayer.Error.NoError:
            self.error.emit(message or "Could not play this file")

    # -- shutdown ------------------------------------------------------------
    def shutdown(self) -> None:
        self.player.stop()

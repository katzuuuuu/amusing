"""Track metadata model, on-disk cache and background folder scanning."""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, fields
from pathlib import Path

import mutagen
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from .metadata import AUDIO_EXTS
from .paths import TRACKS_CACHE


@dataclass
class Track:
    path: str
    title: str = ""
    artist: str = ""
    album: str = ""
    albumartist: str = ""
    genre: str = ""
    year: str = ""
    track: str = ""
    disc: str = ""
    duration_ms: int = 0
    mtime: float = 0.0
    size: int = 0

    @property
    def display_title(self) -> str:
        return self.title or Path(self.path).stem

    @property
    def display_artist(self) -> str:
        return self.artist or "Unknown artist"


TRACK_FIELDS = [item.name for item in fields(Track)]


def _tag(easy, *names: str) -> str:
    if not easy or not getattr(easy, "tags", None):
        return ""
    for name in names:
        value = easy.tags.get(name)
        if not value:
            continue
        if isinstance(value, (list, tuple)):
            value = value[0]
        text = str(value).strip()
        if text:
            return text
    return ""


def _number(value: str) -> int:
    match = re.match(r"\s*(\d+)", value or "")
    return int(match.group(1)) if match else 0


def _raw_id3_tag(audio, *names: str) -> str:
    """Read common ID3 frames from non-easy mutagen objects (e.g. WAVE)."""
    tags = getattr(audio, "tags", None)
    if tags is None:
        return ""
    for name in names:
        try:
            frame = tags.get(name)
        except Exception:
            frame = None
        if frame is None:
            continue
        text = getattr(frame, "text", None)
        if text:
            value = text[0] if isinstance(text, (list, tuple)) else text
            cleaned = str(value).strip()
            if cleaned:
                return cleaned
    return ""


def track_sort_key(track: Track) -> tuple:
    artist = (track.albumartist or track.artist or "").casefold()
    album = (track.album or "").casefold()
    return (
        artist,
        album,
        _number(track.disc),
        _number(track.track),
        (track.title or "").casefold(),
        track.path.casefold(),
    )


def read_track_brief(path: str, stat: os.stat_result | None = None) -> Track:
    """Lightweight tag read used while scanning; no cover extraction."""
    source = Path(path)
    if stat is None:
        stat = source.stat()
    track = Track(path=str(source), title=source.stem, mtime=stat.st_mtime, size=stat.st_size)

    audio = None
    try:
        audio = mutagen.File(path)
    except Exception:
        audio = None

    if audio is not None:
        info = getattr(audio, "info", None)
        if info is not None:
            track.duration_ms = int(round(getattr(info, "length", 0) or 0) * 1000)

    easy = None
    try:
        easy = mutagen.File(path, easy=True)
    except Exception:
        easy = None

    track.title = (
        _tag(easy, "title") or _raw_id3_tag(audio, "TIT2") or source.stem
    )
    track.artist = _tag(easy, "artist") or _raw_id3_tag(audio, "TPE1")
    track.album = _tag(easy, "album") or _raw_id3_tag(audio, "TALB")
    track.albumartist = _tag(easy, "albumartist", "album artist") or _raw_id3_tag(
        audio, "TPE2"
    )
    track.genre = _tag(easy, "genre") or _raw_id3_tag(audio, "TCON")
    track.year = _tag(easy, "date", "year", "originaldate") or _raw_id3_tag(
        audio, "TDRC", "TYER"
    )
    track.track = _tag(easy, "tracknumber", "track") or _raw_id3_tag(audio, "TRCK")
    track.disc = _tag(easy, "discnumber", "disc") or _raw_id3_tag(audio, "TPOS")
    return track


class TrackCache:
    """JSON record of every track we have read, keyed by absolute path."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else TRACKS_CACHE
        self.records: dict[str, dict] = {}
        self.load()

    def load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if isinstance(data, dict):
            self.records = {
                key: value
                for key, value in data.items()
                if isinstance(key, str) and isinstance(value, dict)
            }

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_suffix(".tmp")
            temp.write_text(json.dumps(self.records), encoding="utf-8")
            temp.replace(self.path)
        except OSError:
            pass

    def get(self, path: str, stat: os.stat_result | None = None) -> Track | None:
        record = self.records.get(path)
        if not record:
            return None
        if stat is not None:
            if record.get("mtime") != stat.st_mtime or record.get("size") != stat.st_size:
                return None
        data = {key: record[key] for key in TRACK_FIELDS if key in record}
        try:
            track = Track(**data)
        except TypeError:
            return None
        return track

    def put(self, track: Track) -> None:
        self.records[track.path] = asdict(track)

    def get_or_read(self, path: str, stat: os.stat_result | None = None) -> Track | None:
        if stat is None:
            try:
                stat = os.stat(path)
            except OSError:
                return None
        cached = self.get(path, stat)
        if cached is not None:
            return cached
        try:
            track = read_track_brief(path, stat)
        except Exception:
            return None
        self.put(track)
        return track

    def track(self, path: str) -> Track | None:
        cached = self.get(path)
        if cached is not None:
            return cached
        if not os.path.isfile(path):
            return None
        return self.get_or_read(path)

    def tracks_under(self, folders: list[str]) -> list[Track]:
        tracks: list[Track] = []
        seen: set[str] = set()
        for path, record in self.records.items():
            if path in seen:
                continue
            if not any(_is_under(path, folder) for folder in folders):
                continue
            try:
                stat = os.stat(path)
            except OSError:
                continue
            track = self.get(path, stat)
            if track is not None:
                tracks.append(track)
                seen.add(path)
        tracks.sort(key=track_sort_key)
        return tracks


def _is_under(path: str, folder: str) -> bool:
    try:
        return os.path.commonpath(
            [os.path.abspath(path), os.path.abspath(folder)]
        ) == os.path.abspath(folder)
    except ValueError:
        return False


class ScanSignals(QObject):
    progress = Signal(int, int, str)  # token, files seen, current path
    finished = Signal(int, object)  # token, list[Track]
    failed = Signal(int, str)


class _ScanTask(QRunnable):
    def __init__(
        self, token: int, folders: list[str], cache: TrackCache, signals: ScanSignals
    ) -> None:
        super().__init__()
        self.token = token
        self.folders = list(folders)
        self.cache = cache
        self.signals = signals
        self.setAutoDelete(True)

    def run(self) -> None:
        tracks: list[Track] = []
        seen: set[str] = set()
        count = 0
        try:
            for folder in self.folders:
                if not os.path.isdir(folder):
                    continue
                for root, dirs, files in os.walk(folder):
                    dirs[:] = sorted(d for d in dirs if not d.startswith("."))
                    for name in sorted(files):
                        if Path(name).suffix.lower() not in AUDIO_EXTS:
                            continue
                        path = os.path.join(root, name)
                        if path in seen:
                            continue
                        try:
                            stat = os.stat(path)
                        except OSError:
                            continue
                        track = self.cache.get_or_read(path, stat)
                        if track is None:
                            continue
                        seen.add(path)
                        tracks.append(track)
                        count += 1
                        if count % 25 == 0:
                            self.signals.progress.emit(self.token, count, path)

            tracks.sort(key=track_sort_key)
            for path in list(self.cache.records):
                if path in seen:
                    continue
                if any(_is_under(path, folder) for folder in self.folders):
                    del self.cache.records[path]
            self.cache.save()
            self.signals.finished.emit(self.token, tracks)
        except Exception as exc:
            self.signals.failed.emit(self.token, str(exc))


class Scanner(QObject):
    """Queues folder scans one at a time so the cache stays single-writer."""

    progress = Signal(int, int, str)
    finished = Signal(int, object)
    failed = Signal(int, str)

    def __init__(self, cache: TrackCache, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.cache = cache
        self.signals = ScanSignals(self)
        self.signals.progress.connect(self.progress)
        self.signals.finished.connect(self.finished)
        self.signals.failed.connect(self.failed)
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self._next_token = 1

    def scan(self, folders: list[str]) -> int:
        token = self._next_token
        self._next_token += 1
        self.pool.start(_ScanTask(token, folders, self.cache, self.signals))
        return token

    def wait(self, timeout_ms: int = 5000) -> bool:
        return self.pool.waitForDone(timeout_ms)

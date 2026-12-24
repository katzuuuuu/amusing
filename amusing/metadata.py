"""Reading tags, cover art and technical info from audio files."""

from __future__ import annotations

import base64
import json
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import mutagen
from mutagen.flac import FLAC, Picture

AUDIO_EXTS = {
    ".mp3",
    ".flac",
    ".ogg",
    ".oga",
    ".opus",
    ".wav",
    ".m4a",
    ".mp4",
    ".aac",
    ".aif",
    ".aiff",
    ".wma",
    ".webm",
    ".mka",
}

AUDIO_FILTER = (
    "Audio files (" + " ".join("*" + ext for ext in sorted(AUDIO_EXTS)) + ");;All files (*)"
)

_CODEC_NAMES = {
    "MPEGInfo": "MP3",
    "MP4Info": "AAC / ALAC",
    "FLACInfo": "FLAC",
    "StreamInfo": "FLAC",
    "OggVorbisInfo": "Vorbis",
    "OggOpusInfo": "Opus",
    "OggTheoraInfo": "Theora",
    "AACInfo": "AAC",
    "ASFInfo": "WMA",
    "MonkeysAudioInfo": "APE",
    "MusepackInfo": "Musepack",
    "WaveStreamInfo": "PCM",
}


@dataclass
class TrackInfo:
    path: str
    title: str = ""
    artist: str = ""
    album: str = ""
    albumartist: str = ""
    year: str = ""
    genre: str = ""
    track: str = ""
    disc: str = ""
    composer: str = ""
    comment: str = ""
    codec: str = ""
    container: str = ""
    bitrate: str = ""
    sample_rate: str = ""
    channels: str = ""
    bit_depth: str = ""
    size: str = ""
    duration_ms: int = 0
    cover: bytes | None = None
    tags: list[tuple[str, str]] = field(default_factory=list)


def format_duration(ms: int) -> str:
    if ms <= 0:
        return "0:00"
    seconds = int(round(ms / 1000))
    hours, rem = divmod(seconds, 3600)
    minutes, seconds = divmod(rem, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes}:{seconds:02d}"


def human_size(num_bytes: int) -> str:
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def _stringify(value: object) -> str:
    """Turn any mutagen tag value into readable text."""
    if isinstance(value, Picture):
        return f"<picture {value.mime}, {len(value.data)} bytes>"
    if isinstance(value, (bytes, bytearray)):
        try:
            return bytes(value).decode("utf-8")
        except UnicodeDecodeError:
            return f"<{len(value)} bytes>"
    if hasattr(value, "data") and hasattr(value, "mime"):
        # mutagen.id3.APIC and friends
        desc = getattr(value, "desc", "")
        label = f"{value.mime}, {len(value.data)} bytes"
        return f"<picture {label}{', ' + desc if desc else ''}>"
    if isinstance(value, (list, tuple)):
        return "; ".join(_stringify(item) for item in value)
    text = str(value)
    return text if len(text) <= 400 else text[:397] + "..."


def extract_cover(audio: mutagen.FileType | None) -> bytes | None:
    if audio is None:
        return None

    if isinstance(audio, FLAC) and audio.pictures:
        return audio.pictures[0].data

    tags = audio.tags
    if not tags:
        return None

    # MP4 / M4A
    try:
        covers = tags.get("covr")
        if covers:
            return bytes(covers[0])
    except (AttributeError, TypeError, IndexError):
        pass

    # ID3 (MP3, AIFF, WAV...)
    getall = getattr(tags, "getall", None)
    if callable(getall):
        for frame in getall("APIC"):
            if frame.data:
                return bytes(frame.data)

    for key in list(tags.keys()):
        text = str(key)
        if text.startswith("APIC"):
            frame = tags[key]
            if getattr(frame, "data", None):
                return bytes(frame.data)

    # Ogg Vorbis / Opus
    for key in list(tags.keys()):
        if str(key).startswith("metadata_block_picture"):
            try:
                return Picture(base64.b64decode(tags[key][0])).data
            except Exception:
                continue

    # ASF / WMA
    for key in list(tags.keys()):
        if str(key).upper().startswith("WM/PICTURE"):
            value = tags[key]
            if isinstance(value, (bytes, bytearray)):
                return bytes(value)
            raw = getattr(value, "value", None)
            if raw:
                return bytes(raw)

    return None


def cover_bytes(path: str) -> bytes | None:
    """Extract embedded artwork for a file, if any."""
    try:
        audio = mutagen.File(path)
    except Exception:
        return None
    return extract_cover(audio)


def _read_easy_tags(path: str) -> dict[str, str]:
    try:
        easy = mutagen.File(path, easy=True)
    except Exception:
        return {}
    if easy is None or easy.tags is None:
        return {}

    result: dict[str, str] = {}
    for key in easy.tags.keys():
        value = easy.tags.get(key)
        if not value:
            continue
        if isinstance(value, (list, tuple)):
            value = value[0]
        text = str(value).strip()
        if text:
            result[str(key).lower()] = text
    return result


def _first(easy: dict[str, str], *names: str) -> str:
    for name in names:
        value = easy.get(name)
        if value:
            return value
    return ""


def _ffprobe(path: str) -> dict:
    """Best-effort fallback for tags/streams mutagen cannot read."""
    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "quiet",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                path,
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return {}
    if result.returncode != 0:
        return {}
    try:
        return json.loads(result.stdout or "{}")
    except ValueError:
        return {}


def _merge_ffprobe(info: TrackInfo, probe: dict, with_tags: bool) -> None:
    if not probe:
        return

    fmt = probe.get("format") or {}
    tags = {str(k).lower(): str(v) for k, v in (fmt.get("tags") or {}).items()}

    fields = {
        "title": ("title",),
        "artist": ("artist",),
        "album": ("album",),
        "albumartist": ("album_artist", "albumartist"),
        "year": ("date", "year"),
        "genre": ("genre",),
        "track": ("track",),
        "disc": ("disc",),
        "composer": ("composer",),
        "comment": ("comment",),
    }
    for attribute, keys in fields.items():
        if getattr(info, attribute):
            continue
        for key in keys:
            if tags.get(key):
                setattr(info, attribute, tags[key])
                break

    if with_tags:
        known = {key.lower() for key, _ in info.tags}
        for key, value in tags.items():
            if key not in known:
                info.tags.append((key, value))

    streams = probe.get("streams") or []
    audio = next(
        (stream for stream in streams if stream.get("codec_type") == "audio"), None
    )
    if audio:
        if not info.sample_rate and audio.get("sample_rate"):
            try:
                info.sample_rate = f"{int(audio['sample_rate']) / 1000:g} kHz"
            except (TypeError, ValueError):
                pass
        if not info.channels and audio.get("channels"):
            try:
                channels = int(audio["channels"])
                info.channels = (
                    "Mono"
                    if channels == 1
                    else "Stereo"
                    if channels == 2
                    else f"{channels} channels"
                )
            except (TypeError, ValueError):
                pass
        if not info.bit_depth and audio.get("bits_per_sample"):
            try:
                info.bit_depth = f"{int(audio['bits_per_sample'])}-bit"
            except (TypeError, ValueError):
                pass


def read_track(path: str) -> TrackInfo:
    source = Path(path)
    info = TrackInfo(path=str(source))

    audio = None
    try:
        audio = mutagen.File(path)
    except Exception:
        audio = None

    easy = _read_easy_tags(path)
    info.title = _first(easy, "title")
    info.artist = _first(easy, "artist")
    info.album = _first(easy, "album")
    info.albumartist = _first(easy, "albumartist", "album artist")
    info.year = _first(easy, "date", "year", "originaldate")
    info.genre = _first(easy, "genre")
    info.track = _first(easy, "tracknumber", "track")
    info.disc = _first(easy, "discnumber", "disc")
    info.composer = _first(easy, "composer")
    info.comment = _first(easy, "comment")

    try:
        info.size = human_size(source.stat().st_size)
    except OSError:
        pass

    if audio is not None:
        stream = getattr(audio, "info", None)
        if stream is not None:
            info.duration_ms = int(round(getattr(stream, "length", 0) or 0) * 1000)

            bitrate = getattr(stream, "bitrate", 0) or 0
            if bitrate:
                info.bitrate = f"{bitrate / 1000:.0f} kbps"

            rate = getattr(stream, "sample_rate", 0) or 0
            if rate:
                info.sample_rate = f"{rate / 1000:g} kHz"

            channels = getattr(stream, "channels", 0) or 0
            if channels == 1:
                info.channels = "Mono"
            elif channels == 2:
                info.channels = "Stereo"
            elif channels:
                info.channels = f"{channels} channels"

            bits = getattr(stream, "bits_per_sample", 0) or 0
            if bits:
                info.bit_depth = f"{bits}-bit"

            codec = _CODEC_NAMES.get(type(stream).__name__, type(stream).__name__)
            info.codec = codec

        container = source.suffix.lstrip(".").upper()
        mimes = getattr(audio, "mime", None)
        if not container and mimes:
            container = str(mimes[0])
        info.container = container

        if audio.tags:
            for key, value in audio.tags.items():
                name = str(key)
                if name.startswith("metadata_block_picture"):
                    try:
                        picture = Picture(base64.b64decode(value[0]))
                        summary = f"<picture {picture.mime}, {len(picture.data)} bytes>"
                    except Exception:
                        summary = "<picture>"
                    info.tags.append((name, summary))
                    continue
                info.tags.append((name, _stringify(value)))
        if isinstance(audio, FLAC) and audio.pictures:
            info.tags.append(("Picture(s)", f"{len(audio.pictures)} embedded"))

        info.cover = extract_cover(audio)

    if (
        (not easy.get("title") and not easy.get("artist"))
        or not info.sample_rate
        or not info.duration_ms
    ):
        _merge_ffprobe(
            info,
            _ffprobe(path),
            with_tags=not easy.get("title") and not easy.get("artist"),
        )

    if not info.title:
        info.title = source.stem

    if not info.codec:
        info.codec = source.suffix.lstrip(".").upper()

    return info

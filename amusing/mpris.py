"""MPRIS2 D-Bus integration via a single-owner GLib helper process.

Why a helper: PySide6/QtDBus marshalling in this environment emitted
`mpris:length` as int32 on the wire (busctl showed `i`), while MPRIS expects an
int64 (`x`) microsecond value. A tiny Gio/GLib process owns the bus name and
exports correct D-Bus types; the Qt app talks to it over stdin/stdout JSON.
Single bus owner, no split QtDBus+Gio name fight.
"""

from __future__ import annotations

import json
import logging
import os
import shutil

from PySide6.QtCore import QObject, QProcess

from .library import Track
from .thumbs import cached_thumbnail

log = logging.getLogger(__name__)

SERVICE = "org.mpris.MediaPlayer2.amusing"
OBJECT_PATH = "/org/mpris/MediaPlayer2"

_MIME_TYPES = [
    "audio/mpeg", "audio/flac", "audio/x-flac", "audio/mp4",
    "audio/ogg", "audio/opus", "audio/wav", "audio/x-wav", "audio/x-ms-wma",
]


def _track_id(track: Track) -> str:
    import hashlib

    digest = hashlib.sha1(track.path.encode("utf-8", "surrogatepass")).hexdigest()
    return f"/org/mpris/MediaPlayer2/Track/{digest}"


def _int_tag(value: str) -> int | None:
    digits = ""
    for char in str(value or "").strip():
        if not char.isdigit():
            break
        digits += char
    return int(digits) if digits else None


class MprisController(QObject):
    """Owns the helper process and keeps MPRIS state in sync."""

    def __init__(self, window) -> None:
        super().__init__(window)
        self.window = window
        self.engine = window.engine
        self.available = False
        self.service = ""
        self._proc: QProcess | None = None
        self._line_buf = b""

        if not shutil.which("python3"):
            log.warning("MPRIS disabled: python3 not found for helper")
            return

        helper = os.path.join(os.path.dirname(__file__), "mpris_service.py")
        if not os.path.isfile(helper):
            log.warning("MPRIS disabled: helper missing: %s", helper)
            return

        proc = QProcess(self)
        proc.setProgram("/usr/bin/python3")
        proc.setArguments([helper])
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.SeparateChannels)
        proc.readyReadStandardOutput.connect(self._on_stdout)
        proc.readyReadStandardError.connect(self._on_stderr)
        proc.finished.connect(self._on_finished)
        proc.errorOccurred.connect(self._on_error)
        proc.start()
        if not proc.waitForStarted(1500):
            log.warning("MPRIS disabled: helper failed to start")
            proc.deleteLater()
            return
        self._proc = proc

        # Wire app signals.
        self.engine.trackChanged.connect(self._on_track_changed)
        self.engine.playingChanged.connect(self._on_playing_changed)
        self.engine.durationChanged.connect(self._on_duration_changed)
        self.engine.shuffleChanged.connect(self._on_shuffle_changed)
        self.engine.repeatChanged.connect(self._on_repeat_changed)
        self.engine.volumeChanged.connect(self._on_volume_changed)
        self.engine.seeked.connect(self._on_seeked)
        window.thumbs.ready.connect(self._on_thumb_ready)

        app = window.windowHandle()
        # quit hooks
        from PySide6.QtCore import QCoreApplication

        qapp = QCoreApplication.instance()
        if qapp is not None:
            qapp.aboutToQuit.connect(self.shutdown)
        window.destroyed.connect(self.shutdown)

        # Push initial state.
        self._sync_all()

    # -- helper process ------------------------------------------------------
    def _send(self, msg: dict) -> None:
        proc = self._proc
        if proc is None or proc.state() == QProcess.ProcessState.NotRunning:
            return
        line = (json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8")
        try:
            proc.write(line)
        except Exception:
            pass

    def _on_stdout(self) -> None:
        proc = self._proc
        if proc is None:
            return
        self._line_buf += bytes(proc.readAllStandardOutput())
        while b"\n" in self._line_buf:
            line, self._line_buf = self._line_buf.split(b"\n", 1)
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line.decode("utf-8", "replace"))
            except Exception:
                continue
            self._handle_event(msg)

    def _on_stderr(self) -> None:
        proc = self._proc
        if proc is None:
            return
        data = bytes(proc.readAllStandardError()).decode("utf-8", "replace").strip()
        if data:
            for line in data.splitlines():
                log.warning("mpris helper: %s", line)

    def _on_finished(self, code: int, _status) -> None:
        if self.available:
            log.warning("MPRIS helper exited (code=%s)", code)
        self.available = False
        self.service = ""

    def _on_error(self, _err) -> None:
        if not self.available:
            log.warning("MPRIS helper process error")

    def _handle_event(self, msg: dict) -> None:
        event = msg.get("event")
        if event == "ready":
            self.available = True
            self.service = str(msg.get("name") or SERVICE)
            self._sync_all(force=True)
            return
        if event == "error":
            log.warning("MPRIS helper: %s", msg.get("message"))
            return
        # Control events from D-Bus clients.
        if event == "raise":
            self.window.showNormal()
            self.window.raise_()
            self.window.activateWindow()
        elif event == "quit":
            self.window.close()
        elif event == "play":
            self.play()
        elif event == "pause":
            self.pause()
        elif event == "playpause":
            self.play_pause()
        elif event == "stop":
            self.engine.stop()
        elif event == "next":
            self.engine.next(manual=True)
        elif event == "previous":
            self.engine.previous()
        elif event == "seek":
            self.engine.seek(self.engine.position + int(msg.get("offset_us", 0)) // 1000)
        elif event == "set_position":
            self._set_position(str(msg.get("track_id") or ""), int(msg.get("position_us", 0)))
        elif event == "open_uri":
            self._open_uri(str(msg.get("uri") or ""))
        elif event == "set_loop_status":
            self._set_loop_status(str(msg.get("value") or "None"))
        elif event == "set_rate":
            self._set_rate(float(msg.get("value", 1.0)))
        elif event == "set_shuffle":
            self._set_shuffle(bool(msg.get("value", False)))
        elif event == "set_volume":
            self._set_volume(float(msg.get("value", 1.0)))

    # -- state ---------------------------------------------------------------
    def playback_status(self) -> str:
        return self.engine.playback_status

    def loop_status(self) -> str:
        return {"one": "Track", "all": "Playlist"}.get(self.engine.repeat, "None")

    def metadata(self) -> dict:
        track = self.engine.current
        if track is None:
            return {}
        data: dict = {
            "mpris:trackid": _track_id(track),
            "xesam:title": track.display_title,
            "xesam:artist": [track.display_artist],
            "xesam:url": self._file_url(track.path),
        }
        if track.album:
            data["xesam:album"] = track.album
        length_ms = int(track.duration_ms) or int(self.engine.duration)
        if length_ms > 0:
            data["mpris:length"] = length_ms * 1000  # microseconds
        if track.genre:
            data["xesam:genre"] = [track.genre]
        number = _int_tag(track.track)
        if number is not None:
            data["xesam:trackNumber"] = number
        disc = _int_tag(track.disc)
        if disc is not None:
            data["xesam:discNumber"] = disc
        art = cached_thumbnail(track.path)
        if art is not None:
            data["mpris:artUrl"] = self._file_url(str(art))
        return data

    @staticmethod
    def _file_url(path: str) -> str:
        from PySide6.QtCore import QUrl

        return QUrl.fromLocalFile(path).toString()

    def position_us(self) -> int:
        return max(0, int(self.engine.position)) * 1000

    def can_go_next(self) -> bool:
        return self.engine.current is not None and bool(self.engine.queue)

    def can_go_previous(self) -> bool:
        return self.can_go_next()

    def can_play(self) -> bool:
        return self.engine.current is not None or bool(self.window.collection_page.tracks)

    def can_pause(self) -> bool:
        return self.engine.current is not None

    def can_seek(self) -> bool:
        return self.engine.current is not None and self.engine.duration > 0

    def _state_payload(self) -> dict:
        return {
            "metadata": self.metadata(),
            "playback_status": self.playback_status(),
            "loop_status": self.loop_status(),
            "rate": float(self.engine.player.playbackRate()),
            "shuffle": bool(self.engine.shuffle),
            "volume": self.engine.volume / 100.0,
            "position_us": self.position_us(),
            "can_go_next": self.can_go_next(),
            "can_go_previous": self.can_go_previous(),
            "can_play": self.can_play(),
            "can_pause": self.can_pause(),
            "can_seek": self.can_seek(),
            "can_control": True,
        }

    def _sync(self, **extra) -> None:
        state = self._state_payload()
        state.update(extra)
        self._send({"cmd": "state", "state": state})

    def _sync_all(self, force: bool = False) -> None:
        self._sync()

    # -- controls from D-Bus -------------------------------------------------
    def play(self) -> None:
        if self.engine.current is None:
            if self.window.collection_page.tracks:
                self.window._play_page(0)
            return
        self.engine.play()

    def pause(self) -> None:
        self.engine.pause()

    def play_pause(self) -> None:
        if self.engine.current is None:
            self.play()
            return
        self.engine.toggle()

    def _set_position(self, track_id: str, position_us: int) -> None:
        track = self.engine.current
        if track is None:
            return
        if track_id != _track_id(track):
            return
        self.engine.seek(int(position_us) // 1000)

    def _open_uri(self, uri: str) -> None:
        from PySide6.QtCore import QUrl

        url = QUrl(str(uri))
        if url.isLocalFile():
            self.window.play_paths([url.toLocalFile()])

    def _set_loop_status(self, value: str) -> None:
        mode = {"Track": "one", "Playlist": "all", "None": "off"}.get(value)
        if mode is not None:
            self.window._set_repeat(mode)

    def _set_rate(self, value: float) -> None:
        rate = max(0.25, min(4.0, float(value)))
        self.engine.player.setPlaybackRate(rate)
        self._sync()

    def _set_shuffle(self, value: bool) -> None:
        enabled = bool(value)
        self.window._on_shuffle(enabled)
        self.window.player_bar.set_shuffle(enabled)

    def _set_volume(self, value: float) -> None:
        percent = max(0, min(100, int(round(float(value) * 100))))
        self.window._on_volume(percent)
        self.window.player_bar.set_volume(percent)

    # -- app signal handlers -------------------------------------------------
    def _on_track_changed(self, _track: Track) -> None:
        self._sync(seeked_us=0)

    def _on_playing_changed(self, _playing: bool) -> None:
        self._sync()

    def _on_duration_changed(self, duration_ms: int) -> None:
        if self.engine.current is not None and duration_ms > 0:
            self._sync()

    def _on_shuffle_changed(self, _enabled: bool) -> None:
        self._sync()

    def _on_repeat_changed(self, _mode: str) -> None:
        self._sync()

    def _on_volume_changed(self, _value: int) -> None:
        self._sync()

    def _on_seeked(self, position_ms: int) -> None:
        # update position and emit seeked
        self._sync(seeked_us=int(position_ms) * 1000)

    def _on_thumb_ready(self, path: str, _image) -> None:
        current = self.engine.current
        if current is not None and current.path == path:
            self._sync()

    def refresh_capabilities(self) -> None:
        self._sync()

    # -- lifecycle -----------------------------------------------------------
    def shutdown(self) -> None:
        proc = self._proc
        if proc is None:
            return
        self._proc = None
        self.available = False
        try:
            proc.write(b'{"cmd":"quit"}\n')
            proc.waitForBytesWritten(500)
            if not proc.waitForFinished(800):
                proc.terminate()
                if not proc.waitForFinished(800):
                    proc.kill()
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

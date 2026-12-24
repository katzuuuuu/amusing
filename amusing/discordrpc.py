"""Optional Discord Rich Presence via local discord-ipc socket.

This is best-effort and fully optional: failures are silent and retried with
backoff. No UI thread blocking; a small worker thread owns the socket.
"""

from __future__ import annotations

import json
import os
import queue
import socket
import struct
import threading
import time
import uuid
from typing import Any

from PySide6.QtCore import QObject

OP_HANDSHAKE = 0
OP_FRAME = 1
OP_CLOSE = 2
OP_PING = 3
OP_PONG = 4


def _socket_paths() -> list[str]:
    bases: list[str] = []
    for env in ("XDG_RUNTIME_DIR", "TMPDIR", "TMP", "TEMP"):
        value = os.environ.get(env)
        if value:
            bases.append(value)
    bases.append("/tmp")
    # Flatpak / sandboxed layouts sometimes expose this path.
    uid = getattr(os, "getuid", lambda: None)()
    if uid is not None:
        bases.append(f"/run/user/{uid}")
    seen: set[str] = set()
    paths: list[str] = []
    for base in bases:
        for i in range(10):
            path = os.path.join(base, f"discord-ipc-{i}")
            if path in seen:
                continue
            seen.add(path)
            paths.append(path)
    return paths


class _RpcWorker(threading.Thread):
    def __init__(self, client_id: str, commands: "queue.Queue[dict[str, Any] | None]") -> None:
        super().__init__(name="amusing-discord-rpc", daemon=True)
        self.client_id = str(client_id)
        self.commands = commands
        self._stop = threading.Event()
        self._sock: socket.socket | None = None
        self._connected = False
        self._next_connect = 0.0
        self._backoff = 2.0
        self._last_activity: dict[str, Any] | None = None
        self._last_activity_sent: dict[str, Any] | None = None

    def stop(self) -> None:
        self._stop.set()
        try:
            self.commands.put_nowait(None)
        except Exception:
            pass

    def run(self) -> None:
        while not self._stop.is_set():
            try:
                msg = self.commands.get(timeout=0.5)
            except queue.Empty:
                msg = "__tick__"
            if msg is None:
                break
            if isinstance(msg, dict):
                cmd = msg.get("cmd")
                if cmd == "set_activity":
                    self._last_activity = msg.get("activity")
                elif cmd == "clear_activity":
                    self._last_activity = None
                elif cmd == "shutdown":
                    break

            now = time.monotonic()
            if not self._connected and now >= self._next_connect:
                self._connect()

            if self._connected:
                self._flush_activity()

        self._close()

    def _connect(self) -> None:
        self._close()
        for path in _socket_paths():
            if self._stop.is_set():
                return
            try:
                if not os.path.exists(path):
                    continue
                sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                sock.settimeout(2.0)
                sock.connect(path)
                self._sock = sock
                self._send(OP_HANDSHAKE, {"v": 1, "client_id": self.client_id})
                self._recv()  # handshake response (ignored)
                self._connected = True
                self._backoff = 2.0
                self._last_activity_sent = object()  # force resend  # type: ignore[assignment]
                return
            except Exception:
                self._close()
                continue
        # No socket found / all failed.
        self._connected = False
        self._next_connect = time.monotonic() + self._backoff
        self._backoff = min(self._backoff * 2, 30.0)

    def _flush_activity(self) -> None:
        if not self._connected:
            return
        if self._last_activity == self._last_activity_sent:
            return
        payload = {
            "cmd": "SET_ACTIVITY",
            "args": {
                "pid": os.getpid(),
                "activity": self._last_activity,
            },
            "nonce": uuid.uuid4().hex,
        }
        try:
            self._send(OP_FRAME, payload)
            self._recv()  # ignore response/errors; Discord may reply async
            self._last_activity_sent = self._last_activity
        except Exception:
            # Connection likely dropped; retry later.
            self._close()
            self._connected = False
            self._next_connect = time.monotonic() + self._backoff
            self._backoff = min(self._backoff * 2, 30.0)

    def _send(self, op: int, payload: dict[str, Any]) -> None:
        if self._sock is None:
            raise RuntimeError("not connected")
        raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        header = struct.pack("<II", int(op), len(raw))
        self._sock.sendall(header + raw)

    def _recv(self) -> dict[str, Any] | None:
        if self._sock is None:
            return None
        header = self._recv_exact(8)
        if not header:
            return None
        _op, length = struct.unpack("<II", header)
        if length <= 0 or length > 1024 * 1024:
            return None
        data = self._recv_exact(length)
        if not data:
            return None
        try:
            return json.loads(data.decode("utf-8"))
        except Exception:
            return None

    def _recv_exact(self, n: int) -> bytes:
        assert self._sock is not None
        chunks: list[bytes] = []
        remaining = n
        while remaining > 0:
            chunk = self._sock.recv(remaining)
            if not chunk:
                raise ConnectionError("socket closed")
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    def _close(self) -> None:
        sock = self._sock
        self._sock = None
        self._connected = False
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except Exception:
                pass
            try:
                sock.close()
            except Exception:
                pass


class DiscordRpc(QObject):
    """Tiny facade used by the UI/player layer."""

    def __init__(self, client_id: str = "", parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.client_id = str(client_id or "").strip()
        self.enabled = False
        self._queue: queue.Queue[dict[str, Any] | None] = queue.Queue()
        self._worker: _RpcWorker | None = None

    def set_client_id(self, client_id: str) -> None:
        client_id = str(client_id or "").strip()
        if client_id == self.client_id:
            return
        was_enabled = self.enabled
        if was_enabled:
            self.set_enabled(False)
        self.client_id = client_id
        if was_enabled:
            self.set_enabled(True)

    def set_enabled(self, enabled: bool) -> None:
        enabled = bool(enabled) and bool(self.client_id)
        if enabled == self.enabled:
            # If enabled requested but no client id, stay disabled.
            self.enabled = enabled
            return
        if not enabled and self._worker is not None:
            # Best-effort clear before stopping the worker.
            try:
                self._queue.put_nowait({"cmd": "clear_activity"})
            except Exception:
                pass
        self.enabled = enabled
        if enabled:
            self._start()
        else:
            self._stop()

    def update(
        self,
        *,
        title: str,
        artist: str = "",
        playing: bool = False,
        position_ms: int = 0,
        duration_ms: int = 0,
    ) -> None:
        if not self.enabled or self._worker is None:
            return
        activity: dict[str, Any] = {
            "type": 2,  # Listening
            "details": title or "Unknown track",
            "state": artist or "Unknown artist",
            "assets": {
                "large_image": "amusing",
                "large_text": "amusing",
            },
        }
        if playing and duration_ms > 0:
            now = int(time.time())
            start = now - max(0, int(position_ms // 1000))
            end = start + max(1, int(duration_ms // 1000))
            activity["timestamps"] = {"start": start, "end": end}
        # When paused, omit timestamps so Discord doesn't show a running timer.
        self._queue_put({"cmd": "set_activity", "activity": activity})

    def clear(self) -> None:
        if not self.enabled or self._worker is None:
            return
        self._queue_put({"cmd": "clear_activity"})

    def shutdown(self) -> None:
        self._stop()

    def _start(self) -> None:
        if self._worker is not None and self._worker.is_alive():
            return
        self._queue = queue.Queue()
        self._worker = _RpcWorker(self.client_id, self._queue)
        self._worker.start()

    def _stop(self) -> None:
        worker = self._worker
        self._worker = None
        if worker is not None:
            worker.stop()
            worker.join(timeout=1.5)

    def _queue_put(self, msg: dict[str, Any]) -> None:
        q = self._queue
        try:
            # Coalesce redundant pending updates by draining stale activity msgs.
            if msg.get("cmd") in ("set_activity", "clear_activity"):
                pending: list[dict[str, Any] | None] = []
                while True:
                    try:
                        item = q.get_nowait()
                    except queue.Empty:
                        break
                    if isinstance(item, dict) and item.get("cmd") in ("set_activity", "clear_activity"):
                        continue
                    pending.append(item)
                for item in pending:
                    q.put_nowait(item)
            q.put_nowait(msg)
        except Exception:
            pass

#!/usr/bin/python3
"""Standalone MPRIS2 service process (GLib/Gio) for correct D-Bus wire types.

This runs as a helper owned by the Qt app. It is the single D-Bus owner/exporter;
the app sends state over stdin JSON lines and receives control events over stdout.
"""
from __future__ import annotations

import json
import os
import signal
import sys

import gi

gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

BUS_NAME = "org.mpris.MediaPlayer2.amusing"
OBJ = "/org/mpris/MediaPlayer2"
ROOT = "org.mpris.MediaPlayer2"
PLAYER = "org.mpris.MediaPlayer2.Player"
PROPS = "org.freedesktop.DBus.Properties"

XML = """
<node>
  <interface name="org.mpris.MediaPlayer2">
    <method name="Raise"/><method name="Quit"/>
    <property name="CanQuit" type="b" access="read"/>
    <property name="CanRaise" type="b" access="read"/>
    <property name="HasTrackList" type="b" access="read"/>
    <property name="Identity" type="s" access="read"/>
    <property name="DesktopEntry" type="s" access="read"/>
    <property name="SupportedUriSchemes" type="as" access="read"/>
    <property name="SupportedMimeTypes" type="as" access="read"/>
  </interface>
  <interface name="org.mpris.MediaPlayer2.Player">
    <method name="Next"/><method name="Previous"/><method name="Pause"/>
    <method name="PlayPause"/><method name="Stop"/><method name="Play"/>
    <method name="Seek"><arg direction="in" name="Offset" type="x"/></method>
    <method name="SetPosition"><arg direction="in" name="TrackId" type="o"/><arg direction="in" name="Position" type="x"/></method>
    <method name="OpenUri"><arg direction="in" name="Uri" type="s"/></method>
    <signal name="Seeked"><arg name="Position" type="x"/></signal>
    <property name="PlaybackStatus" type="s" access="read"/>
    <property name="LoopStatus" type="s" access="readwrite"/>
    <property name="Rate" type="d" access="readwrite"/>
    <property name="Shuffle" type="b" access="readwrite"/>
    <property name="Metadata" type="a{sv}" access="read"/>
    <property name="Volume" type="d" access="readwrite"/>
    <property name="Position" type="x" access="read"><annotation name="org.freedesktop.DBus.Property.EmitsChangedSignal" value="false"/></property>
    <property name="MinimumRate" type="d" access="read"/>
    <property name="MaximumRate" type="d" access="read"/>
    <property name="CanGoNext" type="b" access="read"/>
    <property name="CanGoPrevious" type="b" access="read"/>
    <property name="CanPlay" type="b" access="read"/>
    <property name="CanPause" type="b" access="read"/>
    <property name="CanSeek" type="b" access="read"/>
    <property name="CanControl" type="b" access="read"/>
  </interface>
</node>
"""


def emit_event(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


class Service:
    def __init__(self):
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.loop = GLib.MainLoop()
        self.bus_name = BUS_NAME
        self._ids = []
        self._stdin_buf = b""
        self.metadata = {}
        self.state = {
            "PlaybackStatus": "Stopped",
            "LoopStatus": "None",
            "Rate": 1.0,
            "Shuffle": False,
            "Volume": 0.7,
            "Position": 0,  # us
            "MinimumRate": 0.25,
            "MaximumRate": 4.0,
            "CanGoNext": False,
            "CanGoPrevious": False,
            "CanPlay": True,
            "CanPause": False,
            "CanSeek": False,
            "CanControl": True,
        }
        self.root = {
            "CanQuit": True,
            "CanRaise": True,
            "HasTrackList": False,
            "Identity": "amusing",
            "DesktopEntry": "amusing",
            "SupportedUriSchemes": ["file"],
            "SupportedMimeTypes": [
                "audio/mpeg", "audio/flac", "audio/x-flac", "audio/mp4",
                "audio/ogg", "audio/opus", "audio/wav", "audio/x-wav", "audio/x-ms-wma",
            ],
        }

    # -- D-Bus export --------------------------------------------------------
    def export(self):
        node = Gio.DBusNodeInfo.new_for_xml(XML)
        for iface in node.interfaces:
            self._ids.append(
                self.bus.register_object(OBJ, iface, self._on_method, self._on_get, self._on_set)
            )
        # Try primary name, then instance name.
        for name in (BUS_NAME, f"{BUS_NAME}.instance{os.getpid()}"):
            if self._own_name(name):
                self.bus_name = name
                emit_event({"event": "ready", "name": name})
                return True
        emit_event({"event": "error", "message": "could not own mpris name"})
        return False

    def _own_name(self, name):
        # Deterministic RequestName (no queue) on the session bus.
        try:
            res = self.bus.call_sync(
                "org.freedesktop.DBus",
                "/org/freedesktop/DBus",
                "org.freedesktop.DBus",
                "RequestName",
                GLib.Variant("(su)", (name, 0x4)),  # DBUS_NAME_FLAG_DO_NOT_QUEUE
                GLib.VariantType("(u)"),
                Gio.DBusCallFlags.NONE,
                -1,
                None,
            )
            code = res.unpack()[0]
            return code in (1, 4)  # PRIMARY_OWNER or ALREADY_OWNER
        except Exception:
            return False

    def _on_method(self, conn, sender, obj, iface, method, params, invocation):
        try:
            args = params.unpack()
        except Exception:
            args = ()
        if iface == ROOT:
            if method == "Raise":
                emit_event({"event": "raise"})
            elif method == "Quit":
                emit_event({"event": "quit"})
            invocation.return_value(None)
            return
        if iface == PLAYER:
            if method == "Play":
                emit_event({"event": "play"})
            elif method == "Pause":
                emit_event({"event": "pause"})
            elif method == "PlayPause":
                emit_event({"event": "playpause"})
            elif method == "Stop":
                emit_event({"event": "stop"})
            elif method == "Next":
                emit_event({"event": "next"})
            elif method == "Previous":
                emit_event({"event": "previous"})
            elif method == "Seek":
                offset = int(args[0]) if args else 0
                emit_event({"event": "seek", "offset_us": offset})
            elif method == "SetPosition":
                track_id = str(args[0]) if len(args) > 0 else ""
                position_us = int(args[1]) if len(args) > 1 else 0
                emit_event({"event": "set_position", "track_id": track_id, "position_us": position_us})
            elif method == "OpenUri":
                uri = str(args[0]) if args else ""
                emit_event({"event": "open_uri", "uri": uri})
            invocation.return_value(None)
            return
        invocation.return_value(None)

    def _on_get(self, conn, sender, obj, iface, name):
        if iface == ROOT:
            return self._root_variant(name)
        if iface == PLAYER:
            return self._player_variant(name)
        return None

    def _on_set(self, conn, sender, obj, iface, name, value):
        if iface != PLAYER:
            return
        val = value.unpack()
        if name == "LoopStatus":
            emit_event({"event": "set_loop_status", "value": str(val)})
        elif name == "Rate":
            emit_event({"event": "set_rate", "value": float(val)})
        elif name == "Shuffle":
            emit_event({"event": "set_shuffle", "value": bool(val)})
        elif name == "Volume":
            emit_event({"event": "set_volume", "value": float(val)})

    def _root_variant(self, name):
        v = self.root[name]
        if name in ("CanQuit", "CanRaise", "HasTrackList"):
            return GLib.Variant("b", bool(v))
        if name in ("Identity", "DesktopEntry"):
            return GLib.Variant("s", str(v))
        if name in ("SupportedUriSchemes", "SupportedMimeTypes"):
            return GLib.Variant("as", list(v))
        raise KeyError(name)

    def _metadata_variant(self):
        b = GLib.VariantBuilder.new(GLib.VariantType("a{sv}"))
        for k, v in self.metadata.items():
            if k == "mpris:trackid":
                vv = GLib.Variant("o", str(v))
            elif k == "mpris:length":
                vv = GLib.Variant("x", int(v))  # int64 microseconds (wire-correct)
            elif k in ("xesam:artist", "xesam:albumArtist", "xesam:genre", "xesam:comment"):
                vv = GLib.Variant("as", [str(x) for x in (v or [])])
            elif k in ("xesam:trackNumber", "xesam:discNumber", "xesam:audioBitrate", "xesam:audioBpm"):
                vv = GLib.Variant("i", int(v))
            elif isinstance(v, bool):
                vv = GLib.Variant("b", v)
            elif isinstance(v, int):
                vv = GLib.Variant("x", v)
            elif isinstance(v, list):
                vv = GLib.Variant("as", [str(x) for x in v])
            else:
                vv = GLib.Variant("s", str(v))
            entry = GLib.VariantBuilder.new(GLib.VariantType("{sv}"))
            entry.add_value(GLib.Variant("s", k))
            entry.add_value(GLib.Variant("v", vv))
            b.add_value(entry.end())
        return b.end()

    def _player_variant(self, name):
        s = self.state
        if name == "PlaybackStatus":
            return GLib.Variant("s", str(s["PlaybackStatus"]))
        if name == "LoopStatus":
            return GLib.Variant("s", str(s["LoopStatus"]))
        if name == "Rate":
            return GLib.Variant("d", float(s["Rate"]))
        if name == "Shuffle":
            return GLib.Variant("b", bool(s["Shuffle"]))
        if name == "Metadata":
            return self._metadata_variant()
        if name == "Volume":
            return GLib.Variant("d", float(s["Volume"]))
        if name == "Position":
            return GLib.Variant("x", int(s["Position"]))
        if name == "MinimumRate":
            return GLib.Variant("d", float(s["MinimumRate"]))
        if name == "MaximumRate":
            return GLib.Variant("d", float(s["MaximumRate"]))
        if name in ("CanGoNext", "CanGoPrevious", "CanPlay", "CanPause", "CanSeek", "CanControl"):
            return GLib.Variant("b", bool(s[name]))
        raise KeyError(name)

    # -- state updates from app ----------------------------------------------
    def _emit_properties_changed(self, iface, changed: dict, invalidated=None):
        props = {}
        for k in changed:
            props[k] = self._metadata_variant() if k == "Metadata" else (
                self._player_variant(k) if iface == PLAYER else self._root_variant(k)
            )
        payload = GLib.Variant("(sa{sv}as)", (iface, props, invalidated or []))
        self.bus.emit_signal(None, OBJ, PROPS, "PropertiesChanged", payload)

    def _emit_seeked(self, position_us: int):
        self.bus.emit_signal(None, OBJ, PLAYER, "Seeked", GLib.Variant("(x)", (int(position_us),)))

    def apply_state(self, msg: dict):
        changed = {}
        # metadata first
        if "metadata" in msg:
            new_meta = msg["metadata"] or {}
            if new_meta != self.metadata:
                self.metadata = new_meta
                changed["Metadata"] = True
            else:
                self.metadata = new_meta
        mapping = {
            "playback_status": "PlaybackStatus",
            "loop_status": "LoopStatus",
            "rate": "Rate",
            "shuffle": "Shuffle",
            "volume": "Volume",
            "position_us": "Position",
            "can_go_next": "CanGoNext",
            "can_go_previous": "CanGoPrevious",
            "can_play": "CanPlay",
            "can_pause": "CanPause",
            "can_seek": "CanSeek",
            "can_control": "CanControl",
        }
        for src, dst in mapping.items():
            if src in msg:
                val = msg[src]
                if self.state.get(dst) != val:
                    self.state[dst] = val
                    if dst != "Position":  # EmitsChangedSignal=false
                        changed[dst] = True
                else:
                    self.state[dst] = val
        if changed:
            # emit only actual MPRIS properties (Metadata included)
            self._emit_properties_changed(PLAYER, changed)
        if "seeked_us" in msg and msg["seeked_us"] is not None:
            self._emit_seeked(int(msg["seeked_us"]))

    # -- stdin loop ----------------------------------------------------------
    def start_stdin(self):
        flags = GLib.IOCondition.IN | GLib.IOCondition.HUP | GLib.IOCondition.ERR
        GLib.io_add_watch(sys.stdin.fileno(), flags, self._on_stdin)

    def _on_stdin(self, fd, condition):
        if condition & (GLib.IOCondition.HUP | GLib.IOCondition.ERR):
            # Drain remaining bytes then exit.
            try:
                while True:
                    chunk = os.read(fd, 65536)
                    if not chunk:
                        break
                    self._stdin_buf += chunk
            except Exception:
                pass
            self._consume_stdin_lines(final=True)
            self.loop.quit()
            return False
        try:
            chunk = os.read(fd, 65536)
        except BlockingIOError:
            return True
        except Exception:
            self.loop.quit()
            return False
        if not chunk:
            self.loop.quit()
            return False
        self._stdin_buf += chunk
        self._consume_stdin_lines(final=False)
        return True

    def _consume_stdin_lines(self, final: bool) -> None:
        while b"\n" in self._stdin_buf:
            line, self._stdin_buf = self._stdin_buf.split(b"\n", 1)
            self._handle_stdin_line(line)
        if final and self._stdin_buf.strip():
            self._handle_stdin_line(self._stdin_buf)
            self._stdin_buf = b""

    def _handle_stdin_line(self, line: bytes) -> None:
        line = line.strip()
        if not line:
            return
        try:
            msg = json.loads(line.decode("utf-8", "replace"))
        except Exception:
            return
        if msg.get("cmd") == "quit":
            self.loop.quit()
            return
        if msg.get("cmd") == "state":
            try:
                self.apply_state(msg.get("state") or {})
            except Exception as e:
                emit_event({"event": "error", "message": str(e)})


def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    signal.signal(signal.SIGINT, lambda *_: sys.exit(0))
    svc = Service()
    if not svc.export():
        sys.exit(1)
    svc.start_stdin()
    svc.loop.run()


if __name__ == "__main__":
    main()

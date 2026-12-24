"""Persistent configuration: sources, playlists and player settings."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from .paths import CONFIG_PATH, PLAYLIST_IMAGE_DIR

PLAYLIST_KINDS = ("manual", "smart", "folder", "random")

SMART_FIELDS = [
    ("title", "Title"),
    ("artist", "Artist"),
    ("album", "Album"),
    ("genre", "Genre"),
    ("year", "Year"),
    ("duration", "Duration (min)"),
]

TEXT_OPS = ["contains", "is", "is not", "starts with", "ends with"]
NUMBER_OPS = ["is", "is not", "is at least", "is at most"]


@dataclass
class Playlist:
    id: str
    name: str
    kind: str
    tracks: list[str] = field(default_factory=list)
    folder: str = ""
    rules: list[dict] = field(default_factory=list)
    match: str = "all"
    image: str = ""
    pinned: bool = False
    limit: int = 30

    @classmethod
    def new(cls, name: str, kind: str, **kwargs) -> "Playlist":
        return cls(id=uuid.uuid4().hex[:12], name=name, kind=kind, **kwargs)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "kind": self.kind,
            "tracks": list(self.tracks),
            "folder": self.folder,
            "rules": [dict(rule) for rule in self.rules],
            "match": self.match,
            "image": self.image,
            "pinned": bool(self.pinned),
            "limit": int(self.limit),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Playlist":
        kind = str(data.get("kind", "manual"))
        if kind not in PLAYLIST_KINDS:
            kind = "manual"
        playlist = cls(
            id=str(data.get("id") or uuid.uuid4().hex[:12]),
            name=str(data.get("name") or "Untitled playlist"),
            kind=kind,
        )
        playlist.tracks = [str(p) for p in data.get("tracks") or [] if isinstance(p, str)]
        playlist.folder = str(data.get("folder") or "")
        playlist.rules = [
            {
                "field": str(rule.get("field", "title")),
                "op": str(rule.get("op", "contains")),
                "value": str(rule.get("value", "")),
            }
            for rule in data.get("rules") or []
            if isinstance(rule, dict)
        ]
        playlist.match = "any" if data.get("match") == "any" else "all"
        playlist.image = str(data.get("image") or "")
        playlist.pinned = bool(data.get("pinned", False))
        try:
            playlist.limit = max(1, min(1000, int(data.get("limit", 30))))
        except (TypeError, ValueError):
            playlist.limit = 30
        return playlist


class Store:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else CONFIG_PATH
        self.sources: list[str] = []
        self.playlists: list[Playlist] = []
        self.settings = {
            "volume": 75,
            "repeat": "off",
            "shuffle": False,
            "sidebarCollapsed": False,
            "accent": "#426BFF",
            "favorites": [],
            "designVersion": 2,
            "backgroundImage": "",
            "backgroundEnabled": False,
            "backgroundOpacity": 35,
            "watchLibrary": True,
            "autoCacheOnScan": False,
            "closeToTray": True,
            "discordRpc": False,
            "discordRpcClientId": "",
            "themePresets": [],
        }
        self.load()

    # -- persistence ---------------------------------------------------------
    def load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return

        for source in data.get("sources", []):
            if isinstance(source, str) and source not in self.sources:
                self.sources.append(source)

        for item in data.get("playlists", []):
            if not isinstance(item, dict):
                continue
            try:
                self.playlists.append(Playlist.from_dict(item))
            except (TypeError, ValueError):
                continue

        settings = data.get("settings") or {}
        try:
            volume = int(settings.get("volume", 75))
            self.settings["volume"] = max(0, min(100, volume))
        except (TypeError, ValueError):
            pass
        if settings.get("repeat") in ("off", "all", "one"):
            self.settings["repeat"] = settings["repeat"]
        self.settings["shuffle"] = bool(settings.get("shuffle", False))
        self.settings["sidebarCollapsed"] = bool(
            settings.get("sidebarCollapsed", True)
        )
        accent = settings.get("accent")
        if isinstance(accent, str) and accent.strip():
            self.settings["accent"] = accent.strip()
        favorites = settings.get("favorites")
        if isinstance(favorites, list):
            self.settings["favorites"] = [
                str(path) for path in favorites if isinstance(path, str)
            ]
        try:
            design_version = int(settings.get("designVersion", 1))
        except (TypeError, ValueError):
            design_version = 1
        if design_version < 2:
            self.settings["designVersion"] = 2
            self.settings["sidebarCollapsed"] = False
            if self.settings["accent"].upper() == "#E9B872":
                self.settings["accent"] = "#426BFF"

        bg = settings.get("backgroundImage")
        if isinstance(bg, str):
            self.settings["backgroundImage"] = bg.strip()
        self.settings["backgroundEnabled"] = bool(
            settings.get("backgroundEnabled", False)
        )
        try:
            opacity = int(settings.get("backgroundOpacity", 35))
            self.settings["backgroundOpacity"] = max(0, min(90, opacity))
        except (TypeError, ValueError):
            pass

        if "watchLibrary" in settings:
            self.settings["watchLibrary"] = bool(settings.get("watchLibrary", True))
        if "autoCacheOnScan" in settings:
            self.settings["autoCacheOnScan"] = bool(settings.get("autoCacheOnScan", False))
        if "closeToTray" in settings:
            self.settings["closeToTray"] = bool(settings.get("closeToTray", True))
        if "discordRpc" in settings:
            self.settings["discordRpc"] = bool(settings.get("discordRpc", False))
        cid = settings.get("discordRpcClientId")
        if isinstance(cid, str):
            self.settings["discordRpcClientId"] = cid.strip()

        presets = settings.get("themePresets")
        if isinstance(presets, list):
            cleaned = []
            for item in presets:
                if not isinstance(item, dict):
                    continue
                name = str(item.get("name") or "").strip()
                if not name:
                    continue
                accent = str(item.get("accent") or "#426BFF")
                cleaned.append({
                    "name": name,
                    "accent": accent,
                    "backgroundImage": str(item.get("backgroundImage") or ""),
                    "backgroundEnabled": bool(item.get("backgroundEnabled", False)),
                    "backgroundOpacity": max(0, min(90, int(item.get("backgroundOpacity", 35) or 0))),
                })
            self.settings["themePresets"] = cleaned[:30]

    def save(self) -> None:
        payload = {
            "version": 1,
            "sources": list(self.sources),
            "playlists": [playlist.to_dict() for playlist in self.playlists],
            "settings": dict(self.settings),
        }
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_suffix(".tmp")
            temp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            temp.replace(self.path)
        except OSError:
            pass

    # -- sources -------------------------------------------------------------
    # -- theme presets -------------------------------------------------------
    def theme_presets(self) -> list[dict]:
        presets = self.settings.get("themePresets")
        return list(presets) if isinstance(presets, list) else []

    def save_theme_preset(self, name: str) -> dict:
        name = str(name or "").strip()
        preset = {
            "name": name,
            "accent": str(self.settings.get("accent") or "#426BFF"),
            "backgroundImage": str(self.settings.get("backgroundImage") or ""),
            "backgroundEnabled": bool(self.settings.get("backgroundEnabled", False)),
            "backgroundOpacity": max(0, min(90, int(self.settings.get("backgroundOpacity", 35) or 0))),
        }
        presets = [p for p in self.theme_presets() if str(p.get("name", "")).strip().lower() != name.lower()]
        presets.insert(0, preset)
        self.settings["themePresets"] = presets[:30]
        self.save()
        return preset

    def get_theme_preset(self, name: str) -> dict | None:
        needle = str(name or "").strip().lower()
        for preset in self.theme_presets():
            if str(preset.get("name", "")).strip().lower() == needle:
                return dict(preset)
        return None

    def delete_theme_preset(self, name: str) -> bool:
        needle = str(name or "").strip().lower()
        presets = self.theme_presets()
        kept = [p for p in presets if str(p.get("name", "")).strip().lower() != needle]
        if len(kept) == len(presets):
            return False
        self.settings["themePresets"] = kept
        self.save()
        return True

    def add_source(self, path: str) -> bool:
        path = str(Path(path).expanduser().resolve())
        if path in self.sources:
            return False
        self.sources.append(path)
        self.save()
        return True

    def remove_source(self, path: str) -> None:
        if path in self.sources:
            self.sources.remove(path)
            self.save()

    # -- playlists -----------------------------------------------------------
    def playlist(self, playlist_id: str) -> Playlist | None:
        return next((p for p in self.playlists if p.id == playlist_id), None)

    def add_playlist(self, playlist: Playlist) -> None:
        self.playlists.append(playlist)
        self.save()

    def delete_playlist(self, playlist_id: str) -> None:
        playlist = self.playlist(playlist_id)
        if playlist is not None:
            self._remove_image_file(playlist)
        self.playlists = [p for p in self.playlists if p.id != playlist_id]
        self.save()

    @staticmethod
    def _remove_image_file(playlist: Playlist) -> None:
        if not playlist.image:
            return
        try:
            target = Path(playlist.image)
            if target.parent.resolve() != PLAYLIST_IMAGE_DIR.resolve():
                return
            if target.is_file():
                target.unlink()
        except OSError:
            pass

    def save_playlist(self) -> None:
        self.save()

    def playlists_of_kind(self, kind: str) -> list[Playlist]:
        return [p for p in self.playlists if p.kind == kind]


def _numeric(value: object) -> float | None:
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def _track_value(track, field_name: str) -> str | float | None:
    if field_name == "year":
        text = str(getattr(track, "year", "") or "")
        digits = "".join(ch for ch in text[:4] if ch.isdigit())
        return int(digits) if len(digits) == 4 else None
    if field_name == "duration":
        return (getattr(track, "duration_ms", 0) or 0) / 60000
    return str(getattr(track, field_name, "") or "").casefold()


def rule_matches(track, rule: dict) -> bool:
    field_name = str(rule.get("field", ""))
    op = str(rule.get("op", "contains"))
    raw = str(rule.get("value", "")).strip()
    if not raw:
        return True

    value = _track_value(track, field_name)
    if field_name in ("year", "duration"):
        needle = _numeric(raw)
        if value is None or needle is None:
            if op == "is not":
                return True
            return False
        if field_name == "year" and op in ("is", "is not"):
            equal = int(value) == int(needle)
            return not equal if op == "is not" else equal
        if op == "is at least":
            return float(value) >= needle
        if op == "is at most":
            return float(value) <= needle
        if op == "is":
            return float(value) == needle
        if op == "is not":
            return float(value) != needle
        return False

    text = str(value or "").casefold()
    needle = raw.casefold()
    if op == "contains":
        return needle in text
    if op == "is":
        return text == needle
    if op == "is not":
        return text != needle
    if op == "starts with":
        return text.startswith(needle)
    if op == "ends with":
        return text.endswith(needle)
    return False


def smart_matches(track, rules: list[dict], match: str = "all") -> bool:
    active = [rule for rule in rules if str(rule.get("value", "")).strip()]
    if not active:
        return False
    checks = [rule_matches(track, rule) for rule in active]
    return any(checks) if match == "any" else all(checks)

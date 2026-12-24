"""Shared filesystem locations."""

import os
from pathlib import Path

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "amusing"
CONFIG_PATH = CONFIG_DIR / "config.json"

CACHE_DIR = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "amusing"
WAVEFORM_DIR = CACHE_DIR / "waveforms"
THUMB_DIR = CACHE_DIR / "thumbs"
TRACKS_CACHE = CACHE_DIR / "tracks.json"

PLAYLIST_IMAGE_DIR = CONFIG_DIR / "playlist-images"

# amusing

A local desktop music player with a sharp, terminal-inspired interface: a
narrow monospace sidebar, an atmospheric library view, cover-art thumbnails, a
waveform seek bar and a full transport bar. Built with PySide6, mutagen and
pydub; no online services, no account, nothing leaves your machine.

![amusing](screenshot.png)

## Design

The interface is a single dark, monospace environment built around an electric
blue → indigo → violet signal. Every surface is square: no rounded corners,
pills or floating cards. Panels are separated by 1px rules rather than shadows,
headings are uppercase with tracked-out metadata, and the background carries a
soft radial glow instead of a flat fill. Selection, hover and playing states
are painted directly into the track table, and the player bar is integrated
into the bottom of the window rather than floating over it.

The accent is still configurable — see **Settings → ACCENT SIGNAL**. Changing it
re-tints highlights, the play button, the waveform and the focus rings live,
while the underlying layout stays the same.

## What it does

### Library

- Add any number of **music source folders** in Settings. They are remembered
  between launches and scanned in the background, one scan at a time.
- Metadata, durations and artwork are cached under `~/.cache/amusing`, so the
  second start is fast. Files are re-read automatically when they change.
- Handles MP3, FLAC, M4A/AAC, Ogg Vorbis, Opus, WAV and WMA. Tags come from
  mutagen, with an ffprobe fallback for containers mutagen cannot fully parse
  (for example RIFF/ID3 WAV files).
- The track list sorts by album artist, album, disc and track number and shows
  artwork, title, artist, album and duration in compact rows. Click a row to
  select it, double-click or press `Enter` to play; the playing row keeps a
  blue accent bar and a tinted background.
- **Albums** and **Artists** in the sidebar sort the library by album or artist
  and show group counts plus total duration. Right-click any track and choose
  **Show album** / **Show artist** to open a filtered view of that group; the
  back button returns to the previous collection.
- **Favorites** is a real, persisted view. Toggle the star in the player bar or
  use the track context menu; favorites are stored in the config and reorder
  by when they were added.
- The search field under the page title filters the current list by title,
  artist, album, genre or file name. `Ctrl+F` focuses it and `Esc` clears it.
  Empty results offer a one-click **CLEAR SEARCH** action.
- **Play All** and **Shuffle** at the top of any collection start the visible
  list as a queue (Shuffle enables shuffle and starts immediately).
- Drag audio files onto the window to play them straight away, or drop a folder
  to add it as a new library source.
- The accent color is configurable in **Settings** with a color wheel or a hex
  code. It applies live to highlights, the play button, the waveform and the
  player bar, and is remembered between launches.

### Playlists

The sidebar groups playlists by kind, with a dedicated section for each kind
that exists. The **+** next to **PLAYLISTS** creates a playlist of any of the
four kinds; each visible section keeps its own **+** for creating more of that
kind.

- **Playlists** — manual lists. Add tracks from the library, remove them again,
  rename or delete the playlist. The files themselves are never touched.
- **Smart playlists** — a list of rules evaluated against the library, matched
  with *all* or *any*. Rules cover title, artist, album, genre, year and
  duration, with operators such as *contains*, *is*, *starts with*,
  *is at least* or *is at most*. Edit the rules at any time and the contents
  update instantly.
- **Folders** — "everything inside this folder". A folder playlist needs no
  library source: point it at any folder and its audio files appear, rescanned
  on demand. Useful for one-off collections, downloads or samples.
- **Random** — pick a number of tracks at random from the library. The set is
  saved as a snapshot; press *New picks* or use the context menu to reroll it.

### Sidebar

The sidebar is a narrow monospace rail with a numbered navigation stack:
**Library**, **Albums**, **Artists**, **Favorites** and **Settings**, followed
by the playlist sections. It can be collapsed to a square-cover rail with the
toggle at the top; the expanded state is the default and is remembered.
Right-click any playlist to **Set image…**, pin it to the top, rename, delete
or reroll it. Pinned playlists sit in their own section above the rest.
Playlist images are cropped to a square and stored with the app config.

Right-click a playlist in the sidebar to play, set an image, pin, rename, edit
rules, rescan or delete it. Right-click a track for play, add-to-playlist,
favorite, show album/artist, remove-from-playlist, track info and "show in file
manager".

### Playback

- Play/pause, previous, next, shuffle and repeat. Repeat cycles through
  **off**, **playlist** and **one song**; the repeat button shows a small `1`
  in one-song mode.
- Shuffle: left-click toggles shuffle without changing the current song;
  right-click enables shuffle and immediately jumps to another track.
- The playing track is highlighted in the list; the player bar shows its
  artwork, title, artist, a favorite toggle and a centered transport.
- Waveform seek bar generated from the audio with pydub and numpy and cached
  per file. It spans the player bar under the transport: click or drag to seek,
  hover for a marked target time, and the played portion fills with the
  blue → violet gradient.
- Horizontal volume control with a speaker glyph, tick marks, a live numeric
  readout and a hover target mark. Elapsed and total time sit at the waveform's
  edges, with playback state always visible.
- Opening single files with **Ctrl+O** or drag and drop plays them as an ad-hoc
  queue without adding them to the library.
- **MPRIS2** is exposed on the session bus, so desktop media dashboards
  (GNOME Shell, KDE Plasma, Quickshell/Waybar widgets, media keys and similar)
  see the player, its artwork, title, artist, album, position and state, and
  can play, pause, stop, skip, seek, change volume, shuffle and repeat.

### Desktop integration

`amusing.desktop` and `assets/amusing.png` give the app a proper entry and icon
in application menus and media panels. To install the entry for the current
user:

```bash
cp amusing.desktop ~/.local/share/applications/
update-desktop-database ~/.local/share/applications
```

The desktop entry uses absolute paths for the project, its `.venv` and the icon;
update `Exec`, `TryExec` and `Icon` if the project moves. To also make the icon
available to themed icon lookups, copy it into the user icon tree:

```bash
mkdir -p ~/.local/share/icons/hicolor/256x256/apps
cp assets/amusing.png ~/.local/share/icons/hicolor/256x256/apps/amusing.png
```

The MPRIS service is registered automatically at startup — no separate daemon
is needed.

### Details

- **Track info** shows format, codec, bitrate, sample rate, channels, bit
  depth, file size and path, plus every raw tag in the file.

![Track info and raw tags](screenshot-tags.png)

## Keyboard

| Key | Action |
| --- | --- |
| `Space` | Play / pause |
| `←` / `→` | Seek 5 s |
| `Shift+←` / `Shift+→` | Seek 30 s |
| `↑` / `↓` | Volume up / down (when a list or input is not focused) |
| `Ctrl+O` | Open audio files |
| `Ctrl+F` | Search the current list |
| `Esc` | Clear the search |
| `Enter` on a row | Play from that row |

## Run

```bash
cd ~/amusing
.venv/bin/python main.py
# or open one or more files directly
.venv/bin/python main.py /path/to/track.flac /path/to/another.opus
```

Dependencies are in `requirements.txt` and already installed in `.venv`:

```bash
.venv/bin/pip install -r requirements.txt
```

**ffmpeg** must be on `PATH` (pydub uses it for waveform decoding and it
provides the `ffprobe` fallback). On Python 3.13+ the stdlib `audioop` module was
removed, so `audioop-lts` is installed for pydub.

## Data locations

| Path | Contents |
| --- | --- |
| `~/.config/amusing/config.json` | source folders, playlists, favorites, accent color, sidebar and player settings |
| `~/.config/amusing/playlist-images/` | square images chosen for playlists |
| `~/.cache/amusing/tracks.json` | cached track metadata |
| `~/.cache/amusing/waveforms/` | cached waveform peaks |
| `~/.cache/amusing/thumbs/` | cached artwork thumbnails |

Clearing the cache is safe and available in Settings; it rebuilds on demand.
`XDG_CONFIG_HOME` and `XDG_CACHE_HOME` are respected.

## Layout

```
amusing/
├── main.py               entry point, app and theme wiring
├── amusing/
│   ├── theme.py          palette, font selection, stylesheet
│   ├── paths.py          shared config/cache locations
│   ├── store.py          sources, playlists, smart-rule evaluation
│   ├── library.py        track model, metadata cache, background scanner
│   ├── metadata.py       tag/cover/technical info extraction
│   ├── thumbs.py         lazy, cached artwork thumbnails
│   ├── waveform.py       peak analysis, cache, waveform seek widget
│   ├── mpris.py          MPRIS2 desktop media integration
│   ├── player.py         queue, shuffle and repeat engine
│   ├── playerbar.py      bottom transport bar
│   ├── tracktable.py     thumbnail track table
│   ├── widgets.py        cover art, play/icon buttons, elided labels
│   ├── pages.py          collection, settings, smart-rules and info dialogs
│   └── window.py         main window, sidebar, navigation and wiring
├── assets/               application icons
├── amusing.desktop       desktop entry for menus and dashboards
├── requirements.txt
├── screenshot.png
└── screenshot-tags.png
```

## Notes and limits

- Playback uses `QMediaPlayer` (Qt Multimedia), so gapless playback and exotic
  codecs depend on the ffmpeg backend installed with Qt.
- Waveform generation decodes the whole file on a worker thread; the first load
  of a long track can take a moment, after which it is cached.
- Manual playlists store absolute paths. Tracks that no longer exist are skipped
  silently; folder playlists can be rescanned if their contents change.
- Folder playlists currently use the folder as their name; delete and recreate
  one to point it somewhere else.
- A smart playlist with no rules (or only empty values) matches nothing rather
  than the whole library.
- The app is intentionally local-only: no streaming, scrobbling or network
  access.
- MPRIS2 is optional: if the session bus is unavailable the player still runs
  normally, it simply will not appear in desktop media dashboards.

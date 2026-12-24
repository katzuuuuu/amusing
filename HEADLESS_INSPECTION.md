# Headless inspection / testing notes (for agents)

This documents how the Qt/PySide6 `amusing` app was inspected and tested in the
background without showing a window. It is meant as a handoff for agents working
on the fork (including a GTK port).

## 1) Run without a visible window (Qt)

Use Qt's offscreen platform. This renders in memory and does not open a desktop
window:

```bash
cd /home/miko/amusing
QT_QPA_PLATFORM=offscreen .venv/bin/python main.py
```

For short smoke tests, add a timeout so a stuck run exits:

```bash
QT_QPA_PLATFORM=offscreen timeout 8 .venv/bin/python main.py
echo "exit=$?"   # 124 means timeout (it started and stayed alive)
```

## 2) Never touch real user config/cache during tests

The app reads/writes:
- config: `~/.config/amusing/config.json` (or `$XDG_CONFIG_HOME/amusing/config.json`)
- cache:  `~/.cache/amusing/`            (or `$XDG_CACHE_HOME/amusing/`)

For automated inspection, point XDG dirs at temp locations:

```bash
mkdir -p /tmp/opencode/cfg/amusing
cp ~/.config/amusing/config.json /tmp/opencode/cfg/amusing/config.json  # optional seed

QT_QPA_PLATFORM=offscreen \
XDG_CONFIG_HOME=/tmp/opencode/cfg \
XDG_CACHE_HOME=/tmp/opencode/cache \
  /home/miko/amusing/.venv/bin/python /tmp/opencode/my_test.py
```

Notes:
- Seeding from the real config is useful when you want a real library/sources.
- If you seed, copy into a temp dir first; do not point `XDG_CONFIG_HOME` at
  `~/.config`.
- For library/waveform/thumb tests, reusing the real cache (`XDG_CACHE_HOME=$HOME/.cache`)
  is fine because cache is disposable/rebuildable; be deliberate about this.

## 3) Drive the app from a Python script (preferred)

Instead of only launching `main.py`, import the app and control it directly.
This gives access to internal state and avoids flaky GUI automation.

Template:

```python
import os, sys, time
from pathlib import Path

# Isolate config before importing/constructing the app.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["XDG_CONFIG_HOME"] = "/tmp/opencode/cfg"
os.environ["XDG_CACHE_HOME"] = str(Path.home() / ".cache")  # optional: reuse cache
sys.path.insert(0, "/home/miko/amusing")

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication
from amusing import theme
from amusing.window import MainWindow

def pump(app, seconds=0.4):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.02)

def wait_for(app, cond, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.05)
    return False

app = QApplication([])
app.setStyle("Fusion")
theme.init_font()
app.setFont(QFont(theme.FONT_FAMILY, 10))
app.setStyleSheet(theme.STYLESHEET)

w = MainWindow()
w.show()
w.resize(1440, 900)

# Wait for background library scan to finish.
wait_for(app, lambda: len(w.library) > 0 and not w._library_scanning, timeout=90)
pump(app, 1.0)

# Inspect state.
print("tracks", len(w.library))
print("current", w.engine.current.display_title if w.engine.current else None)

# Drive behavior.
w.show_all_music()
pump(app)
w._play_page(0)
wait_for(app, lambda: w.engine.current is not None, timeout=10)
pump(app, 0.5)
print("playing", w.engine.is_playing, "status", w.engine.playback_status)

# Simulate UI interactions.
w.collection_page.search.setText("megalo")
pump(app, 0.5)
w.player_bar.volume.setValue(55)
pump(app, 0.2)

# Assert expected results.
assert w.engine.current is not None

# Optional screenshot (offscreen render).
w.grab().save("/tmp/opencode/inspect.png")
```

Run it:

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python /tmp/opencode/my_test.py
```

## 4) What to inspect

Useful state/entry points in this codebase:

- Window/navigation: `w._current_view`, `w.show_all_music()`, `w.show_albums()`,
  `w.show_artists()`, `w.show_favorites()`, `w.show_settings()`,
  `w.open_playlist(id)`, `w._play_page(index)`, `w.play_paths([...])`
- Library: `w.library`, `w._library_scanning`, `w._index`
- Playback engine: `w.engine.current`, `w.engine.is_playing`,
  `w.engine.playback_status`, `w.engine.position`, `w.engine.duration`,
  `w.engine.queue`, `w.engine.shuffle`, `w.engine.repeat`, `w.engine.volume`
- Player bar/UI: `w.player_bar.volume.value()`, `w.player_bar.set_volume()`,
  `w.collection_page.search.text()`, `w.collection_page.table.rowCount()`
- Persistence: `w.store.settings`, `w.store.playlists`, `w.store.save()`
- MPRIS: `w.mpris.available`, `w.mpris.service`, `w.mpris.metadata()`

For Qt widgets, you can also trigger real widget behavior:
- `button.click()`
- `line_edit.setText("...")`
- `slider.setValue(...)`
- `QTest.keyClick(widget, Qt.Key.Key_Space)` / `QTest.mouseClick(...)` (from
  `PySide6.QtTest`) when you need input-path coverage.

## 5) Inspect D-Bus/MPRIS in the background

Start the app in the background (offscreen), then query it with `gdbus`.
This uses the real session bus; the service name is namespaced so it is safe.

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python /tmp/opencode/test_mpris_app.py > /tmp/opencode/app.log 2>&1 &
APP_PID=$!
sleep 4

DEST=org.mpris.MediaPlayer2.amusing
OBJ=/org/mpris/MediaPlayer2
PLAYER=org.mpris.MediaPlayer2.Player

# Discover names / interface.
gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus \
  --method org.freedesktop.DBus.ListNames | tr ',' '\n' | grep amusing
gdbus introspect --session --dest "$DEST" --object-path "$OBJ" | sed -n '1,120p'

# Read properties.
gdbus call --session --dest "$DEST" --object-path "$OBJ" \
  --method org.freedesktop.DBus.Properties.Get "$PLAYER" PlaybackStatus
gdbus call --session --dest "$DEST" --object-path "$OBJ" \
  --method org.freedesktop.DBus.Properties.Get "$PLAYER" Metadata

# Control playback.
gdbus call --session --dest "$DEST" --object-path "$OBJ" --method "$PLAYER".Play
gdbus call --session --dest "$DEST" --object-path "$OBJ" --method "$PLAYER".Next
gdbus call --session --dest "$DEST" --object-path "$OBJ" \
  --method org.freedesktop.DBus.Properties.Set "$PLAYER" Volume "<0.42>"

# Quit cleanly.
gdbus call --session --dest "$DEST" --object-path "$OBJ" \
  --method org.mpris.MediaPlayer2.Quit

kill $APP_PID 2>/dev/null || true
```

To watch signals:

```bash
timeout 8 dbus-monitor --session "type='signal',interface='org.freedesktop.DBus.Properties'" \
  > /tmp/opencode/props.log 2>&1 &
```

For a fully isolated D-Bus (no session bus side effects), run the app under a
private bus:

```bash
dbus-run-session -- bash -lc 'QT_QPA_PLATFORM=offscreen .venv/bin/python /tmp/opencode/test_mpris_app.py'
```

(Then inspect from a process inside that same `dbus-run-session` shell.)

## 6) Screenshots without showing UI

`QWidget.grab()` works with the offscreen backend:

```python
w.grab().save("/tmp/opencode/window.png")
w.player_bar.grab().save("/tmp/opencode/playerbar.png")
```

This is useful for visual regression checks when no display is available.

## 7) Cleanup / safety

- Use unique temp config dirs per test (`/tmp/opencode/<name>-cfg`) to avoid
  cross-test pollution.
- Kill background test processes after inspection (`pkill -f test_mpris_app.py`).
- Prefer `timeout` for smoke runs.
- Do not write into `~/.config/amusing` or delete user cache during automated
  tests.
- When debugging a failing test, print state and save a screenshot before exit.

## 8) GTK port notes (for the forking agent)

The same inspection strategy applies; only the "no visible window" backend and
event pumping change.

- Prefer running logic tests against non-UI/core code first (library scan,
  metadata, store, playback model) with normal `pytest`/scripts.
- For GTK UI tests without showing a window, common options are:
  - `xvfb-run -a python ...` (virtual X server; simple and widely available)
  - `GDK_BACKEND=x11 xvfb-run -a python ...` (force X11 backend)
  - a private D-Bus for MPRIS tests: `dbus-run-session -- xvfb-run -a python ...`
- If using GTK4 offscreen rendering, check availability on the target system
  (`GDK_BACKEND=offscreen` is not available everywhere); `xvfb-run` is the most
  portable fallback.
- Keep the same XDG isolation pattern (`XDG_CONFIG_HOME`/`XDG_CACHE_HOME` in
  temp dirs) so tests do not touch real config.
- For MPRIS, keep the same verification tools: `gdbus introspect/call`,
  `dbus-monitor --session`, and a private `dbus-run-session` when isolation is
  needed.

The main principle: run headless, isolate state, drive the app programmatically,
and inspect observable state (object properties + D-Bus + screenshots/logs)
instead of relying on a visible desktop session.

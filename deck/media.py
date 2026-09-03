"""What is playing, and the picture that goes with it.

Everything here is optional: without `nowplaying-cli` the panel simply drops the
card and becomes a grid of tiles. Nothing else in the product depends on it.
"""

import base64
import io
import os
import re
import shutil
import subprocess
import time

# The bundled copy comes first: a product cannot ask its users to install
# Homebrew before the media card works. It is not one file: recent macOS lets
# only Apple's own perl at MediaRemote, so the tool ships a perl script and a
# small dylib and finds them *relative to its own path* — copy the binary alone
# and it silently answers null for everything. The whole layout travels.
_BUNDLED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                        "assets", "nowplaying", "bin", "nowplaying-cli")
CLI = _BUNDLED
SEEK_STEP = 10

_state = {
    "title": "", "artist": "", "duration": 0, "live": False,
    "vol": 50,
    "cover_track": "", "cover_raw": b"", "cover_png": b"", "cover_rev": 0,
    # MediaRemote publishes the position once and lets it go stale, so it is
    # anchored to a clock here and carried forward from there.
    "pos_value": 0.0, "pos_at": 0.0,
}


_works = None


def available():
    """Being on disk and being executable is not the same as running: the
    bundled tool is arm64, so on an Intel Mac it is a perfectly good file that
    cannot start. Ask it once for real, and fall back to a copy the user may
    have installed themselves before giving up on the card."""
    global CLI, _works
    if _works is not None:
        return _works
    for candidate in (_BUNDLED, shutil.which("nowplaying-cli"),
                      "/opt/homebrew/bin/nowplaying-cli",
                      "/usr/local/bin/nowplaying-cli"):
        if not candidate or not os.access(candidate, os.X_OK):
            continue
        try:
            r = subprocess.run([candidate, "get", "title"],
                               capture_output=True, text=True, timeout=8)
        except Exception:
            continue
        if r.returncode == 0:
            CLI, _works = candidate, True
            return True
    _works = False
    return False


def _run(args, timeout=8):
    try:
        return subprocess.run([CLI] + args, capture_output=True, text=True,
                              timeout=timeout).stdout.strip()
    except Exception:
        return ""


def published():
    """Title and position exactly as the player last published them."""
    raw = _run(["get-raw"], timeout=12)
    t = re.search(r'Title" : "([^"]*)"', raw)
    e = re.search(r'ElapsedTime" : ([0-9.]+)', raw)
    return (t.group(1) if t else ""), (float(e.group(1)) if e else -1.0)


def transport(what):
    """Back and forward mean two different things depending on what is playing.
    In a music app or a playlist they are the previous and next track; on a lone
    video there is no next track, and what the glyphs mean on a video is a skip
    of ten seconds — YouTube's own J and L. So the track command goes first, and
    if neither the title nor the published position moved, this is a lone video
    and the press becomes a seek. The seek is aimed at the position the panel is
    showing, so screen and action agree; the seek itself makes the player publish
    a fresh position, which re-anchors the display exactly."""
    if what == "playpause":
        subprocess.Popen([CLI, "togglePlayPause"])
        return
    t0, e0 = published()
    _run(["next" if what == "next" else "previous"], timeout=6)
    time.sleep(1.2)
    t1, e1 = published()
    if t1 != t0 or abs(e1 - e0) > 1.5:
        _state["pos_value"], _state["pos_at"] = 0.0, 0.0
        sample_position()
        return
    target = max(0, position() + (SEEK_STEP if what == "next" else -SEEK_STEP))
    _run(["seek", str(int(target))], timeout=6)
    time.sleep(0.4)
    _state["pos_value"], _state["pos_at"] = 0.0, 0.0
    sample_position()


def volume():
    return _state["vol"]


def sample_volume():
    try:
        out = subprocess.run(
            ["osascript", "-e", "output volume of (get volume settings)"],
            capture_output=True, text=True, timeout=6).stdout.strip()
        _state["vol"] = max(0, min(100, int(out)))
    except Exception:
        pass


def sample_position():
    """`get elapsedTime` answers 0 — the named getter is broken for that key —
    and the value in the raw dictionary is a snapshot, identical across reads
    while a track plays. So: re-anchor whenever the published number moves."""
    raw = _run(["get-raw"], timeout=12)
    m = re.search(r'ElapsedTime" : ([0-9.]+)', raw)
    if not m:
        return
    value = float(m.group(1))
    if abs(value - _state["pos_value"]) > 1.5:
        _state["pos_value"], _state["pos_at"] = value, time.time()


def position():
    if not _state["pos_at"]:
        return 0
    running = time.time() - _state["pos_at"] if _state["live"] else 0
    out = _state["pos_value"] + running
    total = _state["duration"]
    return int(min(out, total) if total else out)


def sample():
    out = _run(["get", "title", "artist", "playbackRate", "duration"])
    lines = (out.split("\n") + [""] * 4)[:4]
    title, artist, rate, duration = (x.strip() for x in lines)
    if title in ("", "null"):
        # Clearing the words but keeping the picture left the last video's
        # cover hanging over an empty title and a 0:00 clock.
        _state.update(title="", artist="", duration=0, live=False,
                      cover_track="", cover_raw=b"", cover_png=b"",
                      pos_value=0.0, pos_at=0.0)
        return
    try:
        dur = max(0, int(float(duration)))
    except ValueError:
        dur = 0
    _state.update(title=title, artist=artist, duration=dur,
                  live=rate not in ("", "0", "0.0", "null"))
    if title != _state["cover_track"]:
        _state["cover_track"] = title
        raw = _run(["get", "artworkData"], timeout=12)
        try:
            _state["cover_raw"] = base64.b64decode(raw) if raw and raw != "null" else b""
        except Exception:
            _state["cover_raw"] = b""
        _state["cover_png"] = b""
        _state["cover_rev"] += 1
        _state["pos_value"], _state["pos_at"] = 0.0, 0.0
        sample_position()


def cover_png():
    """Floyd-Steinberg, and the picture keeps its own shape: cropping a 16:9
    video thumbnail to a square throws away half the frame, and video is the
    common case. Square album art just leaves the sides of the box empty."""
    if not _state["cover_raw"]:
        return b""
    if not _state["cover_png"]:
        try:
            from PIL import Image   # optional: no Pillow, no cover, still a panel
            im = Image.open(io.BytesIO(_state["cover_raw"])).convert("L")
            im.thumbnail((320, 180))
            buf = io.BytesIO()
            im.convert("1").convert("L").save(buf, "PNG")
            _state["cover_png"] = buf.getvalue()
        except Exception:
            _state["cover_png"] = b""
    return _state["cover_png"]


def snapshot():
    return {"title": _state["title"], "artist": _state["artist"],
            "playing": _state["live"], "elapsed": position(),
            "duration": _state["duration"], "vol": _state["vol"],
            "cover": _state["cover_rev"] if _state["cover_raw"] else 0}

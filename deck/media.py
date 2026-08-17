"""What is playing, and the picture that goes with it.

Everything here is optional: without `nowplaying-cli` the panel simply drops the
card and becomes a grid of tiles. Nothing else in the product depends on it.
"""

import base64
import io
import re
import shutil
import subprocess
import time

CLI = shutil.which("nowplaying-cli") or "/opt/homebrew/bin/nowplaying-cli"

_state = {
    "title": "", "artist": "", "duration": 0, "live": False,
    "vol": 50,
    "cover_track": "", "cover_raw": b"", "cover_png": b"", "cover_rev": 0,
    # MediaRemote publishes the position once and lets it go stale, so it is
    # anchored to a clock here and carried forward from there.
    "pos_value": 0.0, "pos_at": 0.0,
}


def available():
    return bool(shutil.which("nowplaying-cli")) or bool(
        subprocess.run(["test", "-x", CLI]).returncode == 0)


def _run(args, timeout=8):
    try:
        return subprocess.run([CLI] + args, capture_output=True, text=True,
                              timeout=timeout).stdout.strip()
    except Exception:
        return ""


def transport(what):
    subprocess.Popen([CLI, {"playpause": "togglePlayPause",
                            "next": "next", "prev": "previous"}[what]])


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
        _state.update(title="", artist="", duration=0, live=False)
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
            from PIL import Image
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

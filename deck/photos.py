"""The panel as a 1-bit photo frame.

The screen already knows how to show a dithered picture — that is what the media
card does with cover art — so a folder of photographs is the same trick at full
size. Floyd-Steinberg on a five-inch panel turns an ordinary snapshot into
something that looks made for the machine rather than shrunk onto it.

Nothing is copied or modified: the folder is read, one file at a time, and the
dithered result is held in memory only.
"""

import io
import os
import random
import time

SUFFIXES = (".jpg", ".jpeg", ".png", ".heic", ".gif", ".tif", ".tiff", ".webp")
MAX_FILES = 2000        # a photo library can be enormous; this is a frame
SIZE = (1280, 720)      # the M5's own panel; the page scales what it is given

_state = {"folder": "", "files": [], "listed": 0.0,
          "index": 0, "png": b"", "png_for": None}


def _list(folder):
    """Re-read the folder at most once a minute: someone dropping a photo in
    should see it soon, and a frame has no business hammering the disk."""
    folder = os.path.expanduser(folder or "")
    now = time.time()
    if folder == _state["folder"] and now - _state["listed"] < 60:
        return _state["files"]
    files = []
    try:
        for root, dirs, names in os.walk(folder):
            dirs[:] = [d for d in dirs if not d.startswith(".")][:50]
            for n in sorted(names):
                if n.lower().endswith(SUFFIXES) and not n.startswith("."):
                    files.append(os.path.join(root, n))
                    if len(files) >= MAX_FILES:
                        raise StopIteration
    except StopIteration:
        pass
    except OSError:
        files = []
    # A stable shuffle: the same folder gives the same order within a run, so
    # stepping back and forward lands on the same picture.
    random.Random(folder).shuffle(files)
    _state.update(folder=folder, files=files, listed=now)
    if _state["index"] >= len(files):
        _state["index"] = 0
    return files


def count(folder):
    return len(_list(folder))


def step(folder, delta):
    files = _list(folder)
    if not files:
        return 0
    _state["index"] = (_state["index"] + delta) % len(files)
    return _state["index"]


def index():
    return _state["index"]


def png(folder):
    """The current photo, dithered to one bit. Cached until the index moves."""
    files = _list(folder)
    if not files:
        return b""
    i = _state["index"] % len(files)
    path = files[i]
    if _state["png_for"] == path and _state["png"]:
        return _state["png"]
    try:
        from PIL import Image, ImageOps
    except ImportError:
        return b""                      # no Pillow, no frame; the panel lives on
    try:
        im = Image.open(path)
        im = ImageOps.exif_transpose(im).convert("L")
        im.thumbnail(SIZE, Image.LANCZOS)
        buf = io.BytesIO()
        im.convert("1").convert("L").save(buf, "PNG")
        _state["png"], _state["png_for"] = buf.getvalue(), path
    except Exception:
        # A single unreadable file must not stop the frame.
        _state["png"], _state["png_for"] = b"", path
    return _state["png"]


def name(folder):
    files = _list(folder)
    if not files:
        return ""
    return os.path.basename(files[_state["index"] % len(files)])

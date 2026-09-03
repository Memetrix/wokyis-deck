"""Where the deck's own settings live, and what a tile is.

The panel is data, not code: everything a user assembles in the builder ends up
in one JSON file, and the server only ever reads it. That is what makes the
builder possible at all — and what lets someone hand their panel to a friend by
sending a single file.
"""

import json
import os
import re
import secrets
import shutil

APP_NAME = "WokyisDeck"
HOME = os.path.expanduser("~")
SUPPORT = os.path.join(HOME, "Library", "Application Support", APP_NAME)
CONFIG_PATH = os.path.join(SUPPORT, "config.json")
USER_ICONS = os.path.join(SUPPORT, "icons")

HERE = os.path.dirname(os.path.abspath(__file__))
BUNDLED = os.path.abspath(os.path.join(HERE, "..", "assets"))
BUNDLED_ICONS = os.path.join(BUNDLED, "icons")
FONT_PATH = os.path.join(BUNDLED, "font", "chikarego2.ttf")
BUNDLED_SHORTCUTS = os.path.join(BUNDLED, "shortcuts")

PORT = 8730
# The panel is shown on a screen attached to this same Mac, so loopback is all
# it needs. Serving it to the network gave nothing and leaked the config —
# which holds shell lines and paths — to anyone on the Wi-Fi.
HOST = "127.0.0.1"

# Being on loopback is not enough: every browser on this Mac is 127.0.0.1, so
# any page a user visits could otherwise POST a new config and run its tiles.
# The token is minted per run and handed only to the pages this server serves.
TOKEN = secrets.token_urlsafe(24)

# A Bluetooth address is the one target that reaches a command line, so it is
# the one target with a shape.
BT_ADDR = re.compile(r"^[0-9A-Fa-f]{2}([-:][0-9A-Fa-f]{2}){5}$")

# Sampled off a retro Macintosh desktop: white ink, two greys, a hard shadow.
SKIN = {"ink": "#FFFFFF", "face": "#393737", "desk": "#2C2A2A", "shadow": "#1E1C1C"}

# An action is a verb the server knows how to perform. Anything not in here is
# refused, so a config file from a stranger cannot run arbitrary commands unless
# its author wrote them into `shell` — which the builder never does on its own.
ACTIONS = ("open", "shell", "page", "focus", "lock", "bluetooth", "screenshot",
           "playpause", "next", "prev", "volup", "voldown", "back", "builder",
           "photos")

# A first panel is offered rather than demanded: nobody should have to invent
# one before they can see what the thing does. Only entries whose target exists
# on this Mac survive, so the starter panel has no dead tiles.
SUGGESTED = [
    ("FINDER", "folder", "open", "/System/Library/CoreServices/Finder.app"),
    ("TERMINAL", "terminal", "open", "/System/Applications/Utilities/Terminal.app"),
    ("MUSIC", "music", "open", "/System/Applications/Music.app"),
    ("DOWNLOADS", "folder", "open", os.path.join(HOME, "Downloads")),
    ("PHOTOS", "photos", "photos", ""),
    ("SHOT", "shot", "screenshot", ""),
    ("QUIET", "dnd", "focus", ""),
    ("LOCK", "lock", "lock", ""),
    ("BUILD", "build", "builder", ""),
]

PHOTOS_DEFAULT = {"folder": os.path.join(HOME, "Pictures"), "seconds": 20}


def suggested():
    tiles = []
    for label, icon, action, target in SUGGESTED:
        if action == "open" and not os.path.exists(target):
            continue
        tile = {"label": label, "icon": icon, "action": action}
        if target:
            tile["target"] = target
        tiles.append(tile)
    return {"title": "DECK", "media": True, "photos": dict(PHOTOS_DEFAULT),
            "pages": {"main": tiles}}


DEFAULT_CONFIG = suggested()


def ensure():
    os.makedirs(USER_ICONS, exist_ok=True)
    if not os.path.exists(CONFIG_PATH):
        save(DEFAULT_CONFIG)
    return load()


def load():
    """Never raises and never returns a shape the rest of the code can trip on.
    A file that cannot be read is kept, not overwritten: it may be the only copy
    of a panel someone spent an evening on."""
    try:
        with open(CONFIG_PATH) as fh:
            cfg = json.load(fh)
    except OSError:
        return suggested()
    except ValueError:
        broken = CONFIG_PATH + ".broken"
        try:
            shutil.copy(CONFIG_PATH, broken)
        except OSError:
            pass
        return suggested()
    if not isinstance(cfg, dict):
        return suggested()
    cfg.setdefault("title", "DECK")
    cfg.setdefault("media", True)
    cfg.setdefault("pages", {})
    if not isinstance(cfg["pages"], dict):
        cfg["pages"] = {}
    cfg["pages"].setdefault("main", [])
    if not isinstance(cfg["pages"]["main"], list):
        cfg["pages"]["main"] = []
    photos = cfg.get("photos")
    cfg["photos"] = dict(PHOTOS_DEFAULT) if not isinstance(photos, dict) else {
        "folder": str(photos.get("folder") or PHOTOS_DEFAULT["folder"]),
        "seconds": max(5, min(600, int(photos.get("seconds") or 20)))}
    return cfg


def save(cfg):
    os.makedirs(SUPPORT, exist_ok=True)
    # Written beside the real file and moved into place, so a crash mid-write
    # cannot leave someone with a panel that no longer parses.
    tmp = CONFIG_PATH + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(cfg, fh, indent=2, ensure_ascii=False)
    shutil.move(tmp, CONFIG_PATH)


def icon_path(name):
    """User icons win: the point of the converter is to replace what we ship.

    The name arrives from a URL, so it is a file name and nothing else: a
    separator or a `..` in it would otherwise read any .png on the disk."""
    if not name or "/" in name or "\\" in name or "\x00" in name or name.startswith("."):
        return None
    for folder in (USER_ICONS, BUNDLED_ICONS):
        p = os.path.realpath(os.path.join(folder, name + ".png"))
        if p.startswith(os.path.realpath(folder) + os.sep) and os.path.exists(p):
            return p
    return None


def bundled_icon(name):
    """True when the deck already ships an icon under this name. Those were
    drawn for this panel, so they beat anything converted on the spot — and
    writing over one would quietly change every tile already using it."""
    if not name or "/" in name or "\\" in name:
        return False
    return os.path.exists(os.path.join(BUNDLED_ICONS, name + ".png"))


def free_icon_name(base):
    """A name for a freshly converted icon that cannot shadow a bundled one."""
    if not bundled_icon(base):
        return base
    for i in range(1, 100):
        if not bundled_icon(f"{base}-{i}"):
            return f"{base}-{i}"
    return base + "-x"


def icon_names():
    seen = {}
    for folder in (BUNDLED_ICONS, USER_ICONS):
        if not os.path.isdir(folder):
            continue
        for f in sorted(os.listdir(folder)):
            if f.endswith(".png"):
                seen[f[:-4]] = os.path.join(folder, f)
    return sorted(seen)

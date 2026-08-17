"""Where the deck's own settings live, and what a tile is.

The panel is data, not code: everything a user assembles in the builder ends up
in one JSON file, and the server only ever reads it. That is what makes the
builder possible at all — and what lets someone hand their panel to a friend by
sending a single file.
"""

import json
import os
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

PORT = 8730

# Sampled off a retro Macintosh desktop: white ink, two greys, a hard shadow.
SKIN = {"ink": "#FFFFFF", "face": "#393737", "desk": "#2C2A2A", "shadow": "#1E1C1C"}

# An action is a verb the server knows how to perform. Anything not in here is
# refused, so a config file from a stranger cannot run arbitrary commands unless
# its author wrote them into `shell` — which the builder never does on its own.
ACTIONS = ("open", "shell", "page", "focus", "lock", "bluetooth", "screenshot",
           "playpause", "next", "prev", "volup", "voldown", "back")

DEFAULT_CONFIG = {
    "title": "DECK",
    "media": True,
    "pages": {
        "main": [
            {"label": "TERMINAL", "icon": "terminal", "action": "open",
             "target": "/System/Applications/Utilities/Terminal.app"},
            {"label": "FINDER", "icon": "folder", "action": "open",
             "target": "/System/Library/CoreServices/Finder.app"},
            {"label": "SHOT", "icon": "shot", "action": "screenshot"},
            {"label": "QUIET", "icon": "dnd", "action": "focus"},
            {"label": "LOCK", "icon": "lock", "action": "lock"},
            {"label": "BUILD", "icon": "build", "action": "page", "target": "build"},
        ],
    },
}


def ensure():
    os.makedirs(USER_ICONS, exist_ok=True)
    if not os.path.exists(CONFIG_PATH):
        save(DEFAULT_CONFIG)
    return load()


def load():
    try:
        with open(CONFIG_PATH) as fh:
            cfg = json.load(fh)
    except (OSError, ValueError):
        return dict(DEFAULT_CONFIG)
    cfg.setdefault("title", "DECK")
    cfg.setdefault("media", True)
    cfg.setdefault("pages", {})
    cfg["pages"].setdefault("main", [])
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
    """User icons win: the point of the converter is to replace what we ship."""
    for folder in (USER_ICONS, BUNDLED_ICONS):
        p = os.path.join(folder, name + ".png")
        if os.path.exists(p):
            return p
    return None


def icon_names():
    seen = {}
    for folder in (BUNDLED_ICONS, USER_ICONS):
        if not os.path.isdir(folder):
            continue
        for f in sorted(os.listdir(folder)):
            if f.endswith(".png"):
                seen[f[:-4]] = os.path.join(folder, f)
    return sorted(seen)

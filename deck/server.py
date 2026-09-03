"""The deck server: draws the panel and performs what its tiles ask for.

One rule sits above the rest — **the page never sends a command, only the name
of a tile.** The server looks that tile up in the config and performs the verb
written there, so a page cannot ask for anything its owner did not put on the
panel. Everything that acts is refused unless the request came from this
machine; the panel itself is readable from the network, because that is how the
little screen gets it.
"""

import html
import json
import os
import secrets
import shutil
import socket
import socketserver
import subprocess
import threading
import time
import urllib.parse
import zlib
from http.server import BaseHTTPRequestHandler

from . import builder, config, media, onebit, photos, templates


def sh(cmd, timeout=8):
    """Never raise: a dead panel is worse than a dead button."""
    try:
        return subprocess.run(cmd, shell=True, capture_output=True,
                              text=True, timeout=timeout).stdout.strip()
    except Exception:
        return ""


# ── the verbs ────────────────────────────────────────────────────────────────

# Control Center takes its time writing the preference out — about ten seconds
# on a quiet Mac — so a tile that only read it would sit wrong long enough for
# someone to press it again. When the deck is the one that toggled, it shows
# what it asked for until the system agrees or the grace period runs out.
_focus_hint = {"want": None, "until": 0.0}


def focus_state():
    """macOS publishes no Focus API, but Control Center reveals its own menu-bar
    item exactly while a Focus is on, and that reveal is a preference."""
    real = sh('defaults read com.apple.controlcenter '
              '"NSStatusItem VisibleCC FocusModes"') == "1"
    want = _focus_hint["want"]
    if want is None:
        return real
    if real == want or time.time() > _focus_hint["until"]:
        _focus_hint["want"] = None
        return real
    return want


# The two things a Mac will not let a script do without an explicit grant, and
# the exact words it uses to refuse. A tile that needs one of these has to say
# so: the alternative is a button that looks pressed and does nothing.
DENIALS = (
    ("assistive access", "Allow Accessibility in Settings > Privacy"),
    ("-1719", "Allow Accessibility in Settings > Privacy"),
    ("Not authorized to send Apple events", "Allow Automation in Settings > Privacy"),
    ("-1743", "Allow Automation in Settings > Privacy"),
)


def system_events(body, timeout=10):
    """Runs one System Events line. Returns "" when it worked, or a short note
    naming the permission that is missing."""
    try:
        out = subprocess.run(
            ["osascript", "-e", f'tell application "System Events" to {body}'],
            capture_output=True, text=True, timeout=timeout)
    except Exception as err:
        return f"Could not run that: {type(err).__name__}"
    if out.returncode == 0:
        return ""
    err = (out.stderr or "").strip()
    for needle, note in DENIALS:
        if needle in err:
            return note
    return err.splitlines()[-1][:90] if err else "That did not work"


# ── Focus ────────────────────────────────────────────────────────────────────
# Turning a Focus on is the one thing here with no command-line entry point at
# all, so it goes through Shortcuts. Rather than ask people to build two
# shortcuts by hand before the tile does anything, the deck ships them and
# offers to install them the first time the tile is pressed.
SHORTCUT_PAIRS = (("Deck Focus On", "Deck Focus Off"),
                  ("Focus On", "Focus Off"))


def focus_shortcuts():
    """The first installed pair, or None. Cached: `shortcuts list` is slow and
    this is consulted on every press."""
    try:
        have = set(subprocess.run(["shortcuts", "list"], capture_output=True,
                                  text=True, timeout=15).stdout.splitlines())
    except Exception:
        return None
    for pair in SHORTCUT_PAIRS:
        if pair[0] in have and pair[1] in have:
            return pair
    return None


def offer_focus_shortcuts():
    """Hands the two signed shortcuts to the Shortcuts app, which asks the user
    to add them. Nothing is installed behind anyone's back."""
    folder = config.BUNDLED_SHORTCUTS
    files = [os.path.join(folder, n + ".shortcut")
             for n in SHORTCUT_PAIRS[0]]
    if not all(os.path.exists(f) for f in files):
        return "Add two shortcuts named Focus On and Focus Off"
    subprocess.Popen(["open"] + files)
    _cache.pop("shortcuts", None)
    return "Add the two shortcuts, then press again"


def bluetooth_connected(addr):
    """Never through a shell: this string comes from a config file, and the
    check runs on every poll of the panel, with no click involved."""
    if not (addr and config.BT_ADDR.match(addr) and shutil.which("blueutil")):
        return False
    try:
        out = subprocess.run(["blueutil", "--is-connected", addr],
                             capture_output=True, text=True, timeout=6).stdout
    except Exception:
        return ""
    return out.strip() == "1"


def perform(tile):
    """Returns "" when the action happened, or one short line for the panel to
    show when it could not. A button that reports nothing is a button people
    press twice."""
    action, target = tile.get("action"), tile.get("target") or ""
    if action == "open" and target:
        path = os.path.expanduser(target)
        if not os.path.exists(path):
            return "That is no longer on this Mac"
        subprocess.Popen(["open", path])
    elif action == "shell" and target:
        subprocess.Popen(target, shell=True)
    elif action == "screenshot":
        # Sending the system shortcut keeps the capture the OS's own — saved
        # where the user set it, in the format they chose — so this process
        # needs no screen-recording grant. It does need to send the keys.
        return system_events("key code 21 using "
                             "{command down, shift down, control down}")
    elif action == "lock":
        # Sleeping the display is not locking: on a Mac that does not ask for a
        # password straight away it just goes dark. The keychain shortcut goes
        # to the login window, and sleeping is only the fallback.
        note = system_events('keystroke "q" using {command down, control down}')
        if note:
            subprocess.Popen(["pmset", "displaysleepnow"])
            return note + " to lock; screen slept instead"
    elif action == "focus":
        pair = _cached("shortcuts", focus_shortcuts, ttl=30)
        if not pair:
            return offer_focus_shortcuts()
        on, off = pair
        want = not focus_state()
        subprocess.Popen(["shortcuts", "run", on if want else off])
        _focus_hint.update(want=want, until=time.time() + 20)
        _cache.pop("focus", None)
    elif action == "bluetooth" and config.BT_ADDR.match(target or ""):
        if not shutil.which("blueutil"):
            return "Install blueutil: brew install blueutil"
        subprocess.Popen(["blueutil", "--connect", target])
    elif action == "builder":
        subprocess.Popen(["open", f"http://localhost:{config.PORT}/build"])
    elif action in ("playpause", "next", "prev"):
        # Deciding between "next track" and "skip 10 s" means asking the player
        # twice with a pause in between — three seconds the button must not
        # spend holding the request open, or people press it again.
        threading.Thread(target=media.transport, args=(action,),
                         daemon=True).start()
    elif action in ("volup", "voldown"):
        # Ten cells on the meter, so ten steps: a step of six left every third
        # press with nothing to show for it.
        vol = max(0, min(100, media.volume() + (10 if action == "volup" else -10)))
        sh(f"osascript -e 'set volume output volume {vol}'")
        media.sample_volume()
    return ""


def tile_states(cfg):
    """Only the tiles that mirror something true of the machine cost a check."""
    out = {}
    for page, tiles in cfg["pages"].items():
        for i, t in enumerate(tiles):
            if t.get("action") == "focus":
                out[f"{page}:{i}"] = _cached("focus", focus_state)
            elif t.get("action") == "bluetooth":
                out[f"{page}:{i}"] = _cached(
                    "bt" + (t.get("target") or ""),
                    lambda t=t: bluetooth_connected(t.get("target")))
    return out


_cache = {}


def _cached(key, fn, ttl=4):
    now = time.time()
    hit = _cache.get(key)
    if hit and now - hit[0] < ttl:
        return hit[1]
    val = fn()
    _cache[key] = (now, val)
    return val


def config_rev(cfg):
    """Changes whenever the panel does, so an open page reloads itself once."""
    return zlib.crc32(json.dumps(cfg, sort_keys=True).encode()) & 0xFFFFFFFF


# ── HTTP ─────────────────────────────────────────────────────────────────────

class Handler(BaseHTTPRequestHandler):
    # A client that opens a socket and says nothing would otherwise park a
    # handler on a blocking read with no deadline.
    timeout = 20
    server_version = "WokyisDeck"

    def log_message(self, *a):
        pass

    def _send(self, body, ctype="text/html; charset=utf-8", code=200):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except BrokenPipeError:
            pass

    def _json(self, obj, code=200):
        self._send(json.dumps(obj).encode(), "application/json", code)

    def _allowed(self, q=None):
        """Being on loopback proves nothing: every browser on this Mac is
        127.0.0.1, so a page the user happens to visit could otherwise post a
        new panel and run its tiles. Two gates instead: a secret this server
        only ever hands to its own pages, and a refusal of anything a foreign
        site initiated."""
        if self.client_address[0] not in ("127.0.0.1", "::1"):
            self._send(b"local only", "text/plain", 403)
            return False
        site = self.headers.get("Sec-Fetch-Site")
        if site not in (None, "same-origin", "none"):
            self._send(b"cross-site", "text/plain", 403)
            return False
        origin = self.headers.get("Origin")
        if origin and urllib.parse.urlparse(origin).hostname not in (
                "localhost", "127.0.0.1", "::1"):
            self._send(b"cross-site", "text/plain", 403)
            return False
        token = (self.headers.get("X-Deck-Token")
                 or ((q or {}).get("t") or [""])[0])
        if not secrets.compare_digest(token, config.TOKEN):
            self._send(b"bad token", "text/plain", 403)
            return False
        return True

    def _file(self, path, ctype):
        try:
            with open(path, "rb") as fh:
                self._send(fh.read(), ctype)
        except OSError:
            self._send(b"not found", "text/plain", 404)

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        path, q = url.path, urllib.parse.parse_qs(url.query)
        cfg = config.load()

        if path == "/":
            card = templates.media_card() if cfg.get("media") and media.available() else ""
            frame = photos.count(cfg["photos"]["folder"])
            pages = "".join(
                f'<div class="grid{" on" if name == "main" else ""}" '
                f'id="p-{html.escape(name)}">'
                f'{builder.page_tiles(cfg, name)}</div>'
                for name in cfg["pages"])
            if frame:
                pages += templates.photo_page()
            self._send(templates.deck_page(cfg.get("title", "DECK"), pages, card,
                                           list(cfg["pages"]),
                                           config.TOKEN,
                                           cfg["photos"]["seconds"]).encode())
        elif path == "/state":
            _watching[0] = time.time()
            st = {"rev": config_rev(cfg), "on": tile_states(cfg),
                  "photo": {"n": photos.count(cfg["photos"]["folder"]),
                            "i": photos.index(),
                            "name": photos.name(cfg["photos"]["folder"])}}
            if cfg.get("media") and media.available():
                st["media"] = media.snapshot()
            self._json(st)
        elif path == "/act":
            if not self._allowed(q):
                return
            name = (q.get("tile") or [""])[0]
            do = (q.get("do") or [""])[0]
            note = ""
            if do in ("photonext", "photoprev"):
                photos.step(cfg["photos"]["folder"], 1 if do == "photonext" else -1)
            elif do in ("playpause", "next", "prev", "volup", "voldown"):
                note = perform({"action": do})
            elif ":" in name:
                page, _, idx = name.partition(":")
                tiles = cfg["pages"].get(page) or []
                if idx.isdigit() and int(idx) < len(tiles):
                    try:
                        note = perform(tiles[int(idx)])
                    except Exception as err:
                        note = f"{type(err).__name__}: {err}"[:90]
                else:
                    return self._send(b"no such tile", "text/plain", 404)
            else:
                return self._send(b"no such action", "text/plain", 404)
            self._json({"ok": not note, "note": note or ""})
        elif path.startswith("/icon/") and path.endswith(".png"):
            name = urllib.parse.unquote(path[6:-4])
            p = config.icon_path(name)
            self._file(p, "image/png") if p else self._send(b"", "image/png", 404)
        elif path == "/font.ttf":
            self._file(config.FONT_PATH, "font/ttf")
        elif path == "/photo.png":
            img = photos.png(cfg["photos"]["folder"])
            self._send(img, "image/png") if img else self._send(
                b"", "image/png", 404)
        elif path == "/cover.png":
            png = media.cover_png()
            self._send(png, "image/png") if png else self._send(b"", "image/png", 404)
        elif path == "/manifest.webmanifest":
            self._json({"name": cfg.get("title", "Deck"),
                        "short_name": cfg.get("title", "Deck"),
                        "start_url": "/", "scope": "/",
                        "display": "fullscreen",
                        "display_override": ["fullscreen", "standalone"],
                        "orientation": "any",
                        "background_color": config.SKIN["desk"],
                        "theme_color": config.SKIN["desk"]})
        elif path == "/build":
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                self._send(b"local only", "text/plain", 403)
                return
            self._send(builder.builder_page(cfg, config.TOKEN).encode())
        elif path in ("/api/config", "/api/icons", "/api/symbols"):
            # These answer a script, not a navigation, so they take the token
            # like every other one. The config in particular holds paths and
            # any shell line a tile carries.
            if not self._allowed(q):
                return
            if path == "/api/config":
                return self._json(cfg)
            if path == "/api/icons":
                return self._json({"icons": config.icon_names()})
            # macOS ships eight thousand monochrome glyphs; they make far
            # better panel icons than an app's own artwork, so the builder
            # searches them by name.
            q = (q.get("q") or [""])[0].strip().lower()
            names = _cached("symbols", onebit.symbol_names, ttl=3600)
            hits = [n for n in names if q in n][:80] if q else names[:80]
            self._json({"symbols": hits, "total": len(names)})
        else:
            self._send(b"not found", "text/plain", 404)

    def do_POST(self):
        url = urllib.parse.urlparse(self.path)
        if not self._allowed(urllib.parse.parse_qs(url.query)):
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self._json({"ok": False, "error": "bad length"}, 400)
        if length < 0 or length > 1 << 20:
            return self._json({"ok": False, "error": "bad length"}, 413)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, RecursionError):
            return self._json({"ok": False, "error": "bad json"}, 400)
        if not isinstance(body, dict):
            return self._json({"ok": False, "error": "expected an object"}, 400)

        # Every failure answers; a dropped connection leaves the builder
        # waiting on a promise that never settles, with nothing on screen.
        try:
            if url.path == "/api/config":
                dropped = []
                config.save(builder.clean(body, dropped))
                self._json({"ok": True, "dropped": dropped})
            elif url.path == "/api/choose":
                # A browser hands a page the dragged file's path only in Safari;
                # Chrome and Firefox deliberately hide it, so a drop does nothing
                # at all there. Asking macOS for its own picker works everywhere.
                kind = "folder" if body.get("kind") == "folder" else "file"
                script = ('choose folder with prompt "Pick a folder"'
                          if kind == "folder" else
                          'choose file with prompt "Pick an app or a file" '
                          'default location (path to applications folder) '
                          'without invisibles')
                out = subprocess.run(
                    ["osascript", "-e", f"POSIX path of ({script})"],
                    capture_output=True, text=True, timeout=180)
                picked = out.stdout.strip()
                if not picked:
                    self._json({"ok": False, "error": "cancelled"})
                else:
                    self._json({"ok": True, "tile": builder.tile_from_path(
                        picked, str(body.get("page") or "main"),
                        "dither" if body.get("mode") == "dither" else "auto")})
            elif url.path == "/api/symbol":
                name = str(body.get("name") or "")
                mode = "dither" if body.get("mode") == "dither" else "auto"
                as_ = config.free_icon_name(
                    builder.slug(str(body.get("as") or "") or name))
                onebit.convert(name, config.USER_ICONS, as_, symbol=True,
                               mode=mode)
                self._json({"ok": True, "icon": as_})
            elif url.path == "/api/add":
                dropped = body.get("path")
                if not isinstance(dropped, str):
                    raise ValueError("path must be a string")
                self._json({"ok": True, "tile": builder.tile_from_path(
                    dropped, str(body.get("page") or "main"),
                    "dither" if body.get("mode") == "dither" else "auto")})
            else:
                self._json({"ok": False, "error": "not found"}, 404)
        except ValueError as err:
            self._json({"ok": False, "error": str(err)}, 400)
        except Exception as err:
            self._json({"ok": False, "error": f"{type(err).__name__}: {err}"}, 500)


class Server(socketserver.ThreadingTCPServer):
    """A thread per connection. With one, a browser holding an idle keep-alive
    socket blocks every other request behind it — the panel goes dead while the
    process still looks healthy."""

    allow_reuse_address = True
    daemon_threads = True


# Asking the media system what is playing costs a process launch every two
# seconds. With nothing watching the panel there is nobody to show it to, so
# the loop idles instead — it matters on a laptop, and this is meant to be left
# running at login.
_watching = [0.0]
IDLE_AFTER = 60


def sampler():
    tick = 0
    while True:
        try:
            if time.time() - _watching[0] > IDLE_AFTER:
                time.sleep(2)
                continue
            if media.available():
                media.sample()
                media.sample_position()
                if tick % 3 == 0:
                    media.sample_volume()
        except Exception:
            pass
        tick += 1
        time.sleep(2)


def main():
    config.ensure()
    # Someone already serving the panel is not an error worth a crash loop:
    # launchd would restart this every few seconds forever.
    probe = socket.socket()
    try:
        probe.settimeout(1)
        if probe.connect_ex((config.HOST, config.PORT)) == 0:
            print(f"deck already running on {config.HOST}:{config.PORT}")
            return
    finally:
        probe.close()
    threading.Thread(target=sampler, daemon=True).start()
    with Server((config.HOST, config.PORT), Handler) as httpd:
        print(f"deck on http://localhost:{config.PORT}  "
              f"builder on http://localhost:{config.PORT}/build")
        httpd.serve_forever()

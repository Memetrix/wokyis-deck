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

from . import builder, config, media, photos, templates


def sh(cmd, timeout=8):
    """Never raise: a dead panel is worse than a dead button."""
    try:
        return subprocess.run(cmd, shell=True, capture_output=True,
                              text=True, timeout=timeout).stdout.strip()
    except Exception:
        return ""


# ── the verbs ────────────────────────────────────────────────────────────────

def focus_state():
    """macOS publishes no Focus API, but Control Center reveals its own menu-bar
    item exactly while a Focus is on, and that reveal is a preference."""
    return sh('defaults read com.apple.controlcenter '
              '"NSStatusItem VisibleCC FocusModes"') == "1"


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
    action, target = tile.get("action"), tile.get("target") or ""
    if action == "open" and target:
        subprocess.Popen(["open", os.path.expanduser(target)])
    elif action == "shell" and target:
        subprocess.Popen(target, shell=True)
    elif action == "screenshot":
        # Sending the system shortcut keeps the capture the OS's own, so this
        # process needs no screen-recording grant of its own.
        subprocess.Popen(["osascript", "-e",
                          'tell application "System Events" to key code 21 '
                          'using {command down, shift down, control down}'])
    elif action == "lock":
        subprocess.Popen(["pmset", "displaysleepnow"])
    elif action == "focus":
        subprocess.Popen(["shortcuts", "run",
                          "Focus " + ("Off" if focus_state() else "On")])
    elif action == "bluetooth" and config.BT_ADDR.match(target or ""):
        if shutil.which("blueutil"):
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
            if do in ("photonext", "photoprev"):
                photos.step(cfg["photos"]["folder"], 1 if do == "photonext" else -1)
            elif do in ("playpause", "next", "prev", "volup", "voldown"):
                perform({"action": do})
            elif ":" in name:
                page, _, idx = name.partition(":")
                tiles = cfg["pages"].get(page) or []
                if idx.isdigit() and int(idx) < len(tiles):
                    perform(tiles[int(idx)])
                else:
                    return self._send(b"no such tile", "text/plain", 404)
            else:
                return self._send(b"no such action", "text/plain", 404)
            self._send(b"ok", "text/plain")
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
        elif path == "/api/config":
            self._json(cfg)
        elif path == "/api/icons":
            self._json({"icons": config.icon_names()})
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
                config.save(builder.clean(body))
                self._json({"ok": True})
            elif url.path == "/api/add":
                path = body.get("path")
                if not isinstance(path, str):
                    raise ValueError("path must be a string")
                self._json({"ok": True, "tile": builder.tile_from_path(
                    path, str(body.get("page") or "main"))})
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


def sampler():
    tick = 0
    while True:
        try:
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

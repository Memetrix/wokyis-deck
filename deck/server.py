"""The deck server: draws the panel and performs what its tiles ask for.

One rule sits above the rest — **the page never sends a command, only the name
of a tile.** The server looks that tile up in the config and performs the verb
written there, so a page cannot ask for anything its owner did not put on the
panel. Everything that acts is refused unless the request came from this
machine; the panel itself is readable from the network, because that is how the
little screen gets it.
"""

import json
import os
import shutil
import socketserver
import subprocess
import threading
import time
import urllib.parse
import zlib
from http.server import BaseHTTPRequestHandler

from . import builder, config, media, templates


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
    if not (addr and shutil.which("blueutil")):
        return False
    return sh(f"blueutil --is-connected {addr}", timeout=6) == "1"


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
    elif action == "bluetooth" and target and shutil.which("blueutil"):
        subprocess.Popen(["blueutil", "--connect", target])
    elif action in ("playpause", "next", "prev"):
        media.transport(action)
    elif action in ("volup", "voldown"):
        vol = max(0, min(100, media.volume() + (6 if action == "volup" else -6)))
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

    def _local(self):
        """Anything that acts, or that edits the panel, is local-only. The panel
        is served to the network so the small screen can show it; nothing that
        changes this machine follows it out there."""
        if self.client_address[0] in ("127.0.0.1", "::1"):
            return True
        self._send(b"local only", "text/plain", 403)
        return False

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
            pages = "".join(
                f'<div class="grid{" on" if name == "main" else ""}" id="p-{name}">'
                f'{builder.page_tiles(cfg, name)}</div>'
                for name in cfg["pages"])
            self._send(templates.deck_page(cfg.get("title", "DECK"), pages, card,
                                           list(cfg["pages"])).encode())
        elif path == "/state":
            st = {"rev": config_rev(cfg), "on": tile_states(cfg)}
            if cfg.get("media") and media.available():
                st["media"] = media.snapshot()
            self._json(st)
        elif path == "/act":
            if not self._local():
                return
            name = (q.get("tile") or [""])[0]
            do = (q.get("do") or [""])[0]
            if do in ("playpause", "next", "prev", "volup", "voldown"):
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
            if not self._local():
                return
            self._send(builder.builder_page(cfg).encode())
        elif path == "/api/config":
            self._json(cfg)
        elif path == "/api/icons":
            self._json({"icons": config.icon_names()})
        else:
            self._send(b"not found", "text/plain", 404)

    def do_POST(self):
        if not self._local():
            return
        url = urllib.parse.urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        if length > 1 << 20:
            return self._json({"ok": False, "error": "too large"}, 413)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            return self._json({"ok": False, "error": "bad json"}, 400)

        if url.path == "/api/config":
            try:
                config.save(builder.clean(body))
            except ValueError as err:
                return self._json({"ok": False, "error": str(err)}, 400)
            self._json({"ok": True})
        elif url.path == "/api/add":
            try:
                self._json({"ok": True, "tile": builder.tile_from_path(
                    body.get("path") or "", body.get("page") or "main")})
            except ValueError as err:
                self._json({"ok": False, "error": str(err)}, 400)
        else:
            self._json({"ok": False, "error": "not found"}, 404)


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
                if tick % 5 == 0:
                    media.sample_position()
                if tick % 3 == 0:
                    media.sample_volume()
        except Exception:
            pass
        tick += 1
        time.sleep(2)


def main():
    config.ensure()
    threading.Thread(target=sampler, daemon=True).start()
    with Server(("0.0.0.0", config.PORT), Handler) as httpd:
        print(f"deck on http://localhost:{config.PORT}  "
              f"builder on http://localhost:{config.PORT}/build")
        httpd.serve_forever()

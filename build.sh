#!/bin/bash
# Build Deck.app — a double-clickable wrapper around the server.
#
# The bundle is deliberately thin: it carries the Python package and starts it.
# There is no compilation step and no vendored interpreter, because macOS ships
# a Python that can run this and a fat bundle would only make the thing harder
# to audit before someone puts it on their own machine.
set -eu

HERE="$(cd "$(dirname "$0")" && pwd)"
APP="${1:-$HERE/dist/Deck.app}"
NAME="$(basename "$APP" .app)"

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

cp -R "$HERE/deck"   "$APP/Contents/Resources/"
cp -R "$HERE/assets" "$APP/Contents/Resources/"
find "$APP/Contents/Resources" -name '__pycache__' -type d -exec rm -rf {} + 2>/dev/null || true
# A zip downloaded from the internet leaves everything inside it quarantined,
# and macOS refuses to run a quarantined binary or load a quarantined dylib.
# The bundled media tool is both, so the whole tree is cleared.
xattr -r -d com.apple.quarantine "$APP/Contents/Resources/assets/nowplaying" 2>/dev/null || true
# Until the app is signed and notarised this is the workaround; a signed build
# would not need it. If macOS still refuses the tool, run the line above once
# by hand from Terminal.
chmod +x "$APP/Contents/Resources/assets/nowplaying/bin/nowplaying-cli"

cat > "$APP/Contents/MacOS/$NAME" <<'LAUNCHER'
#!/bin/bash
# Serve the panel, then show it. Quitting the app stops the server with it.
set -eu
RES="$(cd "$(dirname "$0")/../Resources" && pwd)"
export PYTHONPATH="$RES"
PORT=8730

# Already running (a login agent, say)? Just bring the panel up.
if /usr/bin/curl -sf -m 2 -o /dev/null "http://localhost:$PORT/state"; then
  /usr/bin/open "http://localhost:$PORT/"
  exit 0
fi

LOG="$HOME/Library/Logs/WokyisDeck.log"
/usr/bin/python3 -m deck >"$LOG" 2>&1 &
SERVER=$!
trap 'kill $SERVER 2>/dev/null || true' EXIT
for _ in $(seq 1 40); do
  /usr/bin/curl -sf -m 1 -o /dev/null "http://localhost:$PORT/state" && break
  sleep 0.25
done

# Failing silently and opening a browser on a dead address is the worst way to
# tell someone something went wrong, so say it in the one place they will see.
if ! /usr/bin/curl -sf -m 1 -o /dev/null "http://localhost:$PORT/state"; then
  WHY="$(/usr/bin/tail -n 3 "$LOG" 2>/dev/null | /usr/bin/tr '\n' ' ')"
  /usr/bin/osascript -e "display alert \"Deck could not start\" message \"$WHY

The full log is at ~/Library/Logs/WokyisDeck.log\" as critical" >/dev/null 2>&1
  exit 1
fi
/usr/bin/open "http://localhost:$PORT/"
wait $SERVER
LAUNCHER
chmod +x "$APP/Contents/MacOS/$NAME"

cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>$NAME</string>
  <key>CFBundleDisplayName</key><string>$NAME</string>
  <key>CFBundleIdentifier</key><string>com.wokyis.deck</string>
  <key>CFBundleVersion</key><string>1.0</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>$NAME</string>
  <key>CFBundleIconFile</key><string>appicon</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST

# An icon: the panel's own window, drawn with the same shapes the CSS draws —
# dark face, white border, hatched title bar, a grid of keys. The tile artwork
# could not be used directly: it is white ink on transparency, which is right
# on the panel and invisible in Finder.
if /usr/bin/python3 -c 'import PIL' 2>/dev/null; then
  ICONSET="$(mktemp -d)/appicon.iconset"
  mkdir -p "$ICONSET"
  ICONSET="$ICONSET" /usr/bin/python3 - <<'PYICON'
import os
from PIL import Image, ImageDraw

# The panel's own palette, and its shape: a window bar over a grid of keys.
# The tile is solid and the art is solid white, because an outlined mark turns
# to mush at 16 px and a white outline disappears on a white background.
DESK, INK = (44, 42, 42, 255), (255, 255, 255, 255)


def render(px):
    s = px / 512.0
    def u(v, lo=1):
        return max(lo, round(v * s))
    im = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pad = u(38)
    d.rounded_rectangle([pad, pad, px - pad - 1, px - pad - 1],
                        radius=u(112), fill=DESK)

    # Three columns are right everywhere except the smallest slot, where the
    # keys would land on one or two pixels each and read as noise.
    cols, rows = (3, 2) if px > 32 else (2, 2)
    m = u(104)
    left, right = m, px - m - 1
    bar_h = u(46, 2)
    d.rectangle([left, m, right, m + bar_h - 1], fill=INK)

    top, bottom = m + bar_h + u(44, 3), px - m - 1
    gap = u(30, 2)
    w = (right - left - gap * (cols - 1)) / cols
    h = (bottom - top - gap * (rows - 1)) / rows
    r = u(14)
    for row in range(rows):
        for col in range(cols):
            x, y = left + col * (w + gap), top + row * (h + gap)
            d.rounded_rectangle([round(x), round(y),
                                 round(x + w) - 1, round(y + h) - 1],
                                radius=r, fill=INK)
    return im


out = os.environ["ICONSET"]
for size in (16, 32, 128, 256, 512):
    render(size).save(os.path.join(out, f"icon_{size}x{size}.png"))
    render(size * 2).save(os.path.join(out, f"icon_{size}x{size}@2x.png"))
PYICON
  iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/appicon.icns" 2>/dev/null \
    || echo "note: iconutil failed; the app will use the generic icon"
else
  echo "note: Pillow is missing, so the app gets the generic icon"
fi

echo "built $APP"

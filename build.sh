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

# An icon, built from the panel's own artwork with the tool that ships with it.
ICON_SRC="$HERE/assets/icons/build.png"
if [ -f "$ICON_SRC" ]; then
  ICONSET="$(mktemp -d)/appicon.iconset"
  mkdir -p "$ICONSET"
  for sz in 16 32 64 128 256 512; do
    sips -s format png -z $sz $sz "$ICON_SRC" \
         --out "$ICONSET/icon_${sz}x${sz}.png" >/dev/null 2>&1 || true
  done
  iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/appicon.icns" 2>/dev/null || true
fi

echo "built $APP"

#!/bin/bash
# Put Deck.app in ~/Applications and start it at login.
#
# Nothing here needs an administrator: the app, the agent and the config all
# live inside the user's own home. `./uninstall.sh` removes every one of them.
set -eu

HERE="$(cd "$(dirname "$0")" && pwd)"
APPS="$HOME/Applications"
APP="$APPS/Deck.app"
AGENT="$HOME/Library/LaunchAgents/com.wokyis.deck.plist"

"$HERE/build.sh" "$APP"
mkdir -p "$HOME/Library/LaunchAgents"

cat > "$AGENT" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.wokyis.deck</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/bin/python3</string>
    <string>-m</string>
    <string>deck</string>
  </array>
  <key>EnvironmentVariables</key>
  <dict><key>PYTHONPATH</key><string>$APP/Contents/Resources</string></dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/WokyisDeck.log</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/WokyisDeck.log</string>
</dict></plist>
PLIST

launchctl bootout "gui/$UID/com.wokyis.deck" 2>/dev/null || true
launchctl bootstrap "gui/$UID" "$AGENT"

printf '\ninstalled.\n'
printf '  panel    http://localhost:8730/\n'
printf '  builder  http://localhost:8730/build\n\n'
printf 'On the small screen, open the panel in a browser and add it to the Dock\n'
printf '(Safari: File > Add to Dock) so it opens full-screen with no chrome.\n\n'
printf 'Two tiles need a one-time grant, and only if you use them:\n'
printf '  QUIET  needs two Shortcuts named "Focus On" and "Focus Off"\n'
printf '         (Shortcuts > new > Set Focus > Do Not Disturb > On / Off)\n'
printf '  SHOT   needs Accessibility for whatever runs the server\n'
printf '         (System Settings > Privacy & Security > Accessibility)\n'

#!/bin/bash
# Remove everything this product installed. The config is left alone unless
# --all is passed: someone reinstalling should not lose the panel they built.
set -eu
launchctl bootout "gui/$UID/com.wokyis.deck" 2>/dev/null || true
rm -f "$HOME/Library/LaunchAgents/com.wokyis.deck.plist"
rm -rf "$HOME/Applications/Deck.app"
if [ "${1:-}" = "--all" ]; then
  rm -rf "$HOME/Library/Application Support/WokyisDeck"
  echo "removed, including the panel you built"
else
  echo "removed. Your panel is still in ~/Library/Application Support/WokyisDeck"
fi

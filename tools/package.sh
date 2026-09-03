#!/bin/bash
# Build the handoff zip: the repository as committed, minus the photographs of
# the physical rig, which belong in the README on GitHub rather than in a
# source package where they are ten times the size of the code.
set -eu

HERE="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="${1:-$(date +%Y%m%d)}"
OUT="${2:-$HOME/Downloads/deck-$VERSION.zip}"
HEAVY="docs/screenshots/hero.png docs/screenshots/desk.png
       docs/screenshots/studio.png docs/screenshots/panel-720.png"

STAGE="$(mktemp -d)/deck"
mkdir -p "$STAGE"
git -C "$HERE" archive HEAD | tar -x -C "$STAGE"
for f in $HEAVY; do rm -f "$STAGE/$f"; done
find "$STAGE" -name '.DS_Store' -delete

rm -f "$OUT"
(cd "$(dirname "$STAGE")" && zip -qr "$OUT" deck)
echo "$OUT  $(du -h "$OUT" | cut -f1)"

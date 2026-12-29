#!/usr/bin/env bash
# Takes a set of screenshots from the running game (the mod renders them itself; no headset needed).
# Usage: tools/dev/capture.sh [out-dir]   (default: <repo>/captures)
set -e
source "$(dirname "$0")/env.sh"
out="${1:-$REPO/captures}"
game_running || { echo "The game is not running: start it with tools/dev/run-game.sh"; exit 1; }

# The mod checks for this file about once a second, deletes it, and writes BepInEx/OlliVR_capture_*.png.
rm -f "$BEP"/OlliVR_capture_*.png
touch "$BEP/OlliVR_capture.trigger"
for i in $(seq 1 30); do [ -f "$BEP/OlliVR_capture.trigger" ] || break; sleep 1; done
[ -f "$BEP/OlliVR_capture.trigger" ] && { echo "The mod did not pick up the trigger (is the room up?)"; exit 1; }
sleep 4   # the PNGs are written over the next few frames

mkdir -p "$out"
cp "$BEP"/OlliVR_capture_*.png "$out"/
ls "$out"

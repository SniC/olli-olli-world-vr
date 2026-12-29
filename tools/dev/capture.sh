#!/usr/bin/env bash
# Takes a set of screenshots from the running game (the mod renders them itself; no headset needed).
# Usage: tools/dev/capture.sh [debug-view] [out-dir]
#   debug-view: 0 normal (default), 1 albedo, 2 lightmap, 3 reflections (baked room only; SceneDebug)
#   out-dir:    where to copy the PNGs (default: <repo>/captures/<debug-view>)
set -e
source "$(dirname "$0")/env.sh"
mode="${1:-0}"
out="${2:-$REPO/captures/$mode}"
game_running || { echo "The game is not running: start it with tools/dev/run-game.sh"; exit 1; }

# Switch the debug view. The mod reloads its config when the file changes and logs "Config reloaded from disk."
if ! grep -q "^SceneDebug = $mode\$" "$CFG"; then
    n0=$(grep -c "Config reloaded" "$LOG" || true)
    sed -i "s/^SceneDebug = .*/SceneDebug = $mode/" "$CFG"
    for i in $(seq 1 30); do [ "$(grep -c "Config reloaded" "$LOG" || true)" -gt "$n0" ] && break; sleep 1; done
    sleep 1
fi

# The mod checks for this file about once a second, deletes it, and writes BepInEx/OlliVR_capture_*.png.
rm -f "$BEP"/OlliVR_capture_*.png
touch "$BEP/OlliVR_capture.trigger"
for i in $(seq 1 30); do [ -f "$BEP/OlliVR_capture.trigger" ] || break; sleep 1; done
[ -f "$BEP/OlliVR_capture.trigger" ] && { echo "The mod did not pick up the trigger (is the room up?)"; exit 1; }
sleep 4   # the PNGs are written over the next few frames

mkdir -p "$out"
cp "$BEP"/OlliVR_capture_*.png "$out"/
ls "$out"

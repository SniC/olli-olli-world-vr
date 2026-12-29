#!/usr/bin/env bash
# Builds and deploys the mod, (re)starts the game and waits until the VR room is up.
# Without a headset (HeadlessPreview = true in the config) the mod renders everything without SteamVR.
# Usage: tools/dev/run-game.sh [--no-build]
set -e
source "$(dirname "$0")/env.sh"

kill_game
sleep 2   # the game must be closed: the build copies OlliVR.dll into its plugins folder
if [ "$1" != "--no-build" ]; then
    out=$(cd "$REPO" && dotnet build -c Release 2>&1) || true
    echo "$out" | grep -E " error |Build succeeded" | sort -u | head -5
    echo "$out" | grep -q " error " && { echo "BUILD FAILED"; exit 1; }
fi

start=$(date +%s)
cmd //c start "steam://rungameid/$STEAM_APP_ID"
sleep 5
# The room is ready once its lighting has been baked (about 20-60 s after launch).
until [ "$(stat -c %Y "$LOG" 2>/dev/null || echo 0)" -gt "$start" ] && grep -q "Lodge lighting baked" "$LOG"; do
    sleep 2
    if [ $(( $(date +%s) - start )) -gt 240 ]; then
        echo "TIMEOUT waiting for the room; last log lines:"; tail -15 "$LOG"; exit 1
    fi
done
grep -E "Headless preview|OpenVR init failed|Baked room loaded|Skate props|Exception" "$LOG" | cut -c1-200 | head -8
sleep 6   # let the baked room and the game's props finish loading
echo "READY"

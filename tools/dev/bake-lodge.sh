#!/usr/bin/env bash
# Rebuilds the baked room (unity/Assets/Editor/BuildLodge*.cs) and its bundles.
#   1. (unless --no-export) starts the game with BepInEx/OlliVR_export.trigger so the mod exports the procedural
#      lodge to BepInEx/OlliVR_export, and copies that to unity/Import/OlliVR_export
#   2. runs Unity's BuildLodge.BakeAndBuild (bakes the lighting, writes shaders/ollivr_scene and ollivr_shaders)
# Then start the game with tools/dev/run-game.sh (its build deploys the new bundles).
# Needs: Unity 2020.3.22f1 (the game's version) with a licence; Unity runs windowed, not in batch mode.
# Usage: tools/dev/bake-lodge.sh [--no-export]
set -e
source "$(dirname "$0")/env.sh"

if [ "$1" != "--no-export" ]; then
    kill_game; sleep 2
    out=$(cd "$REPO" && dotnet build -c Release 2>&1) || true
    echo "$out" | grep -q " error " && { echo "$out" | grep " error " | head; exit 1; }
    touch "$BEP/OlliVR_export.trigger"
    start=$(date +%s)
    cmd //c start "steam://rungameid/$STEAM_APP_ID"
    sleep 5
    until [ "$(stat -c %Y "$LOG" 2>/dev/null || echo 0)" -gt "$start" ] && grep -qE "Lodge exported|Lodge export failed" "$LOG"; do
        sleep 2; [ $(( $(date +%s) - start )) -gt 240 ] && { echo "TIMEOUT waiting for the export"; exit 1; }
    done
    grep -E "Lodge export" "$LOG" | cut -c1-200
    kill_game
    rm -rf "$REPO/unity/Import/OlliVR_export"
    mkdir -p "$REPO/unity/Import"
    cp -r "$BEP/OlliVR_export" "$REPO/unity/Import/"
fi

kill_game
# If Unity hangs here, it is usually showing a dialog (Safe Mode after a C# compile error): see unity/build.log.
"$UNITY_EXE" -quit -projectPath "$(win_path "$REPO/unity")" -executeMethod BuildLodge.BakeAndBuild -logFile "$(win_path "$REPO/unity/build.log")"
grep -E "error CS|OlliVR: .*(bake (done|FAILED)|lodge exported|lodge done|built)|layout changed" "$REPO/unity/build.log" | sort -u
grep -q "error CS" "$REPO/unity/build.log" && exit 1 || true

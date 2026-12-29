#!/usr/bin/env bash
# Rebuilds the beach shack: Blender builds and bakes it (blender/), Unity packs it into shaders/ollivr_toon.
# Then start the game with tools/dev/run-game.sh (its build deploys the bundle).
# Usage: tools/dev/bake-toon.sh [--unity-only] [bake.py options, e.g. --size 2048 --views ahead,left]
set -e
source "$(dirname "$0")/env.sh"
BLENDER_EXE="${BLENDER_EXE:-/c/Program Files/Blender Foundation/Blender 5.3/blender.exe}"
if [ "$1" != "--unity-only" ]; then
    mkdir -p "$REPO/blender/out"
    "$BLENDER_EXE" -b --factory-startup -P "$(win_path "$REPO/blender/bake.py")" -- "$@" > "$REPO/blender/out/bake.log" 2>&1 || true
    grep -E "Error|Traceback|DONE|mm per texel" "$REPO/blender/out/bake.log"
    grep -q "\[bake\] DONE" "$REPO/blender/out/bake.log" || exit 1
    "$BLENDER_EXE" -b --factory-startup -P "$(win_path "$REPO/blender/controllers.py")" > "$REPO/blender/out/controllers.log" 2>&1 || true
    grep -E "Error|Traceback" "$REPO/blender/out/controllers.log" || true
    grep -q "\[ctl\] DONE" "$REPO/blender/out/controllers.log" || exit 1
fi
"$UNITY_EXE" -quit -projectPath "$(win_path "$REPO/unity")" -executeMethod BuildToon.Build -logFile "$(win_path "$REPO/unity/build.log")"
grep -E "error CS|Shader error|OlliVR: " "$REPO/unity/build.log" | sort -u

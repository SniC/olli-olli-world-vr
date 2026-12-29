# Shared settings for the dev scripts (sourced). Override any of these in the environment.
# Paths use Git Bash style (/d/...), as these scripts run under Git Bash on Windows.
REPO="${REPO:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
GAME_DIR="${GAME_DIR:-/d/SteamLibrary/steamapps/common/OlliOlli World}"
UNITY_EXE="${UNITY_EXE:-/c/Program Files/Unity/Hub/Editor/2020.3.22f1/Editor/Unity.exe}"
STEAM_APP_ID=1190170

BEP="$GAME_DIR/BepInEx"
LOG="$BEP/LogOutput.log"
CFG="$BEP/config/olliolliworld.vr.cfg"

# Windows-style path of the repo for Unity's -projectPath / -logFile (D:/projects/...).
win_path() { cygpath -m "$1" 2>/dev/null || echo "$1"; }

game_running() { tasklist 2>/dev/null | grep -qi "OlliOlli World.exe"; }
kill_game() { taskkill //IM "OlliOlli World.exe" //F >/dev/null 2>&1 || true; }

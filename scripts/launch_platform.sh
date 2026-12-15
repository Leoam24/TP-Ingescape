#!/usr/bin/env bash
set -euo pipefail

MODE="${1:-solo}"
DEVICE="${2:-}"
PORT="${3:-5670}"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

cd "$ROOT_DIR"

if [[ -x "$ROOT_DIR/.venv/bin/python" ]]; then
  PYTHON_BIN="$ROOT_DIR/.venv/bin/python"
else
  PYTHON_BIN="python3"
fi

NET_ARGS=(--port "$PORT")
if [[ -n "$DEVICE" ]]; then
  if [[ "$DEVICE" == "127.0.0.1" ]]; then
    NET_ARGS+=(--ip "127.0.0.1")
  else
    NET_ARGS+=(--device "$DEVICE")
  fi
fi

PIDS=()
cleanup() {
  echo "[LexiSiege] Arrêt des agents..."
  for pid in "${PIDS[@]}"; do
    kill "$pid" 2>/dev/null || true
  done
}
trap cleanup EXIT INT TERM

"$PYTHON_BIN" -m src.word_bank.agent "${NET_ARGS[@]}" &
PIDS+=($!)
"$PYTHON_BIN" -m src.game_engine.agent "${NET_ARGS[@]}" &
PIDS+=($!)
"$PYTHON_BIN" -m src.whiteboard_renderer.agent "${NET_ARGS[@]}" &
PIDS+=($!)

if [[ "$MODE" == "solo" || "$MODE" == "1v1" ]]; then
  "$PYTHON_BIN" -m src.typing_client.agent --name Player1 --player P1 "${NET_ARGS[@]}" &
  PIDS+=($!)
fi

if [[ "$MODE" == "1v1" ]]; then
  "$PYTHON_BIN" -m src.typing_client.agent --name Player2 --player P2 "${NET_ARGS[@]}" &
  PIDS+=($!)
fi

if [[ "$MODE" == "vocal" ]]; then
  "$PYTHON_BIN" -m src.voice_recognizer.agent --mock "${NET_ARGS[@]}" &
  PIDS+=($!)
fi

echo "[LexiSiege] Plateforme démarrée en mode '$MODE' (Python: $PYTHON_BIN). Tapez '!$MODE' dans le chat Whiteboard."
wait

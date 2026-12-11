#!/usr/bin/env bash
set -euo pipefail

MODE="${1:-solo}"
DEVICE="${2:-}"
PORT="${3:-5670}"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

cd "$ROOT_DIR"

NET_ARGS=(--port "$PORT")
if [[ -n "$DEVICE" ]]; then
  NET_ARGS+=(--device "$DEVICE")
fi

PIDS=()
cleanup() {
  echo "[LexiSiege] Arrêt des agents..."
  for pid in "${PIDS[@]}"; do
    kill "$pid" 2>/dev/null || true
  done
}
trap cleanup EXIT INT TERM

python3 -m src.word_bank.agent "${NET_ARGS[@]}" &
PIDS+=($!)
python3 -m src.game_engine.agent "${NET_ARGS[@]}" &
PIDS+=($!)
python3 -m src.whiteboard_renderer.agent "${NET_ARGS[@]}" &
PIDS+=($!)

if [[ "$MODE" == "solo" || "$MODE" == "1v1" ]]; then
  python3 -m src.typing_client.agent --name Player1 --player P1 "${NET_ARGS[@]}" &
  PIDS+=($!)
fi

if [[ "$MODE" == "1v1" ]]; then
  python3 -m src.typing_client.agent --name Player2 --player P2 "${NET_ARGS[@]}" &
  PIDS+=($!)
fi

if [[ "$MODE" == "vocal" ]]; then
  python3 -m src.voice_recognizer.agent --mock "${NET_ARGS[@]}" &
  PIDS+=($!)
fi

echo "[LexiSiege] Plateforme démarrée en mode '$MODE'. Tapez '!$MODE' dans le chat Whiteboard."
wait

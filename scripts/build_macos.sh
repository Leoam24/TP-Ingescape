#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_DIR="$ROOT_DIR/LexiSiege.app"
MACOS_DIR="$APP_DIR/Contents/MacOS"
RES_DIR="$APP_DIR/Contents/Resources"

mkdir -p "$MACOS_DIR" "$RES_DIR"

cat > "$APP_DIR/Contents/Info.plist" << 'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key>
    <string>LexiSiege</string>
    <key>CFBundleDisplayName</key>
    <string>LexiSiege</string>
    <key>CFBundleIdentifier</key>
    <string>fr.upssitech.lexisiege</string>
    <key>CFBundleVersion</key>
    <string>1.0.0</string>
    <key>CFBundleShortVersionString</key>
    <string>1.0.0</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleExecutable</key>
    <string>LexiSiege</string>
    <key>LSMinimumSystemVersion</key>
    <string>12.0</string>
    <key>NSHighResolutionCapable</key>
    <true/>
</dict>
</plist>
EOF

cat > "$MACOS_DIR/LexiSiege" << 'EOF'
#!/usr/bin/env bash
set -euo pipefail

MACOS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$MACOS_DIR/../../.." && pwd)"
LOG_FILE="/tmp/lexisiege_macos.log"

cd "$ROOT_DIR"

PYTHON_BIN=""
if [[ -x "$ROOT_DIR/.venv/bin/python" ]]; then
  PYTHON_BIN="$ROOT_DIR/.venv/bin/python"
elif [[ -x "/usr/local/bin/python3.12" ]]; then
  PYTHON_BIN="/usr/local/bin/python3.12"
else
  PYTHON_BIN="$(command -v python3 || true)"
fi

if [[ -z "$PYTHON_BIN" ]]; then
  osascript -e 'display alert "LexiSiege" message "Python 3 est introuvable. Installez Python 3.12 puis lancez ./scripts/build_macos.sh." as critical' >/dev/null 2>&1 || true
  exit 1
fi

export PYTHONPATH="$ROOT_DIR${PYTHONPATH:+:$PYTHONPATH}"

if ! "$PYTHON_BIN" -c "import ingescape, tkinter" >/dev/null 2>&1; then
  osascript -e 'display alert "LexiSiege" message "Dépendances manquantes (ingescape ou tkinter). Exécutez dans le terminal : .venv/bin/pip install -r requirements.txt" as critical' >/dev/null 2>&1 || true
  exit 1
fi

exec "$PYTHON_BIN" -m src.mac_app.app "$@" 2>>"$LOG_FILE"
EOF

chmod +x "$MACOS_DIR/LexiSiege"
echo "[LexiSiege] Bundle macOS généré : $APP_DIR"

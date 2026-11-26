#!/usr/bin/env bash
# Hardware Gauntlet - Double-clickable Linux Desktop Launcher

DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

ARCH="$(uname -m)"
for BIN in "$DIR/hwscan-linux-$ARCH" "$DIR/dist/hwscan-linux-$ARCH" "$DIR/hwscan-linux-x64" "$DIR/dist/hwscan-linux-x64"; do
    if [ -f "$BIN" ]; then
        chmod +x "$BIN"
        exec "$BIN" --gui
    fi
done
if command -v python3 >/dev/null 2>&1; then
    python3 -m hwscan --gui
else
    echo "Python 3 or standalone Linux binary not found."
    read -p "Press Enter to exit..."
fi

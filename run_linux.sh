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
    if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)'; then
        echo "Error: Hardware Gauntlet requires Python 3.11 or newer when running from source (found $(python3 --version 2>&1 || echo unknown))." >&2
        if [ -t 0 ]; then
            read -p "Press Enter to exit..."
        fi
        exit 1
    fi
    python3 -m hwscan --gui
else
    echo "Error: Python 3.11+ or standalone Linux binary not found." >&2
    if [ -t 0 ]; then
        read -p "Press Enter to exit..."
    fi
    exit 1
fi

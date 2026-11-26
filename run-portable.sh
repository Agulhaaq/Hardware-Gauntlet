#!/usr/bin/env bash
# Hardware Gauntlet - Portable Run (Zero Installation)
set -e
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

echo "=========================================================="
echo "    ⚡ HARDWARE GAUNTLET - ONE-OFF PORTABLE INSTANCE ⚡    "
echo "=========================================================="
echo "Starting Hardware Gauntlet immediately without installation..."
echo ""

# Check for prebuilt native binary
ARCH="$(uname -m)"
for BIN in "$DIR/hwscan-linux-$ARCH" "$DIR/dist/hwscan-linux-$ARCH" "$DIR/hwscan-linux-x64" "$DIR/dist/hwscan-linux-x64"; do
    if [ -f "$BIN" ]; then
        chmod +x "$BIN"
        exec "$BIN" "$@"
    fi
done

# Fallback to Python environment
if command -v python3 >/dev/null 2>&1; then
    if [ "$1" == "--cli" ] || [ -z "$DISPLAY" -a -z "$WAYLAND_DISPLAY" ]; then
        python3 -m hwscan "$@"
    else
        python3 -m hwscan.gui "$@" 2>/dev/null || python3 -m hwscan "$@"
    fi
else
    echo "Error: Python 3 or prebuilt binary not found."
    exit 1
fi

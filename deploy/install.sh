#!/usr/bin/env bash
# Install or upgrade pota-highlight as a systemd service for the current user.
# Re-run after pulling changes. Needs sudo for the systemd unit.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PREFIX="${PREFIX:-$HOME/.local/share/pota-highlight}"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/pota-highlight"
CONFIG="$CONFIG_DIR/config.toml"
PYTHON="${PYTHON:-python3}"
SERVICE=pota-highlight
UNIT="/etc/systemd/system/$SERVICE.service"
EXEC="$PREFIX/venv/bin/pota-highlight"

if ! "$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
    echo "error: Python 3.11 or newer required ($("$PYTHON" --version 2>&1))" >&2
    exit 1
fi

echo "==> Installing into $PREFIX/venv"
if [ ! -x "$PREFIX/venv/bin/python" ]; then
    mkdir -p "$PREFIX"
    "$PYTHON" -m venv "$PREFIX/venv" || {
        echo "hint: sudo apt install python3-venv" >&2
        exit 1
    }
fi
"$PREFIX/venv/bin/pip" install --quiet --upgrade --force-reinstall "$REPO_DIR"

echo "==> Config: $CONFIG"
mkdir -p "$CONFIG_DIR"
if [ ! -f "$CONFIG" ]; then
    cp "$REPO_DIR/config.example.toml" "$CONFIG"
    echo "    created from config.example.toml"
fi
"$EXEC" --config "$CONFIG" --check

echo "==> Installing $UNIT"
tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT
sed -e "s|@USER@|$(id -un)|g" \
    -e "s|@EXEC@|$EXEC|g" \
    -e "s|@CONFIG@|$CONFIG|g" \
    "$REPO_DIR/deploy/$SERVICE.service.in" > "$tmp"
sudo install -m 644 "$tmp" "$UNIT"
sudo systemctl daemon-reload
sudo systemctl enable --quiet "$SERVICE"
sudo systemctl restart "$SERVICE"
sleep 2
systemctl --no-pager status "$SERVICE" | head -n 5 || true

echo
echo "Logs: journalctl -u $SERVICE -f"

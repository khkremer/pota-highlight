#!/usr/bin/env bash
# Stop and remove the pota-highlight service. Keeps the config file.
set -euo pipefail

PREFIX="${PREFIX:-$HOME/.local/share/pota-highlight}"
SERVICE=pota-highlight

sudo systemctl disable --now "$SERVICE" 2>/dev/null || true
sudo rm -f "/etc/systemd/system/$SERVICE.service"
sudo systemctl daemon-reload
rm -rf "$PREFIX"
echo "Removed. Config left in ${XDG_CONFIG_HOME:-$HOME/.config}/pota-highlight/"

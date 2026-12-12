#!/usr/bin/env bash
# À lancer depuis le Mac : copie le backend sur le Pi puis installe les services systemd.
# Usage : scripts/install-pi.sh [pi@4n01.local]
set -euo pipefail
HOST="${1:-pi@4n01.local}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

echo "==> Copie du code vers $HOST"
rsync -az --delete --rsync-path="mkdir -p hack54RT/backend hack54RT/scripts && rsync" \
    --exclude .venv --exclude .env --exclude 'hack54.db*' --exclude data --exclude __pycache__ \
    "$ROOT/backend/" "$HOST:hack54RT/backend/"
rsync -az "$ROOT/scripts/pi-setup.sh" "$HOST:hack54RT/scripts/"

echo "==> Installation sur le Pi"
ssh -t "$HOST" 'bash ~/hack54RT/scripts/pi-setup.sh'

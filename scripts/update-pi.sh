#!/usr/bin/env bash
# Met à jour le backend du Pi depuis GitHub (dépôt privé, clé de déploiement ~/.ssh/hack54_deploy sur le Pi).
# Depuis le Mac : scripts/update-pi.sh [pi@4n01.local]
# Directement sur le Pi : bash ~/hack54RT/scripts/update-pi.sh --local
set -euo pipefail

if [ "${1:-}" != "--local" ]; then
    HOST="${1:-pi@4n01.local}"
    exec ssh -t "$HOST" 'bash ~/hack54RT/scripts/update-pi.sh --local'
fi

cd ~/hack54RT
git pull --ff-only
cd backend
"$HOME/.local/bin/uv" sync --extra capture
sudo systemctl restart hack54-backend
sleep 3
systemctl is-active hack54-backend
curl -s http://localhost:8000/api/health && echo

#!/usr/bin/env bash
# Exécuté SUR le Raspberry Pi (lancé par scripts/install-pi.sh depuis le Mac).
# Installe le backend + deux services systemd démarrés au boot :
#   hack54-monitor : passe l'ALFA (wlan1) en mode monitor, sans toucher wlan0 (SSH)
#   hack54-backend : uvicorn en root sur :8000
set -euo pipefail

APP=/home/pi/hack54RT/backend
IFACE=wlan1
export PATH="$HOME/.local/bin:/usr/sbin:/sbin:$PATH"

echo "==> Paquets"
MISSING=""
for pkg in iw rtl-sdr curl; do dpkg -s "$pkg" >/dev/null 2>&1 || MISSING="$MISSING $pkg"; done
if [ -n "$MISSING" ]; then sudo apt-get install -y $MISSING >/dev/null; else echo "déjà installés"; fi

echo "==> uv"
command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
UV="$HOME/.local/bin/uv"
[ -x "$UV" ] || UV="$(command -v uv)"

echo "==> Dépendances Python"
cd "$APP"
"$UV" sync --extra capture

echo "==> .env"
if [ ! -f .env ]; then
    cat > .env <<EOF
DATABASE_URL=sqlite+aiosqlite:///$APP/hack54.db
WIFI_IFACE=$IFACE
DATA_DIR=$APP/data
RTL_POWER_RANGE=2400M:2500M:500k
RTL_POWER_GAIN=30
EOF
else
    sed -i "s/^WIFI_IFACE=.*/WIFI_IFACE=$IFACE/" .env
fi
mkdir -p "$APP/data"

echo "==> NetworkManager ne gère plus $IFACE (wlan0 reste connecté)"
sudo tee /etc/NetworkManager/conf.d/99-hack54-unmanaged.conf >/dev/null <<EOF
[keyfile]
unmanaged-devices=interface-name:$IFACE;interface-name:${IFACE}mon
EOF
sudo nmcli device set "$IFACE" managed no 2>/dev/null || true

echo "==> Script mode monitor"
sudo tee /usr/local/sbin/hack54-monitor.sh >/dev/null <<EOF
#!/bin/sh
# Attend l'ALFA jusqu'à 30 s ; si absente, on n'empêche pas le backend de démarrer.
for i in \$(seq 30); do [ -e /sys/class/net/$IFACE ] && break; sleep 1; done
[ -e /sys/class/net/$IFACE ] || { echo "$IFACE absente"; exit 0; }
/usr/sbin/ip link set $IFACE down
/usr/sbin/iw dev $IFACE set type monitor
/usr/sbin/ip link set $IFACE up
/usr/sbin/iw dev $IFACE info
EOF
sudo chmod +x /usr/local/sbin/hack54-monitor.sh

echo "==> Services systemd"
sudo tee /etc/systemd/system/hack54-monitor.service >/dev/null <<EOF
[Unit]
Description=Hack54 - ALFA $IFACE en mode monitor
After=NetworkManager.service
Wants=NetworkManager.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/local/sbin/hack54-monitor.sh

[Install]
WantedBy=multi-user.target
EOF

sudo tee /etc/systemd/system/hack54-backend.service >/dev/null <<EOF
[Unit]
Description=Hack54 - backend FastAPI (capture Wi-Fi / RTL-SDR)
# Pas de network-online.target : il attend eth0 (sans DHCP) et bloque le démarrage.
# uvicorn écoute sur 0.0.0.0, il n'a pas besoin que le réseau soit prêt.
After=network.target hack54-monitor.service
Wants=hack54-monitor.service

[Service]
WorkingDirectory=$APP
ExecStart=$APP/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
Restart=always
RestartSec=3
User=root

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable hack54-monitor.service hack54-backend.service
sudo systemctl restart hack54-monitor.service
sudo systemctl restart hack54-backend.service

sleep 4
echo "==> État"
systemctl --no-pager --lines=5 status hack54-monitor.service hack54-backend.service || true
curl -s http://localhost:8000/api/health && echo
curl -s http://localhost:8000/api/collectors 2>/dev/null | head -c 600; echo
echo "OK. Sur le Mac : ⚙ -> http://4n01.local:8000"

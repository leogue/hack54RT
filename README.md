# hack54RT · track DÉTECTER

Monorepo Hackathon 54 : capture multi-capteurs (Wi-Fi monitor, RTL-SDR), annotation en direct des vols et stockage pour l'entraînement / l'analyse.

```
backend/   FastAPI : collecteurs (simulé, Wi-Fi Scapy, rtl_power), API REST, WebSocket live
frontend/  React + TanStack Router/Query + proteus-uikit (vendorisé dans frontend/vendor)
docker-compose.yml  Postgres 16
```

Architecture : le **backend tourne sur le Raspberry Pi 5** (ALFA + RTL-SDR branchés dessus) avec Postgres. Le **frontend tourne sur le Mac** et pilote le Pi (URL réglable via l'icône ⚙ en bas de la barre latérale, ou `VITE_API_URL`).

## Lancer en local (mode simulé, sans matériel)

Prérequis : Docker, [uv](https://docs.astral.sh/uv/), Node ≥ 20.

```sh
make install     # uv sync + npm install
make db          # Postgres sur :5432
make back        # API sur http://localhost:8000 (docs : /docs)
make front       # UI sur http://localhost:5173
```

Sans Docker : `DATABASE_URL=sqlite+aiosqlite:///./hack54.db make back`.

## Sur le Raspberry Pi

Depuis le Mac, une seule commande copie le backend sur le Pi et installe deux services systemd lancés au démarrage :

```sh
scripts/install-pi.sh                 # par défaut pi@4n01.local (autre hôte : scripts/install-pi.sh pi@<ip>)
```

- `hack54-monitor` : passe uniquement l'ALFA (wlan1) en mode monitor. wlan0 et NetworkManager ne sont pas touchés, donc le SSH reste disponible (ne pas utiliser `airmon-ng check kill`).
- `hack54-backend` : uvicorn en root sur :8000, SQLite dans `~/hack54RT/backend/hack54.db`, redémarre tout seul en cas de crash.

Sur le Pi : `systemctl status hack54-backend`, `sudo systemctl restart hack54-backend`, `journalctl -u hack54-backend -f`.

### Câble Ethernet Mac ↔ Pi (IPv4 fixe, marche avec ou sans Wi-Fi)

```sh
# Mac (service réseau de l'adaptateur USB-Ethernet, ici AX88179B ; pas de routeur = le Wi-Fi garde Internet)
sudo networksetup -setmanual "AX88179B" 10.54.0.1 255.255.255.0
# Pi
sudo nmcli con mod "Wired connection 1" ipv4.method manual ipv4.addresses 10.54.0.2/24 ipv4.never-default yes ipv6.method link-local ipv4.dad-timeout 0 && sudo nmcli con up "Wired connection 1"
```

Puis sur le Mac : ⚙ → `http://10.54.0.2:8000` (ou `http://4n01.local:8000` par le Wi-Fi). La page Record indique quels capteurs sont disponibles (et pourquoi pas).

## Utilisation

- **Record** : choisir nom, drone de référence et capteurs, puis *Démarrer l'enregistrement*. Annotations au clic ou au clavier : `1` drone allumé, `2` décollage, `3` en vol, `4` atterri, `5` drone éteint, `M` marqueur (la note saisie est jointe). *Live sans enregistrer* permet de vérifier les capteurs avant.
- **Enregistrements** : renommer, rattacher un drone, notes, export CSV (observations + annotations triées par temps), suppression.
- **Drones** : catalogue des drones (nom, modèle, MAC Wi-Fi si connue → surlignée dans le live).

Chaque capture Wi-Fi écrit aussi un pcap brut dans `backend/data/`.

## Ajouter un capteur

Créer une classe dans `backend/app/collectors/` (hériter de `Collector`, appeler `self.emit({...})`) et l'ajouter à `REGISTRY` dans `collectors/__init__.py`. Le format d'observation est décrit dans `collectors/base.py`.

## UI kit

`frontend/vendor/*.tgz` sont les paquets compilés de `leogue/proteus-uikit`. Pour les mettre à jour : `scripts/update-uikit.sh ../proteus-uikit`.

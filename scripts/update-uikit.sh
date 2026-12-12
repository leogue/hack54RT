#!/usr/bin/env bash
# Recompile proteus-uikit et remplace les paquets vendorisés du frontend.
# Usage : scripts/update-uikit.sh /chemin/vers/proteus-uikit
set -euo pipefail
KIT=${1:?chemin du repo proteus-uikit}
DEST="$(cd "$(dirname "$0")/.." && pwd)/frontend/vendor"
(cd "$KIT" && pnpm install --frozen-lockfile && pnpm nx run-many -t compile -p @proteus-uikit/core @proteus-uikit/icons @proteus-uikit/colors)
rm -f "$DEST"/*.tgz
for p in core icons colors; do (cd "$KIT/packages/$p" && pnpm pack --pack-destination "$DEST"); done
ls "$DEST"
echo "Pense à mettre à jour les versions des .tgz dans frontend/package.json puis npm install."

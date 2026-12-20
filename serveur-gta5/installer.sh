#!/usr/bin/env bash
# =====================================================================
#  Installation du serveur GTA V (FiveM) sous Linux (Ubuntu/Debian)
#  Usage : ./installer.sh            -> build "recommandé"
#          ./installer.sh latest     -> dernier build
#          ./installer.sh <URL>      -> URL d'un fx.tar.xz précis
# =====================================================================
set -euo pipefail

DOSSIER="$(cd "$(dirname "$0")" && pwd)"
ARTIFACTS="$DOSSIER/artifacts"
DATA="$DOSSIER/server-data"
API="https://changelogs-live.fivem.net/api/changelog/versions/linux/server"

for outil in curl tar xz git; do
  command -v "$outil" >/dev/null || { echo "❌ Il manque '$outil' : sudo apt install -y curl tar xz-utils git"; exit 1; }
done

# 1) Binaires du serveur (FXServer) -------------------------------------
if [[ "${1:-}" == http* ]]; then
  URL="$1"
else
  CHAMP="recommended_download"
  [[ "${1:-}" == "latest" ]] && CHAMP="latest_download"
  echo "🔎 Recherche de la version du serveur..."
  URL="$(curl -fsSL "$API" | grep -o "\"$CHAMP\":\"[^\"]*\"" | cut -d'"' -f4 || true)"
  if [[ -z "$URL" ]]; then
    echo "❌ Impossible de trouver la version automatiquement."
    echo "   Va sur https://runtime.fivem.net/artifacts/fivem/build_proot_linux/master/"
    echo "   copie le lien d'un fx.tar.xz et relance : ./installer.sh <lien>"
    exit 1
  fi
fi

echo "⬇️  Téléchargement de $URL"
rm -rf "$ARTIFACTS" && mkdir -p "$ARTIFACTS"
curl -fL --progress-bar "$URL" -o "$ARTIFACTS/fx.tar.xz"
tar -xJf "$ARTIFACTS/fx.tar.xz" -C "$ARTIFACTS"
rm "$ARTIFACTS/fx.tar.xz"

# 2) Ressources de base officielles (chat, spawn, gamemode...) ----------
echo "📦 Téléchargement des ressources de base (cfx-server-data)..."
TMP="$(mktemp -d)"
git clone --depth 1 https://github.com/citizenfx/cfx-server-data.git "$TMP" >/dev/null 2>&1
rm -rf "$DATA/resources/[cfx-default]"
cp -r "$TMP/resources/[cfx-default]" "$DATA/resources/"
rm -rf "$TMP"

# 3) Fichier de licence -------------------------------------------------
if [[ ! -f "$DATA/licence.cfg" ]]; then
  cp "$DATA/licence.cfg.exemple" "$DATA/licence.cfg"
  echo
  echo "⚠️  Ouvre server-data/licence.cfg et colle ta clé (https://portal.cfx.re)."
fi

chmod +x "$DOSSIER/demarrer.sh"
echo
echo "✅ Installation terminée. Lance le serveur avec : ./demarrer.sh"

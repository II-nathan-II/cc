#!/usr/bin/env bash
# Démarre le serveur GTA V (FiveM) sous Linux.
# Astuce : lance-le dans "screen" ou "tmux" pour qu'il tourne après fermeture du terminal :
#   screen -S gta ./demarrer.sh     (puis Ctrl+A, D pour détacher ; screen -r gta pour revenir)
set -euo pipefail
DOSSIER="$(cd "$(dirname "$0")" && pwd)"

[[ -x "$DOSSIER/artifacts/run.sh" ]] || { echo "❌ Lance d'abord ./installer.sh"; exit 1; }

if grep -q "COLLE_TA_CLE_ICI" "$DOSSIER/server-data/licence.cfg" 2>/dev/null || [[ ! -f "$DOSSIER/server-data/licence.cfg" ]]; then
  echo "❌ Mets ta clé de licence dans server-data/licence.cfg (https://portal.cfx.re)"
  exit 1
fi

cd "$DOSSIER/server-data"
exec bash "$DOSSIER/artifacts/run.sh" +exec server.cfg "$@"

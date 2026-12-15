#!/usr/bin/env bash
# Recalcule tout le projet Gestener hors ligne (étapes 1 à 4).
# Usage : bash lancer.sh        (ajouter --donnees pour retélécharger les données avant)
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
if [ ! -x .venv/bin/python ]; then echo "[ERREUR] Lancez d'abord : bash installer.sh"; exit 1; fi
if [ "${1:-}" = "--donnees" ]; then .venv/bin/python acquisition/telecharger_tout.py; fi
.venv/bin/python calcul/main.py
echo "Terminé : data/resultats, figures"

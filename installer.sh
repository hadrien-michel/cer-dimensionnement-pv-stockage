#!/usr/bin/env bash
# Installation de l'environnement Python du projet Gestener (macOS / Linux).
# Usage : bash installer.sh
set -euo pipefail
cd "$(dirname "$0")"

PY=""
for c in python3.14 python3.13 python3.12 python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' 2>/dev/null; then
    PY="$c"; break
  fi
done
if [ -z "$PY" ]; then
  echo "[ERREUR] Python 3.12 ou plus récent introuvable : https://www.python.org/downloads/"
  exit 1
fi
echo "Python utilisé : $PY ($("$PY" --version))"
[ -x .venv/bin/python ] || "$PY" -m venv .venv
.venv/bin/python -m pip install --disable-pip-version-check -q --upgrade pip
.venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt
echo "Installation terminée. Lancez maintenant : bash lancer.sh"

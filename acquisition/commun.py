"""
Paramètres communs et utilitaires HTTP pour les scripts d'acquisition
de données externes (projet Gestener — cas B : Bouvières, Drôme).

Conventions retenues pour TOUTES les séries :
- année de référence : 2023 (année complète non bissextile -> 8 760 h ;
  dernière année disponible dans PVGIS 5.3 / SARAH-3 ; les profils Enedis
  2023 sont "ajustés" a posteriori, donc cohérents avec la météo réelle) ;
- index temporel en UTC, pas horaire, horodate = DÉBUT de l'heure.
  (conversion en heure locale seulement pour l'affichage / l'analyse).
"""
from __future__ import annotations

import sys as _sys
for _flux in (_sys.stdout, _sys.stderr):  # console Windows : forcer l'UTF-8 (accents, ≈, ₂, −)
    try:
        _flux.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import time
from pathlib import Path

import pandas as pd
import requests

# --------------------------------------------------------------------------
# Localisation (Géoplateforme IGN, POI « Mairie de Bouvières »)
# --------------------------------------------------------------------------
COMMUNE = "Bouvières"
CODE_INSEE = "26060"
LAT_MAIRIE, LON_MAIRIE = 44.515993, 5.214961

# --------------------------------------------------------------------------
# Période de simulation
# --------------------------------------------------------------------------
ANNEE = 2023
TZ_LOCAL = "Europe/Paris"
INDEX_HORAIRE = pd.date_range(f"{ANNEE}-01-01", f"{ANNEE + 1}-01-01",
                              freq="h", tz="UTC", inclusive="left")  # 8760 pas

# --------------------------------------------------------------------------
# Dossiers de sortie
# --------------------------------------------------------------------------
RACINE = Path(__file__).resolve().parents[1]          # racine du dépôt
DATA = RACINE / "data"
DOSSIERS = {
    "enedis": DATA / "enedis",
    "pvgis": DATA / "pvgis",
    "toitures": DATA / "toitures",
    "couts": DATA / "couts",
    "brut": DATA / "brut",       # fichiers téléchargés tels quels (PDF, HTML…)
}
for d in DOSSIERS.values():
    d.mkdir(parents=True, exist_ok=True)

# --------------------------------------------------------------------------
# Session HTTP avec relances (429 / 5xx)
# --------------------------------------------------------------------------
_SESSION = requests.Session()
_SESSION.headers["User-Agent"] = "gestener-projet-etudiant/1.0 (python-requests)"


def http_get(url: str, params: dict | None = None, *, timeout: int = 120,
             essais: int = 5, **kw) -> requests.Response:
    """GET avec relances exponentielles. Lève une exception si échec final."""
    attente = 2.0
    for i in range(essais):
        try:
            r = _SESSION.get(url, params=params, timeout=timeout, **kw)
            if r.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(f"HTTP {r.status_code}", response=r)
            r.raise_for_status()
            return r
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as e:
            if i == essais - 1:
                raise
            # PVGIS limite à ~30 requêtes/s ; Enedis peut renvoyer 429
            print(f"  [relance {i + 1}/{essais - 1}] {e} -> attente {attente:.0f}s")
            time.sleep(attente)
            attente *= 2
    raise RuntimeError("inatteignable")

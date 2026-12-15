"""
Étape 1 — Récupération des COEFFICIENTS DES PROFILS Enedis (Open Data).

Source : https://opendata.enedis.fr/datasets/coefficients-des-profils
API    : Opendatasoft Explore v2.1 (accès libre, sans clé)
         https://opendata.enedis.fr/api/explore/v2.1/catalog/datasets/coefficients-des-profils

Le jeu contient un coefficient par SOUS-PROFIL (= poste horosaisonnier) et
par demi-heure, du 21/11/2021 à aujourd'hui. Trois coefficients existent :
  - coefficient_prepare  : profil "type" établi à l'avance ;
  - coefficient_ajuste   : recalé a posteriori sur la température réalisée
                           -> RETENU ici (année passée, cohérent avec la météo PVGIS 2023) ;
  - coefficient_dynamique: seulement pour certains profils.

ATTENTION (vérifié sur les données 2023) : chaque sous-profil est normalisé
SÉPARÉMENT (moyenne annuelle ≈ 1). Un profil multi-postes (RES2 = HP + HC,
ENT1 = 4 postes, …) ne s'obtient donc pas en additionnant les coefficients
bruts : il faut pondérer chaque poste par sa PART D'ÉNERGIE annuelle.
    forme(t) = Σ_p  w_p · C_p(t) / Σ_t C_p(t)      avec Σ_p w_p = 1
Hypothèse par défaut : w_p ∝ nombre d'heures
nominal du poste (documentation Enedis des profils, annexe F-M1) ; c.-à-d.
puissance moyenne identique sur chaque poste. Modifiable via POIDS_POSTES.

Sorties (data/enedis/) :
  - coefficients_bruts_<annee>.csv   : demi-horaire, une colonne par sous-profil
  - profils_horaires_<annee>.csv     : 8 760 lignes (UTC), une colonne par profil,
                                       chaque colonne somme à 1 (forme annuelle)
Usage :
  python enedis_profils.py
puis, dans le code de l'étape 1 :
  from enedis_profils import charger_profils, courbe_site
  C = courbe_site("RES2", 6100)   # kWh horaires d'un foyer de 6,1 MWh/an
"""
from __future__ import annotations

import io

import pandas as pd

from commun import ANNEE, DOSSIERS, INDEX_HORAIRE, http_get

API = ("https://opendata.enedis.fr/api/explore/v2.1/catalog/datasets/"
       "coefficients-des-profils/exports/csv")

# Profils Enedis utilisés pour Bouvières -> sous-profils et heures nominales.
# Pour les profils EJP (RES4, PRO4, ENT2) les variantes régionales
# (BRET/NORD/PACA/SUD) sont identiques dans les données : on prend SUD.
POIDS_POSTES: dict[str, dict[str, float]] = {
    "RES1":  {"RES1_BASE": 8760},
    "RES11": {"RES11_BASE": 8760},
    "RES2":  {"RES2_HP": 5840, "RES2_HC": 2920},
    # Tempo (RES3/PRO3) : dans les données 2023 les sous-profils jours blancs
    # (BC*) et rouges (R*) ont une somme annuelle quasi nulle (25–130 contre
    # ~17 000 pour les jours bleus) : les normaliser créerait des pics
    # aberrants (pic/moyenne ≈ 70). Approximation : postes "bleus" seuls.
    "RES3":  {"RES3_BUHC": 2400, "RES3_BUHP": 4800},
    "RES4":  {"RES4-SUD_HC": 8364, "RES4-SUD_PM": 396},
    "PRO1":  {"PRO1_BASE": 8760},
    "PRO2":  {"PRO2_HP": 5840, "PRO2_HC": 2920},
    "PRO3":  {"PRO3_BUHC": 2400, "PRO3_BUHP": 4800},   # cf. remarque RES3
    "PRO4":  {"PRO4-SUD_HC": 8364, "PRO4-SUD_PM": 396},
    "ENT1":  {"ENT1_HPH": 2416, "ENT1_HCH": 1208, "ENT1_HPE": 3424, "ENT1_HCE": 1712},
    "ENT2":  {"ENT2-SUD_PM": 396, "ENT2-SUD_HH": 3228, "ENT2-SUD_HPE": 3424,
              "ENT2-SUD_HCE": 1712},
}

F_BRUT = DOSSIERS["enedis"] / f"coefficients_bruts_{ANNEE}.csv"
F_PROFILS = DOSSIERS["enedis"] / f"profils_horaires_{ANNEE}.csv"


def telecharger_coefficients(annee: int = ANNEE,
                             colonne: str = "coefficient_ajuste") -> pd.DataFrame:
    """Télécharge les coefficients demi-horaires de tous les sous-profils utiles."""
    sous_profils = sorted({sp for d in POIDS_POSTES.values() for sp in d})
    liste = ",".join(f"'{s}'" for s in sous_profils)
    params = {
        "select": f"horodate,sous_profil,{colonne}",
        "where": (f"horodate>='{annee}-01-01T00:00:00Z' and "
                  f"horodate<'{annee + 1}-01-01T00:00:00Z' and sous_profil in ({liste})"),
        "delimiter": ";",
    }
    print(f"Enedis : téléchargement de {len(sous_profils)} sous-profils ({annee})…")
    r = http_get(API, params, timeout=600)
    df = pd.read_csv(io.StringIO(r.text), sep=";")
    df["horodate"] = pd.to_datetime(df["horodate"], utc=True)
    large = df.pivot_table(index="horodate", columns="sous_profil",
                           values=colonne, aggfunc="first").sort_index()
    manquants = set(sous_profils) - set(large.columns)
    if manquants:
        print(f"  ! sous-profils absents de l'API : {sorted(manquants)}")
    n_attendu = 2 * len(INDEX_HORAIRE)
    if len(large) != n_attendu:
        print(f"  ! {len(large)} demi-heures au lieu de {n_attendu}")
    return large


def construire_profils(brut: pd.DataFrame,
                       poids: dict[str, dict[str, float]] = POIDS_POSTES) -> pd.DataFrame:
    """Combine les sous-profils en profils, agrège au pas horaire, normalise (Σ=1)."""
    brut = brut.fillna(0.0)
    profils = {}
    for profil, postes in poids.items():
        dispo = {sp: w for sp, w in postes.items() if sp in brut.columns}
        if not dispo:
            continue
        w_tot = sum(dispo.values())
        forme = sum((w / w_tot) * brut[sp] / brut[sp].sum() for sp, w in dispo.items())
        profils[profil] = forme
    df = pd.DataFrame(profils)
    # Horodate Enedis = début de la demi-heure -> somme des 2 demi-heures de l'heure
    h = df.resample("h").sum().reindex(INDEX_HORAIRE).fillna(0.0)
    return h / h.sum()


def charger_profils(recalculer: bool = False) -> pd.DataFrame:
    """Renvoie les formes horaires normalisées (télécharge si nécessaire)."""
    if F_PROFILS.exists() and not recalculer:
        return pd.read_csv(F_PROFILS, index_col=0, parse_dates=True)
    if F_BRUT.exists() and not recalculer:
        brut = pd.read_csv(F_BRUT, index_col=0, parse_dates=True)
    else:
        brut = telecharger_coefficients()
        brut.to_csv(F_BRUT)
    prof = construire_profils(brut)
    prof.to_csv(F_PROFILS)
    return prof


def courbe_site(profil: str, conso_annuelle_kwh: float,
                profils: pd.DataFrame | None = None) -> pd.Series:
    """Courbe de charge horaire (kWh) d'un site : forme normalisée × énergie annuelle."""
    if profils is None:
        profils = charger_profils()
    return profils[profil] * conso_annuelle_kwh


if __name__ == "__main__":
    prof = charger_profils(recalculer=True)
    print(f"-> {F_BRUT}\n-> {F_PROFILS}")
    print(f"{len(prof)} pas horaires, profils : {list(prof.columns)}")
    # Petit contrôle : rapport puissance max / moyenne de chaque forme
    print((prof.max() / prof.mean()).round(2).rename("pic/moyenne").to_string())

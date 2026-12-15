"""
Étape 1 — COURBES DE CHARGE FICTIVES Enedis.

Ce sont les données affichées par le « Simulateur de courbes de charge »
(https://openservices.enedis.fr/service/simulateur-courbes-de-charge/).
Le simulateur est une application JavaScript, mais il lit des jeux de données
publics de la plateforme data-fair d'Enedis, que l'on interroge directement
(lecture SANS clé d'API) :
    https://opendata.enedis.fr/data-fair/api/v1/datasets

Intérêt par rapport aux coefficients de profils : ce sont des courbes
INDIVIDUELLES (500 sites fictifs par profil × plage de puissance, ou par
code NAF), donc avec une vraie diversité : les 25 foyers ont chacun leur courbe.
  - profils disponibles : RES1, RES11, RES2, PRO1, PRO2, ENT1, ENT3
    (pas de RES3/RES4/PRO3/PRO4/ENT2) ;
  - codes NAF disponibles (PRO/ENT) : 5610 (restauration), 5510 (hôtels),
    55 (hébergement, ENT), 10 (industrie alimentaire), 4711, 3600, 3700, …
    -> AUCUN code agricole (01.xx) : pour les fermes, rester sur PRO1/PRO2.
  - période : 01/11/2023 -> 30/10/2024 au pas 30 min (364 jours),
    'valeur' = puissance moyenne en W sur la demi-heure (vérifié :
    Σ valeur × 0,5 h / 1000 = consommation annuelle publiée).

Recalage sur l'année de référence 2023 (UTC) : la partie 2024 est décalée de
−364 jours (= 52 semaines exactement -> les jours de la semaine sont
conservés) ; le 1er janvier 2023 manquant est rempli par le 8 janvier.
Approximation : décalage d'1 h pendant quelques jours autour des changements
d'heure (dates différentes en 2023 et 2024) et jours fériés non recalés.

Usage :
  python enedis_courbes_fictives.py            # exemple Bouvières (voir __main__)
  from enedis_courbes_fictives import choisir_courbes, courbe_horaire_2023
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from commun import ANNEE, DOSSIERS, INDEX_HORAIRE, http_get

DF = "https://opendata.enedis.fr/data-fair/api/v1/datasets"
SORTIE = DOSSIERS["enedis"] / "courbes_fictives"
SORTIE.mkdir(exist_ok=True)


# --------------------------------------------------------------------------
# Catalogue : retrouve les identifiants de jeux de données à partir des titres
# (les identifiants data-fair sont opaques et peuvent changer)
# --------------------------------------------------------------------------
def catalogue() -> pd.DataFrame:
    r = http_get(DF, {"q": "Courbes de charge fictives", "size": 200,
                      "select": "id,title"}).json()
    lignes = []
    for d in r["results"]:
        t = d["title"]
        if "fictives" not in t or "archives" in t:
            continue
        m_prof = re.search(r"Profil (\w+) – Plage (.+)$", t)
        m_naf = re.search(r"\] (PRO|ENT) NAF(\w+)$", t)
        if m_prof:
            lignes.append({"id": d["id"], "type": "profil", "profil": m_prof[1],
                           "plage_ps": m_prof[2].strip(), "naf": None, "titre": t})
        elif m_naf:
            lignes.append({"id": d["id"], "type": "naf", "profil": m_naf[1],
                           "plage_ps": None, "naf": m_naf[2], "titre": t})
        elif "Caractéristiques des courbes (NAF)" in t:
            lignes.append({"id": d["id"], "type": "carac_naf", "titre": t})
        elif "Caractéristiques des courbes" in t:
            lignes.append({"id": d["id"], "type": "carac", "titre": t})
    return pd.DataFrame(lignes)


def _lignes(dataset_id: str, params: dict) -> list[dict]:
    """Lit toutes les lignes d'un jeu data-fair (pagination via 'next')."""
    url, p, out = f"{DF}/{dataset_id}/lines", dict(params, size=10000), []
    while url:
        r = http_get(url, p).json()
        out += r["results"]
        url, p = r.get("next"), None
    return out


def caracteristiques(cat: pd.DataFrame, profil: str, plage_ps: str | None = None,
                     naf: str | None = None) -> pd.DataFrame:
    """Tableau des 500 courbes d'un jeu : id, conso annuelle, ratios été/hiver…"""
    typ = "carac_naf" if naf else "carac"
    cid = cat.loc[cat.type == typ, "id"].iloc[0]
    params = {"profil_eq": profil}
    if naf:
        # codage particulier dans ce jeu : profil 'pro'/'ent', NAF ']naf-5610 kVA]'
        params = {"profil_eq": profil.lower(), "code_naf_eq": f"]naf-{naf} kVA]"}
    if plage_ps:
        params["plage_ps_eq"] = plage_ps
    df = pd.DataFrame(_lignes(cid, params))
    return df.drop(columns=[c for c in df.columns if c.startswith("_")])


def choisir_courbes(cat: pd.DataFrame, profil: str, cibles_kwh: list[float],
                    plage_ps: str | None = None, naf: str | None = None,
                    graine: int = 0) -> pd.DataFrame:
    """
    Pour chaque consommation cible, choisit une courbe distincte dont la
    consommation annuelle est proche (tirage parmi les 5 plus proches, pour
    garder de la diversité). Renvoie id, dataset, conso source, cible.
    """
    if naf:
        sel = cat[(cat.type == "naf") & (cat.naf == naf) & (cat.profil == profil)]
    else:
        sel = cat[(cat.type == "profil") & (cat.profil == profil) & (cat.plage_ps == plage_ps)]
    if sel.empty:
        raise ValueError(f"Aucun jeu pour profil={profil} plage={plage_ps} naf={naf}")
    car = caracteristiques(cat, profil, plage_ps, naf)
    rng = np.random.default_rng(graine)
    pris, res = set(), []
    for cible in cibles_kwh:
        dispo = car[~car.id.isin(pris)].copy()
        dispo["ecart"] = (np.log(dispo.consommation_annuelle_en_kwh / cible)).abs()
        cand = dispo.nsmallest(5, "ecart")
        choix = cand.iloc[rng.integers(len(cand))]
        pris.add(choix.id)
        res.append({"id": choix.id, "dataset": sel.id.iloc[0], "profil": profil,
                    "plage_ps": plage_ps, "naf": naf,
                    "conso_source_kwh": choix.consommation_annuelle_en_kwh,
                    "cible_kwh": cible,
                    "ratio_ete_hiver": choix.get("ratio_ete_hiver")})
    return pd.DataFrame(res)


def telecharger_courbe(dataset_id: str, courbe_id: str) -> pd.Series:
    """Courbe demi-horaire brute (W moyens), index UTC."""
    f = SORTIE / f"{dataset_id}_{courbe_id}.csv"
    if f.exists():
        return pd.read_csv(f, index_col=0, parse_dates=True).iloc[:, 0]
    rows = _lignes(dataset_id, {"id_eq": courbe_id, "sort": "horodate",
                                "select": "horodate,valeur"})
    idx = pd.to_datetime([r["horodate"] for r in rows], utc=True)
    s = pd.Series([r["valeur"] for r in rows], index=idx, name="P_W").sort_index()
    s.index.name = "horodate_utc"
    s.to_csv(f)
    return s


def courbe_horaire_2023(s_w: pd.Series, cible_kwh: float | None = None) -> pd.Series:
    """Convertit en kWh horaires, recale sur 2023 (UTC), met à l'échelle si cible."""
    kwh = (s_w.astype(float) * 0.5 / 1000).resample("h").sum()   # kWh par heure
    fin_annee = pd.Timestamp(f"{ANNEE + 1}-01-01", tz="UTC")
    part_2023 = kwh[kwh.index < fin_annee]                  # nov.–déc. 2023 réels
    part_2024 = kwh[kwh.index >= fin_annee].copy()          # janv.–oct. 2024
    part_2024.index = part_2024.index - pd.Timedelta(days=364)
    part_2024 = part_2024[part_2024.index < part_2023.index.min()]
    s = pd.concat([part_2024, part_2023])
    s = s[~s.index.duplicated(keep="last")].reindex(INDEX_HORAIRE)
    # trous (1er janvier, éventuels manquants) : valeur de la semaine suivante
    s = s.fillna(s.shift(-168)).fillna(s.shift(168)).fillna(0.0)
    if cible_kwh:
        s = s * cible_kwh / s.sum()
    return s.rename("kWh")


if __name__ == "__main__":
    # Exemple pour Bouvières : 25 foyers (≈153,7 MWh au total) répartis entre
    # petits consommateurs (RES1) et foyers HP/HC (RES2), + restaurant (NAF 5610).
    # La répartition ci-dessous est une HYPOTHÈSE de démonstration à ajuster.
    cat = catalogue()
    cat.to_csv(SORTIE / "catalogue.csv", index=False)
    print(f"{len(cat)} jeux trouvés -> {SORTIE / 'catalogue.csv'}")

    rng = np.random.default_rng(42)
    conso_res = rng.lognormal(np.log(6100), 0.45, 25)
    conso_res *= 153_700 / conso_res.sum()                # total segment respecté
    petits = sorted(conso_res)[:8]                         # 8 plus petits -> RES1
    autres = sorted(conso_res)[8:]
    choix = pd.concat([
        choisir_courbes(cat, "RES1", petits, plage_ps="]3-6 kVA]"),
        choisir_courbes(cat, "RES2", autres, plage_ps="]6-9 kVA]"),
        choisir_courbes(cat, "PRO", [42_400], naf="5610"),     # restaurant
    ], ignore_index=True)

    courbes = {}
    for i, c in choix.iterrows():
        nom = f"{c.profil}{'_NAF' + c.naf if c.naf else ''}_{i:02d}"
        print(f"  {nom}: courbe {c.id} ({c.conso_source_kwh:.0f} kWh -> {c.cible_kwh:.0f})")
        courbes[nom] = courbe_horaire_2023(telecharger_courbe(c.dataset, c.id), c.cible_kwh)
    C = pd.DataFrame(courbes)
    choix.to_csv(SORTIE / "selection.csv", index=False)
    C.to_csv(DOSSIERS["enedis"] / f"courbes_fictives_horaires_{ANNEE}.csv")
    print(f"-> {DOSSIERS['enedis'] / f'courbes_fictives_horaires_{ANNEE}.csv'} "
          f"({C.shape[0]} h × {C.shape[1]} sites, total {C.values.sum() / 1000:.1f} MWh)")

"""
Étape 1 — Construction et analyse des courbes de charge des 33 sites.

Données d'entrée (produites par acquisition/) :
  - data/enedis/profils_horaires_2023.csv          formes Σ=1 (coefficients Enedis)
  - data/enedis/courbes_fictives_horaires_2023.csv courbes individuelles fictives

Affectation retenue (hypothèses) :
  Résidentiel (25, 153,7 MWh) : courbes fictives Enedis individuelles,
        8 petits foyers en RES1 (≤ 6 kVA), 17 foyers HP/HC en RES2 (6–9 kVA).
  Agricole (6, 259,7 MWh)     : profils PRO1 (3 sites) et PRO2 (3 sites),
        consommations hétérogènes 72 / 58 / 46 / 38 / 28 / 17,7 MWh.
  Entreprise (1, 74,2 MWh)    : ENT1.
  Restaurant (1, 42,4 MWh)    : courbe fictive Enedis NAF 5610 (restauration).
Variante de sensibilité « agricole estival » : 60 % PRO1 + 40 % d'un usage
d'irrigation/froid (juin–août, 8 h–18 h locales, puissance constante).

Sorties : data/charges/C_sites_2023.csv (kWh, 8760 × 33), sites.csv,
          C_agri_estival_2023.csv, indicateurs_segments.csv, figures fig1_*.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from style import COUL_SEGMENT, plt, sauver

from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
DATA = RACINE / "data"
OUT = DATA / "charges"
OUT.mkdir(parents=True, exist_ok=True)
TZ = "Europe/Paris"

SEGMENTS = ["Résidentiel", "Agricole", "Entreprise", "Restaurant"]
CONSO_AGRI = [72_000, 58_000, 46_000, 38_000, 28_000, 17_700]       # Σ = 259,7 MWh
PROFIL_AGRI = ["PRO2", "PRO1", "PRO2", "PRO1", "PRO2", "PRO1"]
CONSO_ENT, CONSO_RESTO, CONSO_RES = 74_200, 42_400, 153_700


def _lire(f):
    return pd.read_csv(f, index_col=0, parse_dates=True)


def profil_agri_estival(profils: pd.DataFrame, part_ete: float = 0.4) -> pd.Series:
    loc = profils.index.tz_convert(TZ)
    irr = ((loc.month >= 6) & (loc.month <= 8) & (loc.hour >= 8) & (loc.hour < 18)).astype(float)
    irr = pd.Series(irr / irr.sum(), index=profils.index)
    return (1 - part_ete) * profils["PRO1"] + part_ete * irr


def construire(agri_estival: bool = False) -> tuple[pd.DataFrame, pd.DataFrame]:
    prof = _lire(DATA / "enedis" / "profils_horaires_2023.csv")
    fict = _lire(DATA / "enedis" / "courbes_fictives_horaires_2023.csv")
    cols, meta = {}, []
    res = [c for c in fict.columns if c.startswith("RES")]
    assert len(res) == 25, "relancer acquisition/enedis_courbes_fictives.py"
    for c in res:
        cols[f"res_{c}"] = fict[c]
        meta.append((f"res_{c}", "Résidentiel", c.split("_")[0] + " (fictive)", fict[c].sum()))
    estival = profil_agri_estival(prof)
    for k, (e, p) in enumerate(zip(CONSO_AGRI, PROFIL_AGRI), 1):
        forme = estival if agri_estival else prof[p]
        cols[f"agri_{k}"] = forme * e
        meta.append((f"agri_{k}", "Agricole", "estival" if agri_estival else p, e))
    cols["entreprise"] = prof["ENT1"] * CONSO_ENT
    meta.append(("entreprise", "Entreprise", "ENT1", CONSO_ENT))
    resto = [c for c in fict.columns if "NAF5610" in c][0]
    cols["restaurant"] = fict[resto] * CONSO_RESTO / fict[resto].sum()
    meta.append(("restaurant", "Restaurant", "PRO NAF5610 (fictive)", CONSO_RESTO))
    C = pd.DataFrame(cols)
    sites = pd.DataFrame(meta, columns=["site", "segment", "profil", "conso_kwh"]).set_index("site")
    return C, sites


def par_segment(C: pd.DataFrame, sites: pd.DataFrame) -> pd.DataFrame:
    return C.T.groupby(sites.segment).sum().T[SEGMENTS]


def indicateurs(C, sites) -> pd.DataFrame:
    S = par_segment(C, sites)
    lignes = []
    for seg in SEGMENTS + ["Total"]:
        s = S.sum(axis=1) if seg == "Total" else S[seg]
        membres = C.columns if seg == "Total" else sites.index[sites.segment == seg]
        lignes.append({
            "segment": seg, "nb_sites": len(membres),
            "energie_MWh": s.sum() / 1000,
            "talon_kW": s.quantile(0.02),                # talon : 2e centile (robuste)
            "moyenne_kW": s.mean(), "pic_kW": s.max(),
            "somme_pics_indiv_kW": C[membres].max().sum(),
            "coef_foisonnement": s.max() / C[membres].max().sum(),
            "facteur_charge": s.mean() / s.max(),
        })
    return pd.DataFrame(lignes).set_index("segment").round(3)


def figures(C, sites):
    S = par_segment(C, sites)
    loc = S.tz_convert(TZ)
    # 1) énergie journalière par segment (aires empilées)
    j = loc.resample("D").sum() / 1000
    j = j[loc.iloc[:, 0].resample("D").count() >= 23]   # retire le jour partiel (UTC -> local)
    fig, ax = plt.subplots(figsize=(8, 3.4))
    ax.stackplot(j.index, j.T.values, labels=SEGMENTS,
                 colors=[COUL_SEGMENT[s] for s in SEGMENTS], edgecolor="white", linewidth=0.3)
    ax.set_ylabel("MWh / jour")
    ax.set_title("Consommation journalière de la CER par segment (2023)")
    ax.legend(ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.1))
    ax.margins(x=0)
    sauver(fig, "fig1_conso_journaliere")
    # 2) mensuel
    m = loc.resample("MS").sum() / 1000
    fig, ax = plt.subplots(figsize=(8, 3.2))
    bas = np.zeros(len(m))
    for s in SEGMENTS:
        ax.bar(m.index.strftime("%b"), m[s], bottom=bas, color=COUL_SEGMENT[s], label=s,
               edgecolor="white", linewidth=1)
        bas += m[s].values
    ax.set_ylabel("MWh / mois")
    ax.set_title("Consommation mensuelle par segment")
    ax.legend(ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.1))
    sauver(fig, "fig1_conso_mensuelle")
    # 3) jours types (petits multiples)
    hiver = loc.index.month.isin([12, 1, 2])
    ete = loc.index.month.isin([6, 7, 8])
    we = loc.index.day_of_week >= 5
    cas = {"Hiver – semaine": hiver & ~we, "Hiver – week-end": hiver & we,
           "Été – semaine": ete & ~we, "Été – week-end": ete & we}
    fig, axs = plt.subplots(1, 4, figsize=(10, 3), sharey=True)
    for ax, (titre, masque) in zip(axs, cas.items()):
        prof = loc[masque].groupby(loc[masque].index.hour).mean()
        for s in SEGMENTS:
            ax.plot(prof.index, prof[s], color=COUL_SEGMENT[s], label=s)
        ax.plot(prof.index, prof.sum(axis=1), color="#191919", lw=2, label="Total")
        ax.set_title(titre)
        ax.set_xticks([0, 6, 12, 18, 23])
        ax.set_xlabel("heure locale")
    axs[0].set_ylabel("puissance moyenne (kW)")
    axs[0].legend(ncol=5, loc="upper left", bbox_to_anchor=(0, -0.22))
    sauver(fig, "fig1_jours_types")
    # 4) monotone de charge
    tot = S.sum(axis=1).sort_values(ascending=False).values
    fig, ax = plt.subplots(figsize=(6, 3))
    ax.plot(np.arange(len(tot)), tot, color="#191919")
    ax.set_xlabel("heures de l'année (classées)")
    ax.set_ylabel("kW")
    ax.set_title("Monotone de charge de la CER")
    sauver(fig, "fig1_monotone")


def main():
    C, sites = construire()
    C.to_csv(OUT / "C_sites_2023.csv")
    sites.to_csv(OUT / "sites.csv")
    Ce, _ = construire(agri_estival=True)
    Ce.to_csv(OUT / "C_agri_estival_2023.csv")
    ind = indicateurs(C, sites)
    ind.to_csv(OUT / "indicateurs_segments.csv")
    figures(C, sites)
    print(ind.to_string())
    print(f"Total : {C.values.sum() / 1000:.1f} MWh, {C.shape[1]} sites")
    return C, sites, ind


if __name__ == "__main__":
    main()

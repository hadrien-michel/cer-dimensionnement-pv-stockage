"""
Étape 2 — Production PV : tableau des toitures et productibles normalisés.

Entrées : data/toitures/toitures.csv (inventaire automatique IGN)
          data/pvgis/p_kwh_par_kwc_2023.csv (PVGIS, kWh/kWc/h par toiture)
Modèle  : P(t) = Σ_i x_i · p_i(t),  0 ≤ x_i ≤ x_i_max

Coût d'investissement par toiture (€/kWc HT, posé, raccordé) selon la classe
de puissance (approximation linéaire : la classe est fixée par x_max) :
   x_max ≤ 36 kWc       : 1 600 €/kWc  (petites toitures ; ekwateur 3–9 kWc ≈ 1,7–2,5 €/Wc TTC)
   36 < x_max ≤ 100 kWc : 1 350 €/kWc
   x_max > 100 kWc      : 1 200 €/kWc  (CRE PPE2 PV bâtiment : CAPEX moyen 1 212 €/kWc)

Sorties : data/pv/toitures_retenues.csv, data/pv/p_2023.csv, figures fig2_*.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from style import COUL_CONSO, COUL_PV, SERIE, plt, sauver

RACINE = Path(__file__).resolve().parents[1]
DATA = RACINE / "data"
OUT = DATA / "pv"
OUT.mkdir(parents=True, exist_ok=True)
TZ = "Europe/Paris"


def cout_unitaire(x_max: float) -> float:
    if x_max <= 36:
        return 1600.0
    if x_max <= 100:
        return 1350.0
    return 1200.0


def charger() -> tuple[pd.DataFrame, pd.DataFrame]:
    t = pd.read_csv(DATA / "toitures" / "toitures.csv")
    t = t[t.a_retenir.astype(str).str.lower().isin(["true", "1", "oui"])].set_index("nom")
    p = pd.read_csv(DATA / "pvgis" / "p_kwh_par_kwc_2023.csv", index_col=0, parse_dates=True)
    manquantes = set(t.index) - set(p.columns)
    if manquantes:
        raise ValueError(f"Relancer acquisition/pvgis.py pour : {manquantes}")
    p = p[t.index].fillna(0.0)
    t["capex_eur_kwc"] = t.x_max_kwc.map(cout_unitaire)
    t["productible_kwh_kwc"] = p.sum().round(1)
    t["prod_max_MWh"] = (t.x_max_kwc * t.productible_kwh_kwc / 1000).round(1)
    t["capex_max_keur"] = (t.x_max_kwc * t.capex_eur_kwc / 1000).round(1)
    return t, p


def figures(t, p, C_tot):
    loc = p.tz_convert(TZ)
    # 1) productible mensuel par toiture (kWh/kWc)
    m = loc.resample("MS").sum()
    fig, ax = plt.subplots(figsize=(8, 3.2))
    for k, c in enumerate(m.columns[:8]):
        ax.plot(m.index.strftime("%b"), m[c], color=SERIE[k % 8], marker="o", ms=3, label=c)
    ax.set_ylabel("kWh/kWc par mois")
    ax.set_title("Productible mensuel par toiture (PVGIS 2023)")
    ax.legend(ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.1), fontsize=8)
    sauver(fig, "fig2_productible_mensuel")
    # 2) production au potentiel maximal vs consommation (journalier)
    P = (p * t.x_max_kwc).sum(axis=1)
    df = pd.DataFrame({"P": P, "C": C_tot}).tz_convert(TZ)
    j = df.resample("D").sum() / 1000
    j = j[df.P.resample("D").count() >= 23]
    fig, ax = plt.subplots(figsize=(8, 3.2))
    ax.plot(j.index, j.C, color=COUL_CONSO, label="Consommation CER")
    ax.plot(j.index, j.P, color=COUL_PV, label=f"Production PV au potentiel max ({t.x_max_kwc.sum():.0f} kWc)")
    ax.set_ylabel("MWh / jour")
    ax.set_title("Production maximale des toitures vs consommation")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=2)
    ax.margins(x=0)
    sauver(fig, "fig2_prod_vs_conso")
    # 3) journée type été / hiver
    fig, axs = plt.subplots(1, 2, figsize=(9, 3), sharey=True)
    for ax, (titre, mois) in zip(axs, {"Juin–août": [6, 7, 8], "Déc.–fév.": [12, 1, 2]}.items()):
        d = df[df.index.month.isin(mois)]
        prof = d.groupby(d.index.hour).mean()
        ax.plot(prof.index, prof.C, color=COUL_CONSO, label="Consommation")
        ax.plot(prof.index, prof.P, color=COUL_PV, label="PV potentiel max")
        ax.fill_between(prof.index, np.minimum(prof.P, prof.C), color=COUL_PV, alpha=0.25,
                        lw=0, label="part autoconsommable")
        ax.set_title(titre)
        ax.set_xticks([0, 6, 12, 18, 23])
        ax.set_xlabel("heure locale")
    axs[0].set_ylabel("kW moyens")
    axs[0].legend(loc="upper left", fontsize=8)
    sauver(fig, "fig2_journee_type")


def main():
    t, p = charger()
    C = pd.read_csv(DATA / "charges" / "C_sites_2023.csv", index_col=0, parse_dates=True)
    t.to_csv(OUT / "toitures_retenues.csv")
    p.to_csv(OUT / "p_2023.csv")
    figures(t, p, C.sum(axis=1))
    cols = ["emprise_m2", "inclinaison_deg", "aspect_pvgis_deg", "x_max_kwc",
            "productible_kwh_kwc", "prod_max_MWh", "capex_eur_kwc", "capex_max_keur"]
    print(t[cols].to_string())
    print(f"Total : {t.x_max_kwc.sum():.0f} kWc, {t.prod_max_MWh.sum():.0f} MWh/an, "
          f"CAPEX {t.capex_max_keur.sum():.0f} k€")
    return t, p


if __name__ == "__main__":
    main()

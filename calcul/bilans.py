"""
Étape 4 — Bilans énergétique, économique, environnemental ; sensibilité ;
point de vue des membres.

1. Tableau comparatif des scénarios 3a / 3b / 3c (data/resultats/scenarios.csv).
2. Sensibilité de l'optimum sans stockage : pour chaque variation d'hypothèse,
   on RÉ-OPTIMISE (LP) -> puissance optimale et VAN ; et on évalue aussi la VAN
   du dimensionnement 3b figé (graphique en tornade).
3. Sensibilité batterie : coût batterie × prix du surplus -> capacité optimale.
4. Membres : répartition du PV autoconsommé selon deux clés
   - dynamique (prorata de la consommation à chaque heure — utilisée partout) ;
   - statique (prorata de la consommation annuelle, part non consommée perdue
     -> injectée) ;
   gain d'un membre = kWh reçus × (coût évité de son segment − prix de partage).
   VAN de la collectivité = recettes (prix de partage × kWh partagés + surplus)
   − coûts ; prix de partage d'équilibre (VAN collectivité = 0).
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from economie import Eco, flux
from optimisation import balayage_batterie, courbe_van, lp_van
from simulation import Donnees, charger, simuler
from style import COUL_SEGMENT, SERIE, TEXTE2, plt, sauver

RACINE = Path(__file__).resolve().parents[1]
RES = RACINE / "data" / "resultats"
SEGMENTS = ["Résidentiel", "Agricole", "Entreprise", "Restaurant"]


def x_scenario(tab, nom):
    return tab.loc[[i for i in tab.index if i.startswith("x_")], nom].to_numpy(dtype=float)


# ------------------------------------------------------------ 1. comparatif
def comparatif(tab: pd.DataFrame) -> pd.DataFrame:
    lignes = {
        "PV installé (kWc)": ("kwc", 1, "{:.0f}"), "Batterie (kWh)": ("E_bat_kwh", 1, "{:.0f}"),
        "Production (MWh/an)": ("prod_MWh", 1, "{:.1f}"),
        "Taux d'autoconsommation": ("taux_autoconso", 100, "{:.0f} %"),
        "Taux d'autoproduction": ("taux_autoprod", 100, "{:.1f} %"),
        "Énergie injectée (MWh/an)": ("injecte_MWh", 1, "{:.1f}"),
        "Énergie achetée (MWh/an)": ("achete_MWh", 1, "{:.0f}"),
        "Pic d'injection (kW)": ("pic_injection_kW", 1, "{:.0f}"),
        "CAPEX (k€)": ("capex", 1e-3, "{:.0f}"), "OPEX an 1 (k€)": ("opex_an1", 1e-3, "{:.1f}"),
        "VAN 25 ans (k€)": ("van", 1e-3, "{:+.1f}"), "TRI": ("tri", 100, "{:.1f} %"),
        "Temps de retour (ans)": ("retour_ans", 1, "{:.0f}"), "LCOE (€/kWh)": ("lcoe", 1, "{:.3f}"),
        "CO₂ évité, direct RTE (t/an)": ("co2_evite_direct_t", 1, "{:.1f}"),
        "CO₂ évité, ACV (t/an)": ("co2_evite_acv_t", 1, "{:.1f}"),
        "Part renouvelable locale": ("taux_autoprod", 100, "{:.1f} %"),
    }
    out = {}
    for lab, (cle, f, fmt) in lignes.items():
        out[lab] = {c: (fmt.format(float(tab.loc[cle, c]) * f) if pd.notna(pd.to_numeric(tab.loc[cle, c], errors="coerce")) else "—")
                    for c in tab.columns}
    return pd.DataFrame(out).T


# ------------------------------------------------------------ 2. sensibilité
def variantes(d: Donnees, eco: Eco):
    ve = eco.valeur_evitee
    d_cap = lambda f: replace(d, toits=d.toits.assign(capex_eur_kwc=d.toits.capex_eur_kwc * f))  # noqa: E731
    d_agri = charger("C_agri_estival_2023.csv")
    return {
        "Valeur kWh évité −30 %": (d, eco.avec(valeur_evitee={k: v * 0.7 for k, v in ve.items()})),
        "Valeur kWh évité +30 %": (d, eco.avec(valeur_evitee={k: v * 1.3 for k, v in ve.items()})),
        "Prix surplus 0 €/kWh": (d, eco.avec(prix_surplus=0.0)),
        "Prix surplus 0,08 €/kWh": (d, eco.avec(prix_surplus=0.08)),
        "Taux d'actualisation 2 %": (d, eco.avec(taux=0.02)),
        "Taux d'actualisation 6 %": (d, eco.avec(taux=0.06)),
        "CAPEX PV −15 %": (d_cap(0.85), eco),
        "CAPEX PV +15 %": (d_cap(1.15), eco),
        "Prix électricité +2 %/an": (d, eco.avec(indexation=0.02)),
        "Profil agricole estival": (d_agri, eco),
    }


def sensibilite(d, eco, x_ref):
    base = simuler(d, x_ref, 0, eco)["van"]
    lignes = []
    for nom, (dv, ev) in variantes(d, eco).items():
        x_opt, _ = lp_van(dv, ev)
        r_opt = simuler(dv, x_opt, 0, ev)
        r_fige = simuler(dv, x_ref, 0, ev)
        lignes.append({"variante": nom, "van_3b_fige": r_fige["van"], "delta_van": r_fige["van"] - base,
                       "kwc_optimal": r_opt["kwc"], "van_optimale": r_opt["van"],
                       "autoprod_optimale": r_opt["taux_autoprod"],
                       "toitures": ", ".join(f"{n.replace('ferme_hangar_', 'H')}:{v:.0f}"
                                             for n, v in zip(dv.toits.index, x_opt) if v > 0.5)})
    return pd.DataFrame(lignes), base


def sensibilite_batterie(d, eco):
    lignes = []
    for prix_s in (0.04, 0.0):
        e2 = eco.avec(prix_surplus=prix_s)
        courbe = courbe_van(d, e2, pas=20)
        for cb in (450, 300, 200, 100):
            e3 = e2.avec(capex_bat_kwh=cb)
            bal = balayage_batterie(d, e3, courbe, E_grille=np.arange(0, 301, 25))
            best = bal.loc[bal.van.idxmax()]
            sans = bal[bal.E_bat_kwh == 0].van.max()
            lignes.append({"prix_surplus": prix_s, "capex_bat_eur_kwh": cb,
                           "kwc_opt": best.K_kwc, "E_bat_opt_kwh": best.E_bat_kwh,
                           "van_opt": best.van, "van_meilleure_sans_bat": sans})
    return pd.DataFrame(lignes)


# ------------------------------------------------------------ 3. membres
def membres(d: Donnees, eco: Eco, x, E=0.0):
    h = simuler(d, x, E, eco, horaire=True)["horaire"]
    Ci = d.C_sites
    part_dyn = Ci.div(Ci.sum(axis=1).replace(0, np.nan), axis=0).fillna(0)
    A_dyn = part_dyn.mul(h.a, axis=0)
    # clé statique : part fixe = conso annuelle ; plafonnée par la conso du membre
    cle = Ci.sum() / Ci.sum().sum()
    A_stat = np.minimum(Ci, np.outer(h.P - h.charge + h.decharge, cle.values))
    v = d.sites.segment.map(eco.valeur_evitee)
    out = pd.DataFrame({"segment": d.sites.segment, "conso_kwh": Ci.sum(),
                        "pv_dyn_kwh": A_dyn.sum(), "pv_stat_kwh": A_stat.sum()})
    out["autoprod_dyn"] = out.pv_dyn_kwh / out.conso_kwh
    out["autoprod_stat"] = out.pv_stat_kwh / out.conso_kwh
    out["gain_dyn_eur_an"] = out.pv_dyn_kwh * (v - eco.prix_partage)
    out["gain_stat_eur_an"] = out.pv_stat_kwh * (v - eco.prix_partage)
    # collectivité (clé dynamique)
    r = simuler(d, x, E, eco)
    def van_coll(pp):
        val = pp * h.a.sum() + eco.prix_surplus * h.s.sum()
        return flux(eco, r["capex_pv"], r["kwc"], E, val, val, r["prod_MWh"] * 1000)["van"]
    pps = np.linspace(0.0, 0.2, 401)
    vans = np.array([van_coll(p) for p in pps])
    p_eq = pps[np.argmax(vans >= 0)] if (vans >= 0).any() else np.nan
    coll = {"van_collectivite": van_coll(eco.prix_partage), "prix_partage_equilibre": p_eq,
            "perte_stat_vs_dyn_MWh": (out.pv_dyn_kwh.sum() - out.pv_stat_kwh.sum()) / 1000}
    return out, coll


# ------------------------------------------------------------ figures
def fig_tornade(sens, base):
    s = sens.copy()
    s["groupe"] = s.variante.str.replace(r" [−+]?\d.*$| 0.*$|\s(2|6) %$", "", regex=True)
    s = s.reindex(s.delta_van.abs().sort_values().index)
    fig, ax = plt.subplots(figsize=(8, 4))
    y = np.arange(len(s))
    coul = np.where(s.delta_van >= 0, SERIE[0], SERIE[7])
    ax.barh(y, s.delta_van / 1000, color=coul, height=0.6)
    ax.set_yticks(y, s.variante)
    ax.axvline(0, color=TEXTE2, lw=0.8)
    for yi, dv, k in zip(y, s.delta_van / 1000, s.kwc_optimal):
        ax.annotate(f"optimum : {k:.0f} kWc", (dv, yi), xytext=(4 if dv >= 0 else -4, 0),
                    textcoords="offset points", va="center", ha="left" if dv >= 0 else "right",
                    fontsize=7.5, color=TEXTE2)
    ax.margins(x=0.28)
    ax.set_xlabel(f"variation de la VAN du dimensionnement 3b (k€) — base {base / 1000:+.1f} k€")
    ax.set_title("Sensibilité de la VAN (barres) et de la puissance optimale (étiquettes)")
    ax.grid(axis="y", visible=False)
    sauver(fig, "fig4_tornade_sensibilite")


def fig_membres(m):
    g = m.groupby("segment").agg(n=("conso_kwh", "size"), gain_dyn=("gain_dyn_eur_an", "sum"),
                                 gain_stat=("gain_stat_eur_an", "sum"), conso=("conso_kwh", "sum"),
                                 pv_dyn=("pv_dyn_kwh", "sum"), pv_stat=("pv_stat_kwh", "sum")).reindex(SEGMENTS)
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.4))
    y = np.arange(len(SEGMENTS))
    for ax, (col_d, col_s, titre, f) in zip(axs, [
            ("pv_dyn", "pv_stat", "Taux d'autoproduction par segment (%)", "autoprod"),
            ("gain_dyn", "gain_stat", "Gain annuel moyen par site (€/an)", "gain")]):
        if f == "autoprod":
            vd, vs = g[col_d] / g.conso * 100, g[col_s] / g.conso * 100
        else:
            vd, vs = g[col_d] / g.n, g[col_s] / g.n
        ax.barh(y - 0.18, vd, height=0.34, color=SERIE[0], label="clé dynamique")
        ax.barh(y + 0.18, vs, height=0.34, color=SERIE[2], label="clé statique")
        for yi, a, b in zip(y, vd, vs):
            ax.annotate(f"{a:.0f}", (a, yi - 0.18), xytext=(3, 0), textcoords="offset points", va="center", fontsize=8)
            ax.annotate(f"{b:.0f}", (b, yi + 0.18), xytext=(3, 0), textcoords="offset points", va="center", fontsize=8)
        ax.set_yticks(y, SEGMENTS)
        ax.invert_yaxis()
        ax.set_title(titre)
        ax.grid(axis="y", visible=False)
    axs[0].legend(loc="upper center", bbox_to_anchor=(1.1, -0.1), ncol=2)
    sauver(fig, "fig4_membres")


def fig_comparatif(tab):
    noms = {"3a_reference": "3a référence", "3b_optimum_sans_stockage": "3b optimum",
            "3c_bis_meilleure_avec_batterie>0": "3c avec batterie"}
    kpis = [("taux_autoconso", "Autoconsommation (%)", 100), ("taux_autoprod", "Autoproduction (%)", 100),
            ("van", "VAN 25 ans (k€)", 1e-3), ("lcoe", "LCOE (c€/kWh)", 100)]
    fig, axs = plt.subplots(1, 4, figsize=(11, 2.8))
    for ax, (cle, titre, f) in zip(axs, kpis):
        vals = [float(tab.loc[cle, n]) * f for n in noms]
        ax.bar(list(noms.values()), vals, color=[SERIE[1], SERIE[2], SERIE[6]], width=0.6)
        for i, v in enumerate(vals):
            ax.annotate(f"{v:.1f}", (i, v), xytext=(0, 3 if v >= 0 else -11), textcoords="offset points",
                        ha="center", fontsize=8)
        ax.axhline(0, color=TEXTE2, lw=0.8)
        ax.set_title(titre)
        ax.tick_params(axis="x", labelsize=7.5, labelrotation=20)
        ax.grid(axis="x", visible=False)
    sauver(fig, "fig4_comparatif_kpi")


def main():
    eco, d = Eco(), charger()
    tab = pd.read_csv(RES / "scenarios.csv", index_col=0)
    tabn = tab.drop(index=["budget_ok"], errors="ignore").apply(pd.to_numeric, errors="coerce")
    comp = comparatif(tabn)
    comp.to_csv(RES / "comparatif_kpi.csv", encoding="utf-8-sig")
    (RES / "comparatif_kpi.md").write_text(comp.to_markdown(), encoding="utf-8")
    fig_comparatif(tabn)
    print(comp.to_string())

    x_b = x_scenario(tabn, "3b_optimum_sans_stockage")
    sens, base = sensibilite(d, eco, x_b)
    sens.to_csv(RES / "sensibilite.csv", index=False)
    fig_tornade(sens, base)
    print(sens.round(3).to_string())

    sb = sensibilite_batterie(d, eco)
    sb.to_csv(RES / "sensibilite_batterie.csv", index=False)
    print(sb.round(0).to_string())

    m, coll = membres(d, eco, x_b)
    m.to_csv(RES / "membres.csv")
    pd.Series(coll).to_csv(RES / "collectivite.csv")
    fig_membres(m)
    seg = m.groupby("segment")[["conso_kwh", "pv_dyn_kwh", "pv_stat_kwh", "gain_dyn_eur_an", "gain_stat_eur_an"]].sum()
    seg["n"] = m.groupby("segment").size()
    print(seg.round(0).to_string())
    print(coll)


if __name__ == "__main__":
    main()

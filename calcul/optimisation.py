"""
Étape 3 — Les trois dimensionnements.

3a  Référence empirique : « couvrir le talon diurne d'été ».
    talon = 10e centile de la consommation CER entre 10 h et 16 h (juin–août) ;
    puissance crête visée K = talon / pic de production spécifique (kW/kWc) ;
    placement : toitures publiques d'abord (mairie, camping), puis le hangar
    le mieux orienté.
3b  Optimum sans stockage : programmation linéaire (scipy/HiGHS)
      max VAN(x, a) = Σ_i x_i [−c_i(1 + opex%·Σd_n) − ond·d_13 + v_s·E_i·D]
                      + D · Σ_t (w_t − v_s) a_t − frais_gestion·Σd_n
      s.c. a_t ≤ Σ_i x_i p_i(t) ; 0 ≤ a_t ≤ C_t ; 0 ≤ x_i ≤ x_i_max ; Σ c_i x_i ≤ budget
    (D = Σ_n (1−δ)^(n−1)/(1+r)^n ; linéarisation exacte de min(P, C)).
    + courbe VAN(kWc) : même LP avec Σ x_i = K imposé, K balayé.
    La VAN est ensuite RE-ÉVALUÉE par la fonction de simulation (même modèle).
3c  Optimum avec stockage : balayage 2D (kWc × kWh) ; pour chaque K, la
    répartition entre toitures est celle de l'optimum LP à K donné.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.optimize import linprog

from economie import Eco
from simulation import Donnees, charger, simuler

RACINE = Path(__file__).resolve().parents[1]
OUT = RACINE / "data" / "resultats"
OUT.mkdir(parents=True, exist_ok=True)
TZ = "Europe/Paris"


# ---------------------------------------------------------------- 3a
def scenario_reference(d: Donnees) -> tuple[np.ndarray, dict]:
    loc = d.C_sites.index.tz_convert(TZ)
    masque = loc.month.isin([6, 7, 8]) & (loc.hour >= 10) & (loc.hour < 16)
    talon = float(np.quantile(d.C[masque], 0.10))
    pic_spec = float(d.p.max().mean())                  # kW crête produits par kWc
    K = talon / pic_spec
    ordre = ["mairie", "camping"] + list(
        d.p.drop(columns=["mairie", "camping"], errors="ignore").sum().sort_values(ascending=False).index)
    x = pd.Series(0.0, index=d.toits.index)
    reste = K
    for t in ordre:
        if t in x.index and reste > 0:
            x[t] = min(d.toits.x_max_kwc[t], reste)
            reste -= x[t]
    return x.to_numpy(), {"talon_diurne_ete_kW": talon, "pic_specifique_kW_kWc": pic_spec, "K_vise_kWc": K}


# ---------------------------------------------------------------- 3b
def lp_van(d: Donnees, eco: Eco, K: float | None = None, budget: bool = True):
    """Résout le LP ; renvoie (x optimal, VAN du LP) ou (None, None) si infaisable."""
    n_t, n_i = d.p.shape
    a_n = eco.actu()
    D = (eco.facteur_prod() * a_n).sum()
    S = a_n.sum()
    d13 = a_n[eco.annee_onduleur - 1]
    c = d.toits.capex_eur_kwc.to_numpy()
    E = d.p.sum().to_numpy()
    w = d.w(eco)
    coef_x = -c * (1 + eco.opex_pv_pct * S) - eco.onduleur_eur_kwc * d13 + eco.prix_surplus * E * D
    coef_a = D * (w - eco.prix_surplus)
    obj = -np.r_[coef_x, coef_a]                      # linprog minimise
    # a_t − Σ_i p_it x_i ≤ 0
    A1 = sparse.hstack([sparse.csr_matrix(-d.p.to_numpy()), sparse.eye(n_t)])
    lignes, bornes = [A1], [np.zeros(n_t)]
    if budget:
        lignes.append(sparse.csr_matrix(np.r_[c, np.zeros(n_t)]))
        bornes.append([eco.budget])
    A_eq = b_eq = None
    if K is not None:
        A_eq = sparse.csr_matrix(np.r_[np.ones(n_i), np.zeros(n_t)])
        b_eq = [K]
    bnds = [(0, xm) for xm in d.toits.x_max_kwc] + [(0, ct) for ct in d.C]
    r = linprog(obj, A_ub=sparse.vstack(lignes), b_ub=np.concatenate(bornes),
                A_eq=A_eq, b_eq=b_eq, bounds=bnds, method="highs")
    if r.status != 0:
        return None, None
    frais = eco.frais_gestion_an * S
    return r.x[:n_i], -r.fun - frais


def courbe_van(d: Donnees, eco: Eco, pas: float = 10.0, K_extra=()) -> pd.DataFrame:
    Ks = np.unique(np.r_[np.arange(0, d.toits.x_max_kwc.sum() + 1e-6, pas),
                         d.toits.x_max_kwc.sum(), np.round(K_extra, 2)])
    lignes = []
    for K in Ks:
        x, _ = lp_van(d, eco, K=K, budget=True)
        if x is None:
            continue
        r = simuler(d, x, 0, eco)
        lignes.append({"K_kwc": K, **{f"x_{n}": v for n, v in zip(d.toits.index, x)},
                       **{k: r[k] for k in ("van", "capex", "taux_autoconso", "taux_autoprod",
                                            "injecte_MWh", "lcoe")}})
    return pd.DataFrame(lignes)


# ---------------------------------------------------------------- 3c
def balayage_batterie(d: Donnees, eco: Eco, courbe: pd.DataFrame,
                      E_grille=np.arange(0, 401, 25)) -> pd.DataFrame:
    xcols = [c for c in courbe.columns if c.startswith("x_")]
    lignes = []
    for _, ligne in courbe.iterrows():
        x = ligne[xcols].to_numpy(dtype=float)
        for E in E_grille:
            r = simuler(d, x, E, eco)
            lignes.append({"K_kwc": ligne.K_kwc, "E_bat_kwh": E, "van": r["van"],
                           "capex": r["capex"], "taux_autoprod": r["taux_autoprod"],
                           "taux_autoconso": r["taux_autoconso"], "budget_ok": r["budget_ok"],
                           "budget_total_ok": r["capex"] <= eco.budget})
    return pd.DataFrame(lignes)


def optimum_batterie(bal: pd.DataFrame, courbe: pd.DataFrame, cle_budget="budget_ok"):
    ok = bal[bal[cle_budget]]
    best = ok.loc[ok.van.idxmax()]
    xcols = [c for c in courbe.columns if c.startswith("x_")]
    x = courbe.loc[courbe.K_kwc == best.K_kwc, xcols].iloc[0].to_numpy(dtype=float)
    return x, float(best.E_bat_kwh)


def main(eco: Eco | None = None, d: Donnees | None = None, verbose=True):
    eco = eco or Eco()
    d = d or charger()
    res = {}
    # 3a
    x_a, info_a = scenario_reference(d)
    res["3a_reference"] = (x_a, 0.0)
    # 3b
    x_b, van_lp = lp_van(d, eco)
    res["3b_optimum_sans_stockage"] = (x_b, 0.0)
    courbe = courbe_van(d, eco, K_extra=[x_b.sum()])
    # 3c
    bal = balayage_batterie(d, eco, courbe)
    x_c, E_c = optimum_batterie(bal, courbe)
    res["3c_optimum_avec_stockage"] = (x_c, E_c)
    # Variante 3c : on force une batterie (meilleure combinaison avec E > 0)
    bal_pos = bal[bal.E_bat_kwh > 0]
    x_c2, E_c2 = optimum_batterie(bal_pos, courbe)
    res["3c_bis_meilleure_avec_batterie>0"] = (x_c2, E_c2)

    tab = {}
    for nom, (x, E) in res.items():
        r = simuler(d, x, E, eco)
        tab[nom] = {**{f"x_{n}": v for n, v in zip(d.toits.index, x)}, **r}
    tab = pd.DataFrame(tab)
    tab.to_csv(OUT / "scenarios.csv")
    courbe.to_csv(OUT / "courbe_van_kwc.csv", index=False)
    bal.to_csv(OUT / "balayage_batterie.csv", index=False)
    pd.Series({**info_a, "van_lp_3b": van_lp}).to_csv(OUT / "info_3a_3b.csv")
    if verbose:
        print(f"3a : talon diurne été = {info_a['talon_diurne_ete_kW']:.1f} kW -> "
              f"{info_a['K_vise_kWc']:.1f} kWc visés ; VAN LP 3b = {van_lp:,.0f} €")
        cles = ["kwc", "E_bat_kwh", "prod_MWh", "taux_autoconso", "taux_autoprod", "injecte_MWh",
                "capex", "van", "tri", "retour_ans", "lcoe", "co2_evite_direct_t"]
        print(tab.loc[[i for i in tab.index if i.startswith("x_")] + cles].to_string())
    return d, eco, tab, courbe, bal, info_a


if __name__ == "__main__":
    main()

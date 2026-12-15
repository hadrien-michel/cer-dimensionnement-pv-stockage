"""
Étape 3 — FONCTION UNIQUE de simulation, réutilisée pour les 3 scénarios.

Entrées : x (kWc par toiture), E_bat (kWh, 0 = sans stockage), paramètres Eco.
Sorties : flux horaires + KPIs techniques, économiques et environnementaux.

Bilan horaire (autoconsommation collective, clé dynamique au prorata) :
  sans batterie : a = min(P, C) ; s = P − a ; g = C − a
  avec batterie (règle simple) :
    surplus  -> charge  (puissance ≤ P_bat = 0,5·E_bat ; SOC ≤ 90 %)
    déficit  -> décharge (puissance ≤ P_bat ; SOC ≥ 10 %)
    rendement aller-retour 90 % (√0,9 à la charge et à la décharge)
  Paramètres d'après Monforti et al. (2020).

Valorisation horaire : un kWh autoconsommé à l'heure t est réparti entre les
membres au prorata de leur consommation C_i(t)/C(t) et valorisé au coût évité
de leur segment -> valeur moyenne w(t) = Σ_i C_i(t)·v_seg(i) / C(t).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from economie import Eco, flux

RACINE = Path(__file__).resolve().parents[1]
DATA = RACINE / "data"

SOC_MIN, SOC_MAX, RDT_AR, RATIO_P_E = 0.10, 0.90, 0.90, 0.5


@dataclass
class Donnees:
    C_sites: pd.DataFrame        # kWh, 8760 × sites
    sites: pd.DataFrame          # segment par site
    p: pd.DataFrame              # kWh/kWc, 8760 × toitures
    toits: pd.DataFrame          # x_max, capex_eur_kwc
    co2: pd.Series               # gCO2/kWh réseau (direct, RTE)

    @property
    def C(self) -> np.ndarray:
        return self.C_sites.sum(axis=1).to_numpy()

    def w(self, eco: Eco) -> np.ndarray:
        """Valeur évitée moyenne (€/kWh) à chaque heure."""
        v = self.sites.segment.map(eco.valeur_evitee).reindex(self.C_sites.columns).to_numpy()
        C = self.C
        return (self.C_sites.to_numpy() @ v) / np.where(C > 0, C, 1)


def charger(fichier_C: str = "C_sites_2023.csv") -> Donnees:
    lire = lambda f: pd.read_csv(f, index_col=0, parse_dates=True)  # noqa: E731
    C = lire(DATA / "charges" / fichier_C)
    sites = pd.read_csv(DATA / "charges" / "sites.csv", index_col=0)
    toits = pd.read_csv(DATA / "pv" / "toitures_retenues.csv", index_col=0)
    p = lire(DATA / "pv" / "p_2023.csv")[toits.index]
    co2 = lire(DATA / "co2" / "taux_co2_2023.csv").iloc[:, 0]
    return Donnees(C, sites, p, toits, co2)


def batterie(P: np.ndarray, C: np.ndarray, E: float):
    """Gestion « charge sur surplus / décharge sur déficit ». Renvoie a, s, g, ch, dch, soc."""
    n = len(P)
    ch, dch, soc = np.zeros(n), np.zeros(n), np.zeros(n)
    if E <= 0:
        a = np.minimum(P, C)
        return a, P - a, C - a, ch, dch, soc
    eta = np.sqrt(RDT_AR)
    Pmax = RATIO_P_E * E
    e = SOC_MIN * E                        # démarrage batterie vide
    Emin, Emax = SOC_MIN * E, SOC_MAX * E
    net = P - C
    for t in range(n):
        if net[t] > 0:
            c = min(net[t], Pmax, (Emax - e) / eta)
            e += c * eta
            ch[t] = c
        elif net[t] < 0:
            d = min(-net[t], Pmax, (e - Emin) * eta)
            e -= d / eta
            dch[t] = d
        soc[t] = e / E
    direct = np.minimum(P, C)
    a = direct + dch                       # consommation couverte par le PV (direct + via batterie)
    s = P - direct - ch
    g = C - a
    return a, s, g, ch, dch, soc


def simuler(d: Donnees, x, E_bat: float = 0.0, eco: Eco | None = None,
            horaire: bool = False) -> dict:
    eco = eco or Eco()
    x = np.asarray(x, dtype=float)
    P = d.p.to_numpy() @ x
    C = d.C
    w = d.w(eco)
    a, s, g, ch, dch, soc = batterie(P, C, E_bat)
    a0 = np.minimum(P, C)
    val = (w * a).sum() + eco.prix_surplus * s.sum()
    val0 = (w * a0).sum() + eco.prix_surplus * (P - a0).sum()
    kwc = x.sum()
    capex_pv = float(x @ d.toits.capex_eur_kwc.to_numpy())
    eco_res = flux(eco, capex_pv, kwc, E_bat, val, val0, P.sum())
    co2_direct = (a * d.co2.to_numpy()).sum() / 1e6        # tCO2 / an (émissions directes)
    res = {
        "kwc": kwc, "E_bat_kwh": E_bat, "prod_MWh": P.sum() / 1000,
        "conso_MWh": C.sum() / 1000, "autoconso_MWh": a.sum() / 1000,
        "injecte_MWh": s.sum() / 1000, "achete_MWh": g.sum() / 1000,
        "taux_autoconso": a.sum() / P.sum() if P.sum() > 0 else np.nan,
        "taux_autoprod": a.sum() / C.sum(),
        "pic_injection_kW": s.max(), "pic_soutirage_kW": g.max(),
        "cycles_bat_an": dch.sum() / ((SOC_MAX - SOC_MIN) * E_bat) if E_bat > 0 else 0.0,
        "valeur_kwh_autoconso": (w * a).sum() / a.sum() if a.sum() > 0 else np.nan,
        "co2_evite_direct_t": co2_direct,
        "co2_evite_acv_t": a.sum() * (eco.co2_reseau_acv - eco.co2_pv_acv) / 1e6,
        **eco_res,
        "budget_ok": (capex_pv + (eco_res["capex_bat"] if eco.budget_inclut_batterie else 0)) <= eco.budget + 1e-6,
    }
    if horaire:
        res["horaire"] = pd.DataFrame({"P": P, "C": C, "a": a, "s": s, "g": g,
                                       "charge": ch, "decharge": dch, "soc": soc,
                                       "w": w}, index=d.C_sites.index)
    return res

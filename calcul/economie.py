"""
Modèle économique : CAPEX, OPEX, VAN, TRI, temps de retour, LCOE.

Les valeurs par défaut sont les hypothèses du projet, décrites dans le README.
Prix constants en euros 2025 (taux d'actualisation
réel), HT sauf mention.

Valeur d'un kWh autoconsommé (« partagé ») = coût évité par le membre qui le
consomme : part énergie + taxes évitables de sa facture (le TURPE spécifique
à l'autoconsommation collective et une partie des taxes restent dus).
  résidentiel 0,15 €/kWh (TTC, TRVE base 2025 ≈ 0,195–0,20 €/kWh TTC)
  professionnels (fermes, restaurant) 0,12 €/kWh HT
  entreprise (C4, 36–250 kVA) 0,10 €/kWh HT
La VAN « CER » (critère d'optimisation) agrège collectivité + membres ; le prix
interne de partage `prix_partage` ne fait que répartir cette valeur.
"""
from __future__ import annotations

import sys as _sys
for _flux in (_sys.stdout, _sys.stderr):  # console Windows : forcer l'UTF-8 (accents, ≈, ₂, −)
    try:
        _flux.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from dataclasses import dataclass, field, replace

import numpy as np
from scipy.optimize import brentq


@dataclass
class Eco:
    duree: int = 25                      # ans
    taux: float = 0.04                   # taux d'actualisation réel
    valeur_evitee: dict = field(default_factory=lambda: {
        "Résidentiel": 0.15, "Agricole": 0.12, "Restaurant": 0.12, "Entreprise": 0.10})
    prix_partage: float = 0.10           # €/kWh payé par les membres à la collectivité
    prix_surplus: float = 0.04           # €/kWh injecté (vente du surplus)
    indexation: float = 0.0              # dérive annuelle réelle des prix de l'électricité
    degr_pv: float = 0.005               # perte de production / an
    opex_pv_pct: float = 0.015           # O&M + assurance + suivi, % CAPEX / an
    onduleur_eur_kwc: float = 100.0      # remplacement des onduleurs
    annee_onduleur: int = 13
    frais_gestion_an: float = 2000.0     # PMO, comptage, gestion de la clé (€/an)
    capex_bat_kwh: float = 450.0         # €/kWh installé (Li-ion, onduleur inclus)
    opex_bat_pct: float = 0.01
    annee_remplacement_bat: int = 12
    remplacement_bat_pct: float = 0.6    # coût du remplacement / coût initial
    fade_bat: float = 0.02               # perte de capacité / an (réinitialisée au remplacement)
    budget: float = 450_000.0
    budget_inclut_batterie: bool = False  # le budget de 450 k€ porte sur le PV seul
    co2_pv_acv: float = 30.0             # gCO2/kWh, ACV du PV (ordre de grandeur)
    co2_reseau_acv: float = 52.0         # gCO2/kWh, mix moyen consommé en ACV (ordre de grandeur)

    def avec(self, **kw) -> "Eco":
        return replace(self, **kw)

    # facteurs actualisés ------------------------------------------------
    def annees(self):
        return np.arange(1, self.duree + 1)

    def actu(self):
        return (1 + self.taux) ** -self.annees()

    def facteur_prod(self):
        n = self.annees()
        return (1 - self.degr_pv) ** (n - 1) * (1 + self.indexation) ** (n - 1)

    def facteur_bat(self):
        n = self.annees()
        age = (n - 1) % self.annee_remplacement_bat
        return (1 - self.fade_bat) ** age


def flux(eco: Eco, capex_pv: float, kwc: float, E_bat: float,
         valeur_an1: float, valeur_an1_sans_bat: float, prod_an1: float) -> dict:
    """
    Flux annuels de la CER (collectivité + membres).
    valeur_an1 : recettes année 1 (autoconsommation valorisée + surplus vendu),
    valeur_an1_sans_bat : idem sans batterie (pour dégrader la seule part batterie).
    """
    n = eco.annees()
    gain_bat = (valeur_an1 - valeur_an1_sans_bat) * eco.facteur_bat()
    recettes = (valeur_an1_sans_bat + gain_bat) * eco.facteur_prod()
    capex_bat = E_bat * eco.capex_bat_kwh
    couts = np.full(len(n), eco.opex_pv_pct * capex_pv + eco.opex_bat_pct * capex_bat
                    + (eco.frais_gestion_an if kwc > 0 else 0.0))
    couts[n == eco.annee_onduleur] += eco.onduleur_eur_kwc * kwc
    couts[(n % eco.annee_remplacement_bat == 0) & (n < eco.duree)] += \
        eco.remplacement_bat_pct * capex_bat
    capex = capex_pv + capex_bat
    net = recettes - couts
    a = eco.actu()
    van = -capex + (net * a).sum()
    cumul = -capex + np.cumsum(net)
    retour = int(n[np.argmax(cumul >= 0)]) if (cumul >= 0).any() else None
    try:
        tri = brentq(lambda r: -capex + (net * (1 + r) ** -n).sum(), -0.5, 1.0) if capex > 0 else None
    except ValueError:
        tri = None
    prod = prod_an1 * (1 - eco.degr_pv) ** (n - 1)
    lcoe = (capex + (couts * a).sum()) / (prod * a).sum() if prod_an1 > 0 else np.nan
    return {"capex": capex, "capex_pv": capex_pv, "capex_bat": capex_bat,
            "opex_an1": couts[0], "recettes_an1": recettes[0], "van": van, "tri": tri,
            "retour_ans": retour, "lcoe": lcoe}

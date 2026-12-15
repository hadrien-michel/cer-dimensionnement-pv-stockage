"""
Étape 4 — Intensité carbone horaire du réseau français (RTE éCO2mix).

Source : ODRÉ (Open Data Réseaux Énergies), jeu « eco2mix-national-cons-def »
         https://odre.opendatasoft.com/explore/dataset/eco2mix-national-cons-def
Champ  : taux_co2 (gCO2/kWh) = émissions DIRECTES de la production française
         (hors analyse de cycle de vie, hors imports), pas de 15 min.
Sortie : data/co2/taux_co2_2023.csv (8 760 h, UTC, gCO2/kWh)
"""
import io

import pandas as pd

from commun import ANNEE, DATA, INDEX_HORAIRE, http_get

API = ("https://odre.opendatasoft.com/api/explore/v2.1/catalog/datasets/"
       "eco2mix-national-cons-def/exports/csv")

if __name__ == "__main__":
    r = http_get(API, {"select": "date_heure,taux_co2", "delimiter": ";",
                       "where": f"date_heure>='{ANNEE}-01-01T00:00:00Z' and "
                                f"date_heure<'{ANNEE + 1}-01-01T00:00:00Z'"})
    df = pd.read_csv(io.StringIO(r.text), sep=";")
    s = df.assign(t=pd.to_datetime(df.date_heure, utc=True)).set_index("t").taux_co2.sort_index()
    h = s.resample("h").mean().reindex(INDEX_HORAIRE).interpolate()
    (DATA / "co2").mkdir(exist_ok=True)
    h.rename("gco2_kwh").to_csv(DATA / "co2" / f"taux_co2_{ANNEE}.csv")
    print(f"RTE éCO2mix {ANNEE} : moyenne {h.mean():.1f} gCO2/kWh -> data/co2/taux_co2_{ANNEE}.csv")

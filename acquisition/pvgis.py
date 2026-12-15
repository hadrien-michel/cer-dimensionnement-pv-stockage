"""
Étape 2.2 — Productible PV horaire par toiture via l'API PVGIS (JRC).

API : https://re.jrc.ec.europa.eu/api/v5_3/seriescalc  (libre, sans clé,
      limite ≈ 30 requêtes/s par IP). Doc :
      https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis/getting-started-pvgis/api-non-interactive-service_en

Pour chaque toiture de data/toitures/toitures.csv (a_retenir = True), on
demande la série horaire 2023 d'un système de 1 kWc :
    peakpower=1, loss=14 %, crystSi, montage "building" (intégré/surimposé),
    horizon calculé par PVGIS à partir du MNT (ombrages lointains — relief de
    la vallée — inclus ; ombrages proches NON inclus).
On obtient p_i(t) en kWh/kWc pour chaque heure -> modèle P(t) = Σ x_i·p_i(t).

Horodatage PVGIS : "20230101:1210" = heure UTC, valeur moyenne sur l'heure
12:00–13:00 (le ":10" est l'instant de calcul de la position du soleil).
-> converti en index UTC "début d'heure", identique aux profils Enedis.

Sorties (data/pvgis/) :
  - p_kwh_par_kwc_<annee>.csv   : 8 760 × n toitures (kWh/kWc/h)
  - meteo_<annee>.csv           : G(i), T2m, vent pour la 1re toiture
  - resume_<annee>.csv          : productible annuel kWh/kWc par toiture
  - json/<toiture>.json          : réponses brutes (traçabilité)
"""
from __future__ import annotations

import json
import time

import pandas as pd

from commun import ANNEE, DOSSIERS, INDEX_HORAIRE, LAT_MAIRIE, LON_MAIRIE, http_get

API = "https://re.jrc.ec.europa.eu/api/v5_3/seriescalc"
PERTES = 14  # %

# Toitures par défaut si data/toitures/toitures.csv n'existe pas encore
TOITURES_DEFAUT = pd.DataFrame([
    {"nom": "sud_30deg_reference", "lat": LAT_MAIRIE, "lon": LON_MAIRIE,
     "inclinaison_deg": 30, "aspect_pvgis_deg": 0, "a_retenir": True},
])


def serie_pvgis(lat: float, lon: float, inclinaison: float, aspect: float,
                annee: int = ANNEE, pertes: float = PERTES,
                montage: str = "building") -> tuple[pd.DataFrame, dict]:
    params = {
        "lat": lat, "lon": lon, "peakpower": 1, "loss": pertes,
        "angle": inclinaison, "aspect": aspect, "pvcalculation": 1,
        "pvtechchoice": "crystSi", "mountingplace": montage,
        "usehorizon": 1, "startyear": annee, "endyear": annee,
        "components": 0, "outputformat": "json",
    }
    js = http_get(API, params, timeout=120).json()
    h = pd.DataFrame(js["outputs"]["hourly"])
    t = pd.to_datetime(h["time"], format="%Y%m%d:%H%M", utc=True).dt.floor("h")
    h = h.drop(columns="time").set_index(t)
    h["p_kwh_kwc"] = h["P"] / 1000.0            # W pour 1 kWc -> kWh sur l'heure
    return h.reindex(INDEX_HORAIRE), js


def lire_toitures() -> pd.DataFrame:
    f = DOSSIERS["toitures"] / "toitures.csv"
    if not f.exists():
        print("  toitures.csv absent -> toiture de référence uniquement "
              "(lancer d'abord ign_toitures.py)")
        return TOITURES_DEFAUT
    df = pd.read_csv(f)
    return df[df["a_retenir"].astype(str).str.lower().isin(["true", "1", "oui"])]


def main(annee: int = ANNEE) -> pd.DataFrame:
    d = DOSSIERS["pvgis"]
    (d / "json").mkdir(exist_ok=True)
    toits = lire_toitures()
    series, resume, meteo = {}, [], None
    for _, t in toits.iterrows():
        print(f"PVGIS : {t.nom} (incl. {t.inclinaison_deg}°, azimut {t.aspect_pvgis_deg}°)")
        h, js = serie_pvgis(t.lat, t.lon, t.inclinaison_deg, t.aspect_pvgis_deg, annee)
        (d / "json" / f"{t.nom}.json").write_text(json.dumps(js), encoding="utf-8")
        series[t.nom] = h["p_kwh_kwc"]
        if meteo is None:
            meteo = h[["G(i)", "T2m", "WS10m", "H_sun"]]
        resume.append({"nom": t.nom, "productible_kwh_kwc": round(h.p_kwh_kwc.sum(), 1),
                       "pic_kw_par_kwc": round(h.p_kwh_kwc.max(), 3),
                       "base_meteo": js["inputs"]["meteo_data"]["radiation_db"]})
        time.sleep(0.2)   # politesse envers l'API
    p = pd.DataFrame(series)
    p.index.name = "horodate_utc"
    p.to_csv(d / f"p_kwh_par_kwc_{annee}.csv")
    meteo.to_csv(d / f"meteo_{annee}.csv")
    res = pd.DataFrame(resume)
    res.to_csv(d / f"resume_{annee}.csv", index=False)
    print(res.to_string(index=False))
    print(f"-> {d / f'p_kwh_par_kwc_{annee}.csv'}")
    return p


if __name__ == "__main__":
    main()

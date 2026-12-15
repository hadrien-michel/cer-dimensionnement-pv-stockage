"""
Étape 2.1 — Pré-inventaire des TOITURES à partir des données IGN (Géoportail).

Remplace l'usage manuel de Google Earth / Google Maps / Mappy (non scriptables
sans clé d'API) par les services ouverts de la Géoplateforme IGN :
  - géocodage des POI (mairie, camping) :
        https://data.geopf.fr/geocodage/search?index=poi
  - emprises des bâtiments BD TOPO® (WFS, sans clé) :
        https://data.geopf.fr/wfs/ows  couche BDTOPO_V3:batiment
    attributs utiles : nature (Eglise, Industriel/agricole…), usage_1
    (Agricole, Résidentiel…), hauteur, altitude du toit…

Ce que le script estime pour chaque bâtiment :
  - surface d'emprise au sol (m²), centroïde (lat, lon) ;
  - axe long du bâtiment (ACP des sommets) -> on suppose une toiture à 2 pans
    de faîtage parallèle à l'axe long : pans orientés perpendiculairement ;
    on retient le pan le plus proche du sud (azimut PVGIS : 0 = sud,
    −90 = est, +90 = ouest) ;
  - x_max (kWc) = emprise/2 (un pan) / cos(inclinaison) × taux d'utilisation
                  / densité (m²/kWc).
    Hypothèses par défaut : inclinaison 20° (tuiles, Drôme), 10° pour les
    hangars ; taux d'utilisation 0,7 ; 5,5 m²/kWc.

L'église est repérée comme le bâtiment BD TOPO de nature « Eglise » le plus
proche de la mairie. Les hangars agricoles (usage « Agricole », > 150 m²) sont
listés comme candidats « ferme ». Le fichier toitures.csv est ensuite lu par pvgis.py.

Sorties (data/toitures/) :
  - batiments_bdtopo.geojson : tous les bâtiments de la zone (brut IGN)
  - batiments_bdtopo.csv     : tableau avec surfaces/orientations calculées
  - toitures.csv             : toitures candidates (mairie, camping, église, hangars)
"""
from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd

from commun import DOSSIERS, LAT_MAIRIE, LON_MAIRIE, http_get

GEOCODAGE = "https://data.geopf.fr/geocodage/search"
WFS = "https://data.geopf.fr/wfs/ows"

DENSITE_M2_PAR_KWC = 5.5
TAUX_UTILE = 0.7
INCLINAISON_DEFAUT = 20.0
INCLINAISON_HANGAR = 10.0
R_TERRE = 6_371_000.0


def geocoder_poi(requete: str, categorie: str | None = None) -> tuple[float, float] | None:
    r = http_get(GEOCODAGE, {"q": requete, "index": "poi", "limit": 10,
                             "citycode": "26060"}).json()
    for f in r.get("features", []):
        cats = f["properties"].get("category", [])
        if categorie is None or categorie in cats:
            lon, lat = f["geometry"]["coordinates"]
            return lat, lon
    return None


def batiments_bdtopo(lat: float, lon: float, demi_cote_m: float = 1500) -> dict:
    """GeoJSON (WGS84) des bâtiments BD TOPO dans un carré centré sur (lat, lon)."""
    dlat = demi_cote_m / R_TERRE * 180 / math.pi
    dlon = dlat / math.cos(math.radians(lat))
    params = {
        "SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature",
        "TYPENAMES": "BDTOPO_V3:batiment", "OUTPUTFORMAT": "application/json",
        "SRSNAME": "EPSG:4326", "COUNT": 5000,
        # CRS:84 => ordre lon,lat (EPSG:4326 en WFS 2.0 attend lat,lon)
        "BBOX": f"{lon - dlon},{lat - dlat},{lon + dlon},{lat + dlat},CRS:84",
    }
    return http_get(WFS, params, timeout=180).json()


def _anneau_ext_metres(geom: dict, lat0: float, lon0: float) -> np.ndarray:
    """Plus grand anneau extérieur, projeté en mètres (équirectangulaire local)."""
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    best = None
    for poly in polys:
        pts = np.array([[c[0], c[1]] for c in poly[0]])
        x = np.radians(pts[:, 0] - lon0) * R_TERRE * math.cos(math.radians(lat0))
        y = np.radians(pts[:, 1] - lat0) * R_TERRE
        xy = np.c_[x, y]
        a = _aire(xy)
        if best is None or a > best[0]:
            best = (a, xy)
    return best[1]


def _aire(xy: np.ndarray) -> float:
    x, y = xy[:, 0], xy[:, 1]
    return 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def _azimut_axe_long(xy: np.ndarray) -> tuple[float, float]:
    """Azimut (° depuis le nord, 0–180) de l'axe long et élongation (λ1/λ2)."""
    c = xy[:-1] - xy[:-1].mean(axis=0)
    vals, vecs = np.linalg.eigh(np.cov(c.T))
    vx, vy = vecs[:, 1]                         # vecteur propre principal
    az = math.degrees(math.atan2(vx, vy)) % 180
    elong = float(np.sqrt(vals[1] / max(vals[0], 1e-9)))
    return az, elong


def analyser(gj: dict) -> pd.DataFrame:
    lignes = []
    for f in gj["features"]:
        p = f["properties"]
        xy = _anneau_ext_metres(f["geometry"], LAT_MAIRIE, LON_MAIRIE)
        cx, cy = xy[:-1].mean(axis=0)
        lat = LAT_MAIRIE + math.degrees(cy / R_TERRE)
        lon = LON_MAIRIE + math.degrees(cx / (R_TERRE * math.cos(math.radians(LAT_MAIRIE))))
        az_axe, elong = _azimut_axe_long(xy)
        # pans perpendiculaires à l'axe long : az_axe ± 90 ; on garde le plus au sud
        pans = [(az_axe + 90) % 360, (az_axe + 270) % 360]
        az_pan = min(pans, key=lambda a: abs(((a - 180) + 180) % 360 - 180))
        lignes.append({
            "cleabs": p.get("cleabs"), "nature": p.get("nature"), "usage_1": p.get("usage_1"),
            "hauteur_m": p.get("hauteur"), "lat": round(lat, 6), "lon": round(lon, 6),
            "emprise_m2": round(_aire(xy), 1), "azimut_axe_deg": round(az_axe, 1),
            "elongation": round(elong, 2),
            "azimut_pan_sud_nord0": round(az_pan, 1),
            "aspect_pvgis": round(az_pan - 180, 1),       # 0 = sud, −90 = est
            "dist_mairie_m": round(math.hypot(cx, cy), 1),
        })
    return pd.DataFrame(lignes)


def _plus_proche(df: pd.DataFrame, lat: float, lon: float) -> pd.Series:
    d = np.hypot((df.lat - lat) * 111_000, (df.lon - lon) * 111_000 * math.cos(math.radians(lat)))
    return df.loc[d.idxmin()]


def toitures_candidates(df: pd.DataFrame) -> pd.DataFrame:
    cands = []
    poi_mairie = (LAT_MAIRIE, LON_MAIRIE)
    poi_camping = geocoder_poi("Camping Bouvières", "camping")
    for nom, poi in (("mairie", poi_mairie), ("camping", poi_camping)):
        if poi is None:
            print(f"  ! POI '{nom}' introuvable : à saisir à la main")
            continue
        b = _plus_proche(df, *poi)
        cands.append((nom, b, INCLINAISON_DEFAUT,
                      "bâtiment BD TOPO le plus proche du point d'intérêt"))
    eglises = df[df.nature.isin(["Eglise", "Chapelle"])]
    if len(eglises):
        b = eglises.loc[eglises.dist_mairie_m.idxmin()]
        cands.append(("eglise", b, INCLINAISON_DEFAUT,
                      "exclue : contraintes patrimoniales"))
    hangars = df[(df.usage_1 == "Agricole") & (df.emprise_m2 > 150)].nlargest(6, "emprise_m2")
    for k, (_, b) in enumerate(hangars.iterrows(), 1):
        cands.append((f"ferme_hangar_{k}", b, INCLINAISON_HANGAR,
                      "hangar agricole"))
    out = []
    for nom, b, incl, rq in cands:
        s_pan = b.emprise_m2 / 2 / math.cos(math.radians(incl))
        out.append({
            "nom": nom, "cleabs": b.cleabs, "lat": b.lat, "lon": b.lon,
            "nature": b.nature, "usage_1": b.usage_1, "emprise_m2": b.emprise_m2,
            "inclinaison_deg": incl, "aspect_pvgis_deg": b.aspect_pvgis,
            "surface_pan_m2": round(s_pan, 1), "taux_utile": TAUX_UTILE,
            "x_max_kwc": round(s_pan * TAUX_UTILE / DENSITE_M2_PAR_KWC, 1),
            "a_retenir": nom != "eglise", "remarque": rq,
        })
    return pd.DataFrame(out)


if __name__ == "__main__":
    d = DOSSIERS["toitures"]
    print("IGN : téléchargement des bâtiments BD TOPO autour de la mairie…")
    gj = batiments_bdtopo(LAT_MAIRIE, LON_MAIRIE)
    (d / "batiments_bdtopo.geojson").write_text(json.dumps(gj), encoding="utf-8")
    df = analyser(gj)
    df.to_csv(d / "batiments_bdtopo.csv", index=False)
    print(f"  {len(df)} bâtiments ; répartition :")
    print(df.groupby(["nature", "usage_1"]).size().to_string())
    toits = toitures_candidates(df)
    f = d / "toitures.csv"
    toits.to_csv(f, index=False)
    print(f"-> {f}")
    print(toits[["nom", "emprise_m2", "aspect_pvgis_deg", "x_max_kwc", "a_retenir"]].to_string(index=False))

"""
Sources des coûts d'installation PV.

1) Rapport CRE « Bilan PPE2 » (2024), PDF public :
   https://www.cre.fr/fileadmin/Documents/Rapports_et_etudes/2024/Rapport_bilan_PPE2.pdf
   Les pp. 64-75 portent sur le PV AU SOL.
   La partie PV SUR BÂTIMENT, plus pertinente pour des toitures, est pp. 89-99
   (CAPEX moyen ≈ 1 212 €/kWc, ventilation par poste, OPEX en €/kWc/an).
   -> le script télécharge le PDF, extrait le texte de ces deux plages et
      relève automatiquement les lignes contenant des montants (€/kW, €/kWc/an,
      €/MWh, %), pour faciliter leur citation.
   ⚠ Les figures (histogrammes) ne sont pas extraites : lire le PDF.

2) Blog ekwateur « prix panneau photovoltaïque » :
   https://ekwateur.fr/blog/autoconsommation/prix-panneau-photovoltaique/
   -> extraction des tableaux HTML (prix modules €/Wc par année, prix TTC
      posé pour 3/6/9 kWc résidentiel). ⚠ Ordres de grandeur grand public
      (petites installations), à ne pas appliquer tels quels à 100+ kWc.

Sorties (data/couts/) :
  - cre_ppe2_pv_sol_p64-75.txt, cre_ppe2_pv_batiment_p89-99.txt
  - cre_ppe2_extraits_chiffres.csv  (page, ligne)
  - ekwateur_tableau_<n>.csv
  (PDF/HTML bruts dans data/brut/)
"""
from __future__ import annotations

import html
import re
from io import StringIO

import pandas as pd
from pypdf import PdfReader

from commun import DOSSIERS, http_get

URL_CRE = "https://www.cre.fr/fileadmin/Documents/Rapports_et_etudes/2024/Rapport_bilan_PPE2.pdf"
URL_EKW = "https://ekwateur.fr/blog/autoconsommation/prix-panneau-photovoltaique/"
PLAGES_CRE = {"pv_sol_p64-75": (64, 75), "pv_batiment_p89-99": (89, 99)}
MOTIF_CHIFFRE = re.compile(r"€\s*/\s*(kW|kWc|MWh|Wc)|%|CAPEX|OPEX", re.I)


def cre() -> None:
    f_pdf = DOSSIERS["brut"] / "CRE_Rapport_bilan_PPE2_2024.pdf"
    if not f_pdf.exists():
        print("CRE : téléchargement du rapport (≈5 Mo)…")
        f_pdf.write_bytes(http_get(URL_CRE, timeout=300).content)
    lecteur = PdfReader(str(f_pdf))
    print(f"CRE : {len(lecteur.pages)} pages")
    extraits = []
    for nom, (p1, p2) in PLAGES_CRE.items():
        textes = []
        for p in range(p1, p2 + 1):
            txt = lecteur.pages[p - 1].extract_text() or ""
            textes.append(f"\n===== page {p} =====\n{txt}")
            for ligne in txt.splitlines():
                if MOTIF_CHIFFRE.search(ligne) and re.search(r"\d", ligne):
                    extraits.append({"section": nom, "page": p, "ligne": ligne.strip()})
        (DOSSIERS["couts"] / f"cre_ppe2_{nom}.txt").write_text("".join(textes), encoding="utf-8")
    pd.DataFrame(extraits).to_csv(DOSSIERS["couts"] / "cre_ppe2_extraits_chiffres.csv",
                                  index=False, encoding="utf-8-sig")
    print(f"  {len(extraits)} lignes chiffrées relevées")


def ekwateur() -> None:
    print("ekwateur : lecture de la page…")
    page = http_get(URL_EKW, headers={"User-Agent": "Mozilla/5.0"}).text
    (DOSSIERS["brut"] / "ekwateur_prix_panneau.html").write_text(page, encoding="utf-8")
    tableaux = re.findall(r"<table.*?</table>", page, re.S)
    for i, tb in enumerate(tableaux, 1):
        lignes = []
        for tr in re.findall(r"<tr.*?</tr>", tb, re.S):
            cellules = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)
            lignes.append([html.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in cellules])
        if len(lignes) > 1:
            df = pd.DataFrame(lignes[1:], columns=lignes[0])
            f = DOSSIERS["couts"] / f"ekwateur_tableau_{i}.csv"
            df.to_csv(f, index=False, encoding="utf-8-sig")
            print(f"  tableau {i} : {list(df.columns)}")


if __name__ == "__main__":
    cre()
    ekwateur()
    print(f"-> {DOSSIERS['couts']}")

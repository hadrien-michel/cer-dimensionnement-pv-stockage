"""
Lance toutes les acquisitions de données externes, dans l'ordre :
  1. Enedis – coefficients des profils (Open Data)        -> data/enedis/
  2. Enedis – courbes de charge fictives (simulateur)      -> data/enedis/
  3. IGN    – pré-inventaire des toitures (BD TOPO)        -> data/toitures/
  4. PVGIS  – productible horaire par toiture              -> data/pvgis/
  5. Coûts  – rapport CRE PPE2 + tableaux ekwateur         -> data/couts/
Usage : python telecharger_tout.py
"""
import runpy
import traceback

ETAPES = ["enedis_profils", "enedis_courbes_fictives", "ign_toitures", "pvgis", "couts", "rte_co2"]

if __name__ == "__main__":
    bilan = {}
    for module in ETAPES:
        print(f"\n######## {module} ########")
        try:
            runpy.run_module(module, run_name="__main__")
            bilan[module] = "OK"
        except Exception as e:                         # on continue les autres sources
            traceback.print_exc()
            bilan[module] = f"ÉCHEC : {e}"
    print("\n======== Bilan ========")
    for m, s in bilan.items():
        print(f"  {m:26s} {s}")

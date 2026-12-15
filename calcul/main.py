"""
Point d'entrée : enchaîne les étapes 1 à 4 (les données externes doivent avoir
été téléchargées au préalable : python acquisition/telecharger_tout.py).

  python main.py
"""
import runpy

for module in ["charges", "pv", "optimisation", "figures_etape3", "bilans"]:
    print(f"\n######## {module} ########")
    runpy.run_module(module, run_name="__main__")
print("\nTerminé : résultats dans data/resultats/, figures dans figures/")

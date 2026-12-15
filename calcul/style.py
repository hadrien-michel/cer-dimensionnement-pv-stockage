"""Style commun des figures (palette catégorielle de référence, ordre fixe)."""

import sys as _sys
for _flux in (_sys.stdout, _sys.stderr):  # console Windows : forcer l'UTF-8 (accents, ≈, ₂, −)
    try:
        _flux.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

RACINE = Path(__file__).resolve().parents[1]
FIG = RACINE / "figures"
FIG.mkdir(exist_ok=True)

# Ordre fixe — la couleur suit l'entité, jamais le rang
SERIE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
COUL_SEGMENT = {"Résidentiel": SERIE[0], "Agricole": SERIE[1],
                "Entreprise": SERIE[2], "Restaurant": SERIE[3]}
TEXTE, TEXTE2, GRILLE = "#191919", "#666666", "#e6e6e6"
COUL_PV, COUL_CONSO, COUL_BAT = SERIE[3], SERIE[0], SERIE[6]

plt.rcParams.update({
    "figure.dpi": 110, "savefig.dpi": 160, "savefig.bbox": "tight",
    "font.size": 9.5, "axes.titlesize": 10.5, "axes.titleweight": "bold",
    "axes.edgecolor": GRILLE, "axes.labelcolor": TEXTE2, "axes.titlecolor": TEXTE,
    "xtick.color": TEXTE2, "ytick.color": TEXTE2, "text.color": TEXTE,
    "axes.grid": True, "grid.color": GRILLE, "grid.linewidth": 0.6,
    "axes.spines.top": False, "axes.spines.right": False,
    "lines.linewidth": 1.6, "legend.frameon": False,
})


def sauver(fig, nom: str) -> Path:
    f = FIG / f"{nom}.png"
    fig.savefig(f)
    plt.close(fig)
    return f

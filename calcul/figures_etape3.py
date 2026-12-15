"""Figures de l'étape 3 (lit data/resultats/ produit par optimisation.py)."""
from pathlib import Path

import numpy as np
import pandas as pd

from simulation import charger, simuler
from style import COUL_BAT, COUL_CONSO, COUL_PV, SERIE, TEXTE2, plt, sauver

RES = Path(__file__).resolve().parents[1] / "data" / "resultats"
TZ = "Europe/Paris"


def fig_courbe_van(courbe, tab):
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.4))
    ax = axs[0]
    ax.plot(courbe.K_kwc, courbe.van / 1000, color=SERIE[0], marker="o", ms=3)
    ax.axhline(0, color=TEXTE2, lw=0.8)
    for nom, lab, c in (("3a_reference", "3a", SERIE[1]), ("3b_optimum_sans_stockage", "3b", SERIE[2])):
        k, v = tab.loc["kwc", nom], tab.loc["van", nom] / 1000
        ax.plot(k, v, "o", ms=9, color=c, markeredgecolor="white", markeredgewidth=2)
        ax.annotate(f"{lab} : {k:.0f} kWc\nVAN {v:+.0f} k€", (k, v),
                    xytext=(12, -30) if lab == "3b" else (10, 6),
                    textcoords="offset points", fontsize=8.5)
    ax.set_xlabel("puissance PV installée (kWc), répartition optimale")
    ax.set_ylabel("VAN sur 25 ans (k€)")
    ax.set_title("VAN de la CER en fonction de la puissance")
    ax = axs[1]
    ax.plot(courbe.K_kwc, courbe.taux_autoconso * 100, color=SERIE[1], label="taux d'autoconsommation")
    ax.plot(courbe.K_kwc, courbe.taux_autoprod * 100, color=SERIE[0], label="taux d'autoproduction")
    ax.set_xlabel("puissance PV installée (kWc)")
    ax.set_ylabel("%")
    ax.set_ylim(0, 105)
    ax.set_title("Indicateurs énergétiques antagonistes")
    ax.legend(loc="center right")
    sauver(fig, "fig3_courbe_van_kwc")


def fig_heatmap(bal):
    piv = bal.pivot(index="E_bat_kwh", columns="K_kwc", values="van") / 1000
    ok = bal.pivot(index="E_bat_kwh", columns="K_kwc", values="budget_ok")
    fig, ax = plt.subplots(figsize=(9, 3.8))
    # divergente : rouge (VAN < 0) – gris neutre en 0 – bleu (VAN > 0), deux pentes
    from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
    cmap = LinearSegmentedColormap.from_list("div", ["#c0392b", "#f2f2f2", "#1f6fd1"])
    norm = TwoSlopeNorm(vmin=min(np.nanmin(piv.values), -1), vcenter=0,
                        vmax=max(np.nanmax(piv.values), 1))
    im = ax.pcolormesh(piv.columns, piv.index, piv.values, cmap=cmap, norm=norm, shading="nearest")
    ax.contour(piv.columns, piv.index, piv.values, levels=[0], colors="#191919", linewidths=1)
    hors = np.where(~ok.values.astype(bool), 1.0, np.nan)
    ax.pcolormesh(ok.columns, ok.index, hors, cmap="Greys", vmin=0, vmax=3, shading="nearest", alpha=0.5)
    i = np.unravel_index(np.nanargmax(np.where(ok.values, piv.values, np.nan)), piv.shape)
    ax.plot(piv.columns[i[1]], piv.index[i[0]], "*", ms=14, color="#191919")
    ax.annotate(f"optimum : {piv.columns[i[1]]:.0f} kWc, {piv.index[i[0]]:.0f} kWh\n"
                f"VAN {piv.values[i]:+.0f} k€", (piv.columns[i[1]], piv.index[i[0]]),
                xytext=(12, 12), textcoords="offset points", fontsize=8.5)
    cb = fig.colorbar(im, ax=ax)
    cb.set_label("VAN 25 ans (k€)")
    ax.set_xlabel("puissance PV (kWc)")
    ax.set_ylabel("capacité batterie (kWh)")
    ax.set_title("VAN selon la puissance PV et la batterie (trait noir : VAN = 0)")
    ax.grid(False)
    sauver(fig, "fig3_heatmap_van_batterie")


def fig_flux(tab):
    d = charger()
    noms = {"3a_reference": "3a – référence", "3b_optimum_sans_stockage": "3b – optimum sans stockage",
            "3c_bis_meilleure_avec_batterie>0": "3c – avec batterie"}
    fig, axs = plt.subplots(1, 3, figsize=(11, 3.2), sharey=True)
    jour = slice("2023-07-10", "2023-07-12")
    for ax, (nom, titre) in zip(axs, noms.items()):
        x = tab.loc[[i for i in tab.index if i.startswith("x_")], nom].to_numpy(dtype=float)
        E = float(tab.loc["E_bat_kwh", nom])
        h = simuler(d, x, E, horaire=True)["horaire"].tz_convert(TZ).loc[jour]
        ax.plot(h.index, h.C, color=COUL_CONSO, label="consommation")
        ax.plot(h.index, h.P, color=COUL_PV, label="production PV")
        ax.fill_between(h.index, h.a, color=COUL_PV, alpha=0.3, lw=0, label="autoconsommé")
        if E > 0:
            ax.plot(h.index, h.decharge - h.charge, color=COUL_BAT, lw=1.2, label="batterie (+ décharge)")
        ax.set_title(f"{titre}\n{x.sum():.0f} kWc, {E:.0f} kWh", fontsize=9.5)
        ax.tick_params(axis="x", labelrotation=30, labelsize=7.5)
    axs[0].set_ylabel("kW")
    handles, labels = axs[2].get_legend_handles_labels()
    fig.legend(handles, labels, ncol=4, loc="lower center", bbox_to_anchor=(0.5, -0.12))
    fig.suptitle("Flux horaires sur 3 jours d’été (10–12 juillet 2023)", fontweight="bold", y=1.1)
    sauver(fig, "fig3_flux_ete")


if __name__ == "__main__":
    tab = pd.read_csv(RES / "scenarios.csv", index_col=0)
    tab = tab.drop(index=["budget_ok"], errors="ignore").apply(pd.to_numeric, errors="coerce")
    fig_courbe_van(pd.read_csv(RES / "courbe_van_kwc.csv"), tab)
    fig_heatmap(pd.read_csv(RES / "balayage_batterie.csv"))
    fig_flux(tab)
    print("figures fig3_* écrites")

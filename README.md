# Dimensionnement PV et stockage d'une communauté d'énergie renouvelable

Quelle puissance photovoltaïque installer, sur quels toits, et faut-il une batterie, pour une communauté d'énergie renouvelable (CER) de 33 membres à Bouvières (Drôme) ?

**Résultat : 114 kWc sur un hangar agricole, sans batterie. VAN de +35,5 k€ sur 25 ans, TRI de 6,4 %, 24 % de la consommation couverte localement.**

![VAN selon la puissance installée](figures/fig3_courbe_van_kwc.png)

## Contexte

Projet de l'UE Management de l'énergie, IMT Mines Albi.

Une CER regroupe des citoyens, des collectivités et des entreprises locales, proches des lieux de production, qui produisent et partagent de l'énergie renouvelable sans but lucratif.

La CER réunit 33 points de consommation, pour 530 MWh/an au total :
- 25 foyers ;
- 6 exploitations agricoles ;
- 1 entreprise ;
- 1 restaurant.

**La demande :**
- un budget PV de 450 k€ au plus ;
- trois dimensionnements à comparer :
  - une référence empirique ;
  - un optimum sans stockage, avec la puissance PV par toiture comme variable ;
  - un optimum avec batterie, avec la puissance PV et la capacité de batterie comme variables ;
- une évaluation de chacun par des indicateurs techniques, économiques et environnementaux.

## Mes choix de modélisation

### Quel critère optimiser ?

Le dimensionnement « optimal » dépend de l'acteur dont on prend le point de vue :

| Acteur | Ce qui compte | Indicateurs |
|---|---|---|
| Collectivité, porteuse du projet | Rentabilité sur 20 à 30 ans, respect du budget | VAN, TRI, temps de retour |
| Membres | Économie sur la facture, équité | Gain annuel et taux d'autoproduction par membre |
| Gestionnaire de réseau (Enedis) | Énergie renvoyée sur le réseau | Énergie injectée, pic d'injection |
| Environnement | Décarbonation | CO₂ évité |

Les indicateurs purement énergétiques tirent dans des sens opposés :
- le **taux d'autoconsommation** (part de la production consommée sur place) est maximal avec **peu** de PV ;
- le **taux d'autoproduction** (part de la consommation couverte par le PV) augmente avec **beaucoup** de PV, mais plafonne, puisqu'il n'y a pas de soleil la nuit.

Le critère CO₂ pèse peu en France, où l'électricité du réseau est déjà bas carbone.

**Critère retenu : maximiser la VAN de la CER sur 25 ans** (collectivité et membres réunis), sous deux contraintes : un CAPEX PV de 450 k€ au plus, et la surface de chaque toiture. Tous les autres indicateurs sont calculés pour chaque scénario, afin de montrer les compromis.

### Hypothèses principales

Les valeurs exactes sont regroupées en tête de `calcul/economie.py` et de `calcul/simulation.py`.

- **Économie** : 25 ans, taux d'actualisation réel de 4 %, prix constants en euros 2025.
- **Valeur d'un kWh partagé** : c'est ce que le membre cesse de payer, soit 0,15 €/kWh pour un foyer, 0,12 pour une ferme ou le restaurant, 0,10 pour l'entreprise. Elle est inférieure au prix complet de l'électricité, car le tarif de réseau propre à l'autoconsommation collective et une partie des taxes restent dus.
- **Surplus injecté** : vendu 0,04 €/kWh.
- **Référence empirique** : couvrir le talon de consommation diurne d'été, soit le 10e centile de la consommation entre 10 h et 16 h, de juin à août. C'est la règle classique des installateurs : peu de surplus, forte autoconsommation.
- **Batterie** :
  - charge sur le surplus et décharge sur le déficit ;
  - puissance égale à la moitié de la capacité ;
  - état de charge entre 10 et 90 % ;
  - rendement aller-retour de 90 % ;
  - perte de capacité de 2 % par an ;
  - remplacement au bout de 12 ans, pour 60 % du coût initial.
- **Optimisation sans stockage** : le bilan horaire min(production, consommation) n'est pas linéaire. On le rend linéaire en introduisant l'énergie autoconsommée a(t), avec a(t) ≤ P(t) et a(t) ≤ C(t). Le problème devient un programme linéaire, résolu exactement (SciPy / HiGHS).
- **Sensibilité** : les données sont presque toutes estimées (profils types, année météo, prix futurs). Chaque hypothèse est donc variée pour mesurer son effet sur la VAN.

## Méthode

La chaîne de calcul tourne au pas horaire sur l'année 2023 (8 760 heures).

1. **Courbes de charge** (`charges.py`). On reconstitue la consommation de chaque membre :
   - les profils types d'Enedis (RES, PRO, ENT) donnent la forme de la courbe ;
   - les foyers reçoivent 25 courbes individuelles différentes, tirées du simulateur Enedis.
2. **Production PV** (`pv.py`). Les toitures candidates viennent de la BD TOPO de l'IGN. Leur production horaire par kWc vient de PVGIS, selon la pente, l'orientation et l'horizon de chaque toit.
3. **Simulation** (`simulation.py`). Une même fonction calcule le bilan horaire de chaque scénario : énergie autoconsommée, injectée et achetée. Pour la batterie, une règle simple la charge sur le surplus et la décharge sur le déficit.
4. **Optimisation** (`optimisation.py`). Trois dimensionnements sont comparés :
   - une référence empirique, qui couvre le talon de consommation diurne d'été ;
   - l'optimum sans stockage, par programmation linéaire (SciPy / HiGHS) qui maximise la VAN de la CER sous contrainte de surface et de budget ;
   - l'optimum avec batterie, par balayage de la capacité.
5. **Économie** (`economie.py`) : CAPEX, OPEX, VAN, TRI, temps de retour, LCOE.
6. **Bilans** (`bilans.py`) :
   - les CO₂ évités, en émissions directes (RTE) et en cycle de vie ;
   - la sensibilité de l'optimum à chaque hypothèse ;
   - le gain de chaque membre selon la clé de répartition (dynamique ou statique).

## Résultats

| | Référence | Optimum sans stockage | Avec batterie de 25 kWh |
|---|---|---|---|
| PV installé | 52 kWc | **114 kWc** | 114 kWc |
| Production | 63,5 MWh/an | 141,8 MWh/an | 141,8 MWh/an |
| Taux d'autoconsommation | 100 % | 90 % | 92 % |
| Taux d'autoproduction | 12,0 % | 24,1 % | 24,6 % |
| CAPEX | 68 k€ | 137 k€ | 148 k€ |
| VAN sur 25 ans | −1,9 k€ | **+35,5 k€** | +18,9 k€ |
| TRI | 3,7 % | 6,4 % | 5,3 % |
| LCOE | 0,125 €/kWh | 0,098 €/kWh | 0,108 €/kWh |
| CO₂ évité (cycle de vie) | 1,4 t/an | 2,8 t/an | 2,9 t/an |

Ce que montrent ces résultats :

- **Ne pas installer de batterie.** À l'optimum, la CER autoconsomme déjà 90 % de sa production. Une batterie de 25 kWh ne récupère que 3,4 MWh/an de surplus, et ne rembourse pas son coût.
- **Un seul grand toit, rempli entièrement.** Le hangar 1 est la plus grande toiture (114 kWc possibles) et la mieux exposée (1 242 kWh/kWc). C'est la seule dans la classe de coût la plus basse : 1 200 €/kWc au-delà de 100 kWc. L'optimum le remplit entièrement : c'est donc la surface de ce toit qui limite la puissance installée.
- **Un résultat sensible avant tout à la valeur du kWh évité**, c'est-à-dire ce que chaque membre cesse de payer. Une variation de ±30 % de cette valeur change la VAN de ±70 k€. Le graphique en tornade ci-dessous classe toutes les hypothèses selon leur effet sur la VAN.

![Effet de chaque hypothèse sur la VAN](figures/fig4_tornade_sensibilite.png)

## Données

Toutes les données sont publiques. Les données d'entrée sont fournies dans `data/`, telles que téléchargées le 27/11/2026 : le calcul se refait donc à l'identique, sans internet, même si les API publiques évoluent. Les résultats et les fichiers intermédiaires ne sont pas versionnés : `lancer` les recrée, ainsi que les figures.

| Donnée | Source | Script |
|---|---|---|
| Coefficients des profils de consommation | [Open Data Enedis](https://opendata.enedis.fr/datasets/coefficients-des-profils) | `acquisition/enedis_profils.py` |
| Courbes de charge individuelles fictives | Simulateur de courbes de charge Enedis | `acquisition/enedis_courbes_fictives.py` |
| Bâtiments et toitures | IGN, BD TOPO (service WFS de la Géoplateforme) | `acquisition/ign_toitures.py` |
| Production PV horaire | PVGIS 5.3 (Commission européenne, JRC) | `acquisition/pvgis.py` |
| Coûts d'installation PV | [CRE, rapport bilan PPE2 (2024)](https://www.cre.fr/fileadmin/Documents/Rapports_et_etudes/2024/Rapport_bilan_PPE2.pdf), prix publics ekwateur | `acquisition/couts.py` |
| Contenu CO₂ de l'électricité | RTE éCO2mix, via [ODRÉ](https://odre.opendatasoft.com/explore/dataset/eco2mix-national-cons-def) | `acquisition/rte_co2.py` |

Les données Enedis et IGN sont publiées sous Licence Ouverte Etalab.

**Conventions communes** (`acquisition/commun.py`) : année 2023 (8 760 heures, dernière année complète de PVGIS 5.3), heure UTC, chaque valeur horaire est datée du début de l'heure.

**Préparation des données :**
- **Profils à plusieurs postes horaires** (heures pleines et creuses, etc.) : Enedis normalise chaque poste séparément. Chaque poste est donc pondéré par sa part d'énergie, prise proportionnelle à son nombre d'heures.
- **Profils Tempo** : les jours blancs et rouges sont presque vides dans les données 2023 ; seuls les jours bleus sont gardés.
- **Courbes individuelles fictives** : leur période d'origine (novembre 2023 à octobre 2024) est ramenée sur 2023 par un décalage de 364 jours, qui conserve les jours de la semaine. Le simulateur n'a aucun profil agricole : les fermes utilisent les profils professionnels PRO1 et PRO2.
- **Toitures** : chaque toit est supposé à deux pans, avec le faîtage dans l'axe long du bâtiment, et on retient le pan le plus proche du sud. Inclinaison de 20° (10° pour les hangars), 70 % de la surface utilisable, 5,5 m² par kWc. L'église est exclue, à cause des contraintes patrimoniales.
- **PVGIS** : système de 1 kWc, 14 % de pertes, montage sur bâtiment, relief de l'horizon pris en compte.

## Lancer le projet

Il faut Python 3.12 ou plus récent.

| Étape | Windows | macOS / Linux |
|---|---|---|
| Installer l'environnement (une fois) | `installer.bat` | `bash installer.sh` |
| Recalculer tout le projet (~2 min, hors ligne) | `lancer.bat` | `bash lancer.sh` |
| Facultatif : retélécharger les données | `telecharger_donnees.bat` | `bash lancer.sh --donnees` |

L'installation crée un environnement `.venv` avec les versions exactes des bibliothèques (`requirements.txt`). Les résultats sont écrits dans :
- `data/resultats/` ;
- `figures/`.

## Structure

```
├── README.md
├── requirements.txt             versions exactes des bibliothèques
├── installer.bat / .sh          crée l'environnement .venv
├── lancer.bat / .sh             recalcule tout le projet
├── telecharger_donnees.bat      retélécharge les données publiques (facultatif)
├── calcul/
│   ├── charges.py               étape 1 : courbes de charge
│   ├── pv.py                    étape 2 : toitures et production
│   ├── simulation.py            bilan horaire (avec ou sans batterie)
│   ├── optimisation.py          étape 3 : les trois dimensionnements
│   ├── figures_etape3.py        figures de l'étape 3
│   ├── economie.py              VAN, TRI, LCOE
│   ├── bilans.py                étape 4 : bilans, sensibilité, membres
│   ├── style.py                 style commun des figures
│   └── main.py                  enchaîne les étapes 1 à 4
├── acquisition/                 téléchargement des données publiques
├── data/                        données d'entrée (les résultats y sont recréés)
└── figures/                     figures du projet (recréées par lancer)
```

## Limites

- Les toitures sont inventoriées automatiquement à partir de l'IGN. Le hangar retenu n'a pas été vu sur place : sa charpente et l'accord de l'exploitant restent à obtenir.
- Plusieurs prix sont des hypothèses : coût évité par segment, prix du surplus, CAPEX par classe. Ils sont regroupés en tête de `calcul/economie.py` et de `calcul/pv.py`, et leur effet est mesuré par l'analyse de sensibilité.
- La batterie suit une règle simple. Un pilotage optimisé pourrait améliorer un peu sa valeur, sans changer l'ordre de grandeur.
- Les facteurs d'émission en cycle de vie (30 g de CO₂/kWh pour le PV, 52 pour le réseau) sont des ordres de grandeur : les CO₂ évités ne sont qu'indicatifs.

## Références

- Monforti Ferrario A. et al. (2020), *Hydrogen vs. Battery in the Long-term Operation*, Electronics 9(4), 698. https://doi.org/10.3390/electronics9040698
- Enedis, documentation des profils de consommation (RES, PRO, ENT).
- CRE (2024), *Rapport bilan de la PPE2*.

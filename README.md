# Analyseur NR

Logiciel PC d'analyse des relèves NanoConnect. On importe directement le dossier d'une relève, copié
depuis le téléphone (`Documents/NanoConnect/...`). Le logiciel la décode et affiche les analyses
**Technique** et **Commerciale** et les tableaux de **Détails**, comme l'analyse V2 de l'application.

> **État : version 0.2.** Seules les relèves **V2** sont prises en charge. Les relèves V1 et CPF sont
> reconnues mais pas encore analysées.

## Installation

### Pour les utilisateurs (sans Python)

Décompressez `AnalyseurNR-<version>.zip` où vous voulez, puis lancez `AnalyseurNR\AnalyseurNR.exe`.
Rien d'autre à installer. Gardez l'exe dans son dossier : il a besoin des fichiers à côté de lui.

### Pour le développement

Prérequis : Python 3.11 ou plus récent.

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements-dev.txt     # requirements.txt suffit si on ne construit pas l'exe
```

### Construire l'exécutable Windows

```powershell
.\build.ps1             # lance les tests, puis produit dist\AnalyseurNR\ et dist\AnalyseurNR-<version>.zip
.\build.ps1 -OneFile    # variante : un seul fichier dist\AnalyseurNR.exe (démarrage plus lent)
```

Le dossier fait environ 100 Mo (Qt compris). La version vient de `analyzeur_nr/__init__.py`.

## Lancement

```powershell
python main.py                                  # ouvre la fenêtre
python main.py "C:\chemin\NR74_011126_301126"   # ouvre directement une relève
```

Pour importer une relève, utilisez **Importer un dossier…** (`Ctrl+O`) ou glissez le dossier dans
la fenêtre.

## Ce que fait la version 0.2

La barre latérale a deux sections : **Analyse** (Technique, Commerciale, Énergie horaire) et
**Détails** (tableaux).
À l'import, la vue Technique s'ouvre, comme dans l'application.

### Analyse

| Vue | Contenu |
|---|---|
| Technique | Énergie journalière max et moyenne, tension max / moyenne / min de la période. Graphique de la tension journalière (max, moy, min) et de l'énergie journalière (somme des max des clients : courbe lissée avec les lignes de kits 0 à 4, comme l'application). Délestages partiels et totaux : nombre, jours concernés, part jour / nuit (jour : 6 h – 17 h 59), fréquence, record. Tableau journalier repliable (« Plus de détails »). |
| Commerciale (un onglet par client) | Forfait et énergie de base, période et jours analysés. Consommation : max, moyenne, moyenne / forfait, jours avec et sans consommation, répartition normal (≤ 85 % de la base) / tolérance (≤ 115 %) / hors tolérance, graphique coloré par jour. Évolution du crédit en barres (dernière valeur du jour ; orange < 7 j, bleu ≤ 28 j, vert au-delà, comme l'application). Évènements du client (jours concernés par type d'alerte). Historique des recharges. |
| Énergie horaire | Courbes heure par heure de l'énergie des clients cochés (plusieurs à la fois, une couleur chacun, plus « ∑ Tous les clients »), sur un intervalle de **7 jours au plus** choisi avec deux dates (les boutons « ‹ 7 j » et « 7 j › » décalent la fenêtre). Deux modes : **conso. par heure** (par défaut : cumul − cumul de l'heure précédente) ou **cumul depuis minuit** (valeurs brutes, une courbe par jour). Une heure absente laisse un trou dans la courbe. Résumé par client : total, heure de pointe, moyenne par jour. Le filtre de période global ne s'applique pas à cette vue. |

### Détails

| Vue | Colonnes | Onglets / filtres |
|---|---|---|
| Énergie | Date · Heure · Val (Wh) | ∑ Clients (par défaut) + Client 01…06 |
| Tension | Date · Heure · Val (V) | — |
| Évènements NR | Date · Heure · État NR · T.Batt | État (NORMAL, Délestage Partiel, Délestage Total) |
| Évènements clients | Date · Heure · Client · État Client · Courant | État, client |
| Recharges | Date · Heure · Type · ID.R · Détails · Infos | Client |

- Filtres de période : **7 j** (par défaut, comme l'application), 14 j, 30 j, 90 j, Tout.
- Tableaux triés du plus récent au plus ancien.
- Le nom du forfait de chaque client est affiché dans son onglet (`Client 01 - ECO`).
- En-tête sur une ligne : période affichée, dates de la relève, tension instantanée (`voltage.txt`).
  Le forfait de chaque client (`forfait_NR<n>.txt`) est dans son onglet, pas répété dans l'en-tête.
- Thème clair blanc et vert, police Segoe UI Variable (Windows 11), ou Segoe UI (Windows 10).

## Structure du code

```
main.py                       point d'entrée
analyzeur_nr/
  v2/
    constants.py              forfaits (codes, noms, énergie de base)
    decoder.py                décodage des fichiers bruts (octets hexadécimaux)
    releve.py                 chargement d'un dossier NR<n>_<jjMMaa>_<jjMMaa>
    details.py                tableaux de détails : colonnes, filtres, tri (sans interface)
    technique.py              calculs de la vue Technique (sans interface)
    commerciale.py            calculs de la vue Commerciale (sans interface)
    horaire.py                calculs de la vue Énergie horaire (sans interface)
  ui/
    theme.py                  thème clair blanc et vert, police
    main_window.py            fenêtre principale (PySide6)
    tech_view.py              vue Technique
    comm_view.py              vue Commerciale
    hourly_view.py            vue Énergie horaire
    charts.py                 graphiques (QPainter : QtCharts n'est pas dans PySide6-Essentials)
    widgets.py                cartes, tuiles de statistiques
    table_model.py            modèle Qt des tableaux
tests/
  test_v2.py                  décodage et tableaux de détails (données synthétiques)
  test_analyses.py            vues Technique et Commerciale (données synthétiques)
  test_horaire.py             vue Énergie horaire (données synthétiques)
```

Le décodage et les calculs (`v2/`) ne dépendent pas de l'interface. On peut donc les tester et les
réutiliser pour les rapports RS.

## Tests

```powershell
python -m unittest discover -s tests -v
```

Les tests utilisent des données fabriquées. **Ne versionnez pas de vraies relèves** : elles
contiennent des données clients (le `.gitignore` exclut les dossiers `NR*_*_*`).

## Format d'une relève V2 (rappel)

| Fichier | Contenu |
|---|---|
| `E01_…` à `E06_…` | Énergie de chaque client : Wh, cumulée depuis minuit, une valeur par heure |
| `C01_…` à `C06_…` | Crédit de chaque client (jours) |
| `T_…` | Tension du NR (mV) |
| `EvNR_…` | Évènements NR (délestages) |
| `EC_…` | Évènements clients |
| `R_…` | Recharges et paramétrages |
| `forfait_NR<n>.txt` | Forfait de chaque client |
| `voltage.txt` | Tension instantanée au moment de la relève |

Le détail des marqueurs (A2/A3, D3, E3, F3…) est documenté en tête de `analyzeur_nr/v2/decoder.py`.

## Points repris de l'application, à confirmer avec le firmware

- **Dates** : elles sont lues en décimal (BCD) pour les marqueurs x2, x3 et E3, mais en hexadécimal
  pour D3 et F3.
- **Heure des valeurs horaires (E, C, T)** : elle n'est pas transmise. Elle est reconstituée :
  +1 h par bloc dans la même journée, et 00:00 au changement de date.
- **Blocs sans marqueur** : ils ne sont acceptés que si leur année est celle du début de la relève.
  Une relève à cheval sur deux années perd donc des données.
- **Crédit** : les valeurs supérieures à 300 jours sont rejetées.

### Différences volontaires avec l'application

- Les fichiers d'évènements (`EvNR_`, `EC_`) ne produisent plus de fausses lignes d'énergie. Dans
  l'application, tout fichier dont le nom commence par « E » est aussi lu comme un fichier d'énergie.
- Dans le filtre d'état des évènements clients, **ACTIF** ne retient plus aussi les lignes
  **INACTIF**.
- Une valeur illisible fait seulement ignorer son bloc. Dans l'application, elle arrête la lecture du
  fichier.
- L'ancien en-tête sans accent (`=== DONNEES BRUTES ===`) est accepté.
- Vue **Énergie horaire** : propre à l'analyseur, elle n'existe pas dans l'application. La conso. d'une
  heure vaut le cumul moins celui de l'heure précédente (à 00:00, le cumul lui-même) ; si l'heure
  précédente manque ou si le cumul baisse, l'heure reste vide. « ∑ Tous les clients » n'a de valeur
  que si tous les clients qui ont des données sur l'intervalle en ont une à cette heure.
- Pas de tableau **Crédit** dans les Détails : le crédit de chaque client est dans la vue Commerciale
  (le tableau existe toujours dans `v2/details.py`, il n'est simplement plus dans la barre latérale).
- Vue Commerciale : les **jours analysés** sont les dates distinctes du fichier crédit. L'application
  prend une entrée par valeur de crédit : avec des valeurs horaires, un jour compte jusqu'à 24 fois
  dans le nombre de jours, la répartition normal / tolérance / hors tolérance et les pourcentages
  d'évènements.

### Comportements repris tels quels (à garder en tête)

- Vue Technique : les jours ne sont pas bornés aux dates du dossier (seul le filtre de période
  s'applique), contrairement aux tableaux de détails.
- Vue Commerciale : le crédit est filtré sur « fin de la relève − N × 24 h », alors que l'énergie, les
  évènements et les recharges le sont sur les N derniers jours avant la donnée la plus récente du
  client.

## Feuille de route

1. Génération des rapports **RS** et **RDH** (TXT et JSON), comme l'application.
2. Relèves **V1** (dossier `NR<n>/` avec ENERGIE, TENS, EVENT, SOLDE, RECHARGE, FONC).
3. Relèves **CPF** (`CPF_NR<n>.txt`).
4. Export Excel.

Fait : exécutable Windows (PyInstaller, `build.ps1`) ; vues Technique et Commerciale V2 (0.2).

# Analyseur NR

Logiciel PC d'analyse des relèves NanoConnect. On importe directement le dossier d'une relève, copié
depuis le téléphone (`Documents/NanoConnect/...`). Le logiciel la décode et affiche les tableaux de
détails, comme le menu **Détails** de l'analyse V2 de l'application.

> **État : version préliminaire (0.1).** Seules les relèves **V2** sont prises en charge, avec les
> tableaux de détails. Les relèves V1 et CPF sont reconnues mais pas encore analysées.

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

## Ce que fait la version 0.1

| Vue (barre latérale) | Colonnes | Onglets / filtres |
|---|---|---|
| Énergie | Date · Heure · Val (Wh) | ∑ Clients (par défaut) + Client 01…06 |
| Crédit | Date · Heure · Val (Jours) | Client 01…06 |
| Tension | Date · Heure · Val (V) | — |
| Évènements NR | Date · Heure · État NR · T.Batt | État (NORMAL, Délestage Partiel, Délestage Total) |
| Évènements clients | Date · Heure · Client · État Client · Courant | État, client |
| Recharges | Date · Heure · Type · ID.R · Détails · Infos | Client |

- Filtres de période : **7 j** (par défaut, comme l'application), 14 j, 30 j, 90 j, Tout.
- Tableaux triés du plus récent au plus ancien.
- Le nom du forfait de chaque client est affiché dans son onglet (`Client 01 - ECO`).
- Affichage de la tension instantanée (`voltage.txt`) et des forfaits (`forfait_NR<n>.txt`).
- Export du tableau affiché en CSV (`Ctrl+E`), au format Excel français : séparateur `;`, UTF-8.

## Structure du code

```
main.py                       point d'entrée
analyzeur_nr/
  v2/
    constants.py              forfaits (codes, noms, énergie de base)
    decoder.py                décodage des fichiers bruts (octets hexadécimaux)
    releve.py                 chargement d'un dossier NR<n>_<jjMMaa>_<jjMMaa>
    details.py                tableaux de détails : colonnes, filtres, tri (sans interface)
  ui/
    main_window.py            fenêtre principale (PySide6)
    table_model.py            modèle Qt des tableaux
tests/
  test_v2.py                  tests sur données synthétiques
```

Le décodage et les calculs (`v2/`) ne dépendent pas de l'interface. On peut donc les tester et les
réutiliser pour les futures vues (Technique, Commerciale, rapports RS).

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

## Feuille de route

1. Vues **Technique** et **Commerciale** V2 : résumés, graphiques, délestages, zones de consommation.
2. Génération des rapports **RS** et **RDH** (TXT et JSON), comme l'application.
3. Relèves **V1** (dossier `NR<n>/` avec ENERGIE, TENS, EVENT, SOLDE, RECHARGE, FONC).
4. Relèves **CPF** (`CPF_NR<n>.txt`).
5. Export Excel.

Fait : exécutable Windows (PyInstaller, `build.ps1`).

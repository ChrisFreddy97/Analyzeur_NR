# Analyseur NR : contexte pour Claude

Logiciel PC (Python 3.11 + PySide6-Essentials) d'analyse des relèves de l'application Android
**NanoConnect**. L'utilisateur importe le dossier d'une relève copié depuis le téléphone
(`Documents/NanoConnect/...`), le logiciel le décode et affiche les résultats.

- Langue du projet : **français** (interface, commentaires, messages de commit).
- L'application Android (dépôt `Nano-connect`, Kotlin) sert de **référence** pour le décodage et les
  calculs, mais **elle n'est plus modifiée** : tout le travail se fait ici.
- Le README décrit l'installation, la structure, le format V2 et la feuille de route.

## Commandes

```powershell
.\.venv\Scripts\python.exe main.py [dossier_releve]           # lancer
.\.venv\Scripts\python.exe -m unittest discover -s tests -v   # tests
.\build.ps1                                                   # exécutable Windows (dist\)
```

## Architecture

- `analyzeur_nr/v2/` : décodage et calculs, **sans dépendance à Qt** (testable, réutilisable).
  - `decoder.py` : portage de `AnalysisResultActivity.parseFileToRows` (app Android)
  - `releve.py` : chargement d'un dossier `NR<n>_<jjMMaa>_<jjMMaa>`
  - `details.py` : tableaux Détails (colonnes, filtres, tri), identiques à l'app
- `analyzeur_nr/ui/` : interface PySide6 seulement.
- Les nouvelles analyses (Technique, Commerciale, RS) doivent suivre le même découpage.

## Règles

- **Ne jamais versionner de vraies relèves** : elles contiennent des données clients. Les tests
  utilisent des données fabriquées.
- Garder le même comportement que l'application, sauf les écarts volontaires listés dans le README.
  Tout nouvel écart doit y être ajouté.
- Avant d'implémenter une analyse, relire le code Kotlin correspondant dans `Nano-connect` :
  - V2 : `app/src/main/java/com/nanoconnect/app/analysis/AnalysisResultActivity.kt`
    (`displayTechSummary`, `displayTechDelestages`, `calculateCommAnalysis`) et `RsReportGenerator.kt`
  - V1 : `app/src/main/java/com/nanoconnect/app/v1/V1ResultsActivity.kt`, `V1EventAnalyzer.kt`
  - CPF : `app/src/main/java/com/nanoconnect/app/cpf/CpfUtils.kt`, `CpfAnalyzer.kt`

## État (décembre 2026)

Fait (v0.1) : import V2 et tableaux Détails (Énergie avec ∑ Clients, Crédit, Tension, Évènements NR,
Évènements clients, Recharges), filtres, export CSV. Exécutable Windows : `build.ps1` (PyInstaller,
mode dossier + zip ; `requirements-dev.txt`).

À faire, dans l'ordre : vues Technique et Commerciale V2, rapports RS/RDH (TXT et JSON), relèves V1,
relèves CPF, export Excel.

## Points ouverts (à confirmer avec le firmware ou l'utilisateur)

- Dates lues en BCD pour les marqueurs x2, x3 et E3, mais en hexadécimal pour D3 et F3 : l'un des
  deux est probablement faux.
- L'heure des valeurs E, C et T est reconstituée (+1 h par bloc) : un bloc manquant décale les heures.
- Les relèves réelles disponibles n'avaient pas de fichiers EvNR, EC ni R : ces vues ne sont testées
  que sur des données fabriquées.
- V1 : les évènements sont comptés par ligne, pas avec le compteur (dernier champ) ; choix à valider.

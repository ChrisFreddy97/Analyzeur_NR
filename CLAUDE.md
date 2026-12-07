# Traitement des relèves NR : contexte pour Claude

Nom affiché : « Traitement des relèves NR » (anciennement « Analyseur NR »). Le paquet Python reste `analyzeur_nr`,
l'exécutable s'appelle `TraitementRelevesNR.exe`.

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
.\build.ps1                                                   # installeur Windows (dist\)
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

Fait (v0.2) : import V2 et tableaux Détails (Énergie avec ∑ Clients, Crédit, Tension, Évènements NR,
Évènements clients, Recharges), filtres. Vue Commerciale : évènements par client avec les 4 types
fixes, épisodes et frise jour par jour ; même affichage pour les évènements NR dans Technique
(logique commune dans `v2/evenements.py`, tableau dans `ui/events.py`, frise `charts.EventStrip`). Vues Technique et Commerciale
(`v2/technique.py`, `v2/commerciale.py`, `ui/tech_view.py`, `ui/comm_view.py`). Vue Énergie horaire,
propre à l'analyseur, voulue par l'utilisateur hors des vues Technique et Commerciale : plusieurs
clients, conso. par heure par défaut, 7 jours au plus ; et vue Tension horaire, juste en dessous, même style et
même intervalle, sans cumul (`v2/horaire.py`, `ui/hourly_view.py`).

Distribution (v1.0) : `build.ps1` = tests, PyInstaller (mode dossier, fichier de version
`installer/version_info.py`) puis Inno Setup 6 (`installer/TraitementRelevesNR.iss`, installé par
winget pour l'utilisateur) -> `dist\TraitementRelevesNR-Setup-<version>.exe`, à partager avec l'équipe.
Installation sans droits admin ; `AppId` fixe (ne jamais le changer). Version : uniquement
`analyzeur_nr.__version__`, plus une section en tête de `CHANGELOG.md` (vérifié par `tests/test_version.py`),
puis tag git `v<version>`.

Couleurs des évènements : une par type, définies une seule fois (`evenements.EVENT_COLORS`,
`state_color`), à réutiliser. Vue Commerciale : carte « Habitudes de recharge » pour chaque client
(`commerciale.recharge_habit`).

Pas d'export CSV : retiré à la demande de l'utilisateur (l'export Excel reste à faire).

Interface : thème clair **blanc et vert** demandé par l'utilisateur, police moderne (Segoe UI
Variable), défini dans `ui/theme.py` ; garder ce style pour les nouvelles vues (cartes `Card`,
tuiles `StatTile`, graphiques de `ui/charts.py`). Sans relève ouverte : page d'accueil (`ui/welcome.py`),
import au centre, barre latérale, filtres et barre d'outils cachés. Pas de QtCharts (absent de PySide6-Essentials).

Relèves V1 (décembre 2026) : **affichées avec les vues V2 de l'analyseur**, pas avec l'écran V1 de
NanoConnect (demande explicite de l'utilisateur : « tout ce qu'on voit en V2, on doit le voir en V1 »).
`v1/conversion.py` convertit la relève V1 en `ReleveV2` (`version="V1"`) ; aucune vue propre à la V1.
Type V1 / V2 coché sur l'accueil (mémorisé), contenu vérifié à l'import, dossier nommé `NR<n>` sans
date (refus expliqué sinon). Lecture et conversion dans un QThreadPool avec page d'attente (jeton
contre les chargements abandonnés). Filtres V1 : 7 j à 1 an (`details.PERIOD_FILTERS_V1`, pas de
« Tout »). Tension V1 : ligne TENS = instantanée, min, max (confirmé par l'utilisateur) ; par jour : min des
min, max des max, moyenne des instantanées (`TensionRow`). Dates V1 avant 2017 = horloge déréglée, lignes ignorées (`conversion.MIN_YEAR`, demandé par
l'utilisateur). Énergie V1 arrondie au Wh à la conversion (sinon 427.84000000000003 Wh affiché). Forfait V1 : règle de l'application (recharge réussie la plus récente, sinon la plus récente,
sinon fichier forfait_NR), `conversion.client_forfaits`. Forfait inconnu : « INCONNU » en gras et rouge
(`constants.FORFAIT_UNKNOWN`, `is_unknown_forfait`). Les dates V1 de 2022 sont correctes (confirmé). Pas encore testé sur une vraie relève V1.

À faire, dans l'ordre : rapports RS/RDH (TXT et JSON), relèves CPF, export Excel.

## Points ouverts (à confirmer avec le firmware ou l'utilisateur)

- Dates lues en BCD pour les marqueurs x2, x3 et E3, mais en hexadécimal pour D3 et F3 : l'un des
  deux est probablement faux.
- Tension (fichier T) : valeur **instantanée** relevée à chaque heure, pas une moyenne (confirmé par
  l'utilisateur). Une pleine charge brève entre deux relevés n'est donc pas vue.
- L'heure des valeurs E, C et T est reconstituée (+1 h par bloc) : un bloc manquant décale les heures.
- Les relèves réelles disponibles n'avaient pas de fichiers EvNR ni R : ces vues ne sont testées que
  sur des données fabriquées. Un vrai fichier EC (décembre 2026) a montré que chaque `E3` ouvre une
  page de 7 enregistrements (l'application n'en lit qu'un) et que la mémoire EC est circulaire.
- EC : bit `0x40` de l'état (vu en `0x51`) non décodé ; valeur VV de « Puissance dépassée » à confirmer.
- Vue Commerciale : jours analysés = dates distinctes du crédit (l'application compte une entrée par
  valeur de crédit, donc jusqu'à 24 par jour). Écart volontaire listé dans le README, à valider.
- V1 : les évènements sont comptés par ligne, pas avec le compteur (dernier champ) ; choix à valider.

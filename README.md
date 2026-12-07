# Traitement des relèves NR

Logiciel PC d'analyse des relèves NanoConnect. On importe directement le dossier d'une relève, copié
depuis le téléphone (`Documents/NanoConnect/...`). Le logiciel la décode et affiche les analyses
**Technique** et **Commerciale** et les tableaux de **Détails**, comme l'analyse V2 de l'application.

> **État : version 1.0** (voir [CHANGELOG.md](CHANGELOG.md)). Relèves **V2** et **V1** prises en charge. Les relèves CPF sont reconnues
> mais pas encore analysées.

## Installation

### Pour les utilisateurs (sans Python)

Lancez `TraitementRelevesNR-Setup-<version>.exe` et suivez l'assistant. Pas besoin de droits
administrateur : le logiciel s'installe pour l'utilisateur (dans `AppData\Local\Programs`), avec un
raccourci dans le menu Démarrer (et sur le bureau si la case est cochée). Il se désinstalle depuis
Paramètres > Applications.

Pour passer à une nouvelle version, lancez simplement le nouvel installeur : il remplace l'ancienne
version (le logiciel est fermé s'il est ouvert). Les préférences sont gardées.

L'installeur n'est pas signé : au premier lancement, Windows SmartScreen peut afficher « Windows a
protégé votre ordinateur ». Cliquez sur « Informations complémentaires » puis « Exécuter quand même ».

### Pour le développement

Prérequis : Python 3.11 ou plus récent.

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements-dev.txt     # requirements.txt suffit si on ne construit pas l'exe
```

### Construire l'installeur Windows

Prérequis en plus : Inno Setup 6 (`winget install JRSoftware.InnoSetup`).

```powershell
.\build.ps1    # tests, puis dist\TraitementRelevesNR\ (PyInstaller) et dist\TraitementRelevesNR-Setup-<version>.exe (Inno Setup)
```

L'installeur (environ 27 Mo) est le seul fichier à partager. Script de l'installeur :
`installer/TraitementRelevesNR.iss`. Son `AppId` ne doit jamais changer, sinon une nouvelle version
s'installe à côté de l'ancienne au lieu de la remplacer.

### Versions

Le numéro de version (`MAJEUR.MINEUR.CORRECTIF`) est défini une seule fois, dans
`analyzeur_nr/__init__.py`. Il est repris par le titre de la fenêtre, la page d'accueil, les
propriétés de l'exécutable et le nom de l'installeur. Pour sortir une version :

1. changer `__version__` dans `analyzeur_nr/__init__.py` ;
2. ajouter sa section en tête de `CHANGELOG.md` (un test vérifie que les deux concordent) ;
3. commiter, puis marquer le commit : `git tag v1.0.0`, puis `git push origin main --tags` ;
4. lancer `.\build.ps1` et partager `dist\TraitementRelevesNR-Setup-<version>.exe`.

## Lancement

```powershell
python main.py                                  # ouvre la fenêtre
python main.py "C:\chemin\NR74_011126_301126"   # ouvre directement une relève
```

Pour importer une relève, cochez d'abord son type sur la page d'accueil (**Relève V2** ou
**Relève V1**, choix mémorisé), puis utilisez **Importer un dossier…** (`Ctrl+O`) ou glissez le
dossier dans la fenêtre. Nom attendu du dossier :

- V2 : `NR<numéro>_<jjMMaa>_<jjMMaa>` (ex. `NR12_010526_080526`), créé par NanoConnect ;
- V1 : `NR` suivi du numéro, **sans date** (ex. `NR12`), comme dans l'application, avec les
  sous-dossiers ENERGIE, EVENT, FONC, INT, RECHARGE, SERIAL, SOLDE, TENS.

Si le contenu du dossier ne correspond pas au type coché, le logiciel le dit et propose de changer
de type. Un dossier V1 mal nommé est refusé avec l'explication du nom à lui donner.

## Relèves V1

Une relève V1 s'affiche **exactement comme une relève V2** : mêmes vues (Technique, Commerciale,
Énergie horaire, Tension horaire, Détails), mêmes calculs, même style. Au chargement, ses fichiers
texte sont convertis en données V2 (`v1/conversion.py`) :

| V1 | V2 |
|---|---|
| ENERGIE `E;date;Cl01..Cl06` | E01 à E06 (Wh, cumul de la journée) |
| SOLDE `S;date;Cl01..Cl06` | C01 à C06 (crédit en jours) |
| TENS `T;date;instantanée;min;max` | T (valeur instantanée, avec le min et le max de la mesure) |
| EVENT `E;date;état;ID;valeur;compteur` | EvNR (délestages partiels / totaux, tension) et EC (SuspendP → Puissance Dépassée en A, SuspendE → Énergie Épuisée en Wh, Surcharge en A, CreditNul → Crédit Nul ; client = dernier chiffre de l'ID) |
| RECHARGE `R;date;code;type;résultat;client;ID;jours;forfait` | R (recharges réussies : jours achetés, forfait) |

- Tension du jour (vue Technique) : **min des min, max des max, moyenne des valeurs instantanées**.
  Le tableau Détails > Tension affiche les trois valeurs de chaque mesure ; la Tension horaire et la
  « tension haute » (mesures ≥ 14 V) utilisent la valeur instantanée, comme en V2.
- Forfait de chaque client, même règle que l'application (`V1ResultsActivity.latestForfaitId` et
  `clientForfaitName`) : colonne « Forfait » de la **recharge réussie la plus récente**, toutes dates
  confondues ; sinon de la recharge la plus récente, même en échec ; sinon le fichier
  `forfait_NR…` (« Client 1:ECO », « Inconnu » ignoré). Le numéro est traduit en nom (1 ECO,
  2 ECLAIRAGE… 14 FRIGO, 34 CONGEL -10°C). Le forfait apparaît dans l'onglet du client (« Client 01 -
  ECO ») et dans la tuile Forfait de la vue Commerciale, avec sa provenance (« Dernière recharge du
  27/04/2026 » ou « Fichier forfait du NR »).
- Période de la relève : des premières aux dernières mesures (énergie, crédit, tension, évènements).
- **Dates fausses** : les lignes datées d'**avant 2017** (2000, 2010…) viennent d'une horloge de
  contrôleur déréglée (remise à zéro) ; elles sont ignorées dans toutes les catégories (sinon une
  relève irait par exemple du 01/01/2000 au 07/11/2025). Leur nombre est indiqué dans la barre d'état.
- Arrondis : énergie au Wh près (les fichiers V1 ont des décimales, la V2 des Wh entiers), crédit à
  0,1 jour près ; moitié vers le haut, comme l'application.
- Filtres de période : 7, 14, 30, 60, 90 j, 6 mois et 1 an (1 an au plus, comme l'analyse V1 de
  l'application ; pas de « Tout »).
- FONC, INT et SERIAL n'ont pas d'équivalent V2 : ils ne sont pas affichés.
- La lecture et la conversion se font dans un autre thread, avec une page d'attente : une relève
  d'un an (environ 30 000 lignes) se charge en 1 s environ, puis chaque vue s'affiche en moins de 0,1 s.

## Ce que fait la version 1.0

Sans relève ouverte, une page d'accueil occupe toute la fenêtre : zone d'import au centre (glisser le dossier ou bouton « Importer un dossier », Ctrl+O). La barre latérale, les filtres et la barre d'outils n'apparaissent qu'une fois une relève ouverte ; la barre latérale rappelle alors le NR, les dates et le nombre de jours de la relève, avec les boutons « Ouvrir une autre relève » et « Fermer la relève » (Ctrl+W, retour à l'accueil).

La barre latérale a deux sections : **Analyse** (Technique, Commerciale, Énergie horaire, Tension horaire) et
**Détails** (tableaux). La section Détails est repliée : un clic sur son titre l'ouvre ou la referme.
À l'import, la vue Technique s'ouvre, comme dans l'application.

### Analyse

| Vue | Contenu |
|---|---|
| Technique | Bloc « Données techniques du NR » : nombre de jours et de clients (ayant consommé), énergie maximale (avec son jour) et moyenne, tension moyenne (avec le système 12 / 24 V), tension minimale et maximale (avec leur jour), deux décimales pour les tensions ; tout suit le filtre de période. Graphique de la tension journalière (max, moy, min) et de l'énergie journalière (somme des max des clients : courbe lissée avec les lignes de kits 0 à 4, comme l'application). Graphique **tension haute par jour** (propre à l'analyseur) : nombre de mesures horaires ≥ 14 V en montage 12 V, ≥ 28 V en montage 24 V (24 V si la tension max de la relève atteint 20 V, règle de l'application), avec, sous le graphique, le pourcentage de jours de chaque niveau (jours avec des mesures de tension seulement). Code couleur par jour : 0 noir (batterie jamais en pleine charge), 1 orange (à surveiller), 2 à 4 vert (correct), 5 et plus rouge (excès de charge). **Répartition cumulée par kit** (sous l'énergie) : pour chaque kit dont la ligne est visible sur le graphique (0 ≤ 250 Wh, 1 ≤ 360, 2 ≤ 540, 3 ≤ 720, 4 ≤ 1080 ; le Kit 4 est le dernier : des jours au-delà de 1080 Wh laissent sa part sous 100 %), mêmes couleurs que les lignes, jours dont l'énergie journalière tombe dans la tranche et part cumulée des jours ≤ à sa limite. Délestages partiels et totaux : nombre, jours concernés, part jour / nuit (jour : 6 h – 17 h 59), fréquence, record. Tableau journalier repliable (« Plus de détails »). |
| Commerciale (un onglet par client) | Forfait et énergie de base, période et jours analysés. Consommation : max, moyenne, moyenne / forfait, jours avec et sans consommation, répartition normal (≤ 85 % de la base) / tolérance (≤ 115 %) / hors tolérance, graphique coloré par jour. Évolution du crédit en barres (dernière valeur du jour ; orange < 7 j, bleu ≤ 28 j, vert au-delà, comme l'application). Évènements du client (jours concernés par type d'alerte). **Habitudes de recharge** (propre à l'analyseur, chaque client) : répartition 1 à 6 j (orange) / 7 à 28 j (bleu) / plus de 28 j (vert) et habitude dominante. Historique des recharges. |
| Énergie horaire | Courbes heure par heure de l'énergie des clients cochés (plusieurs à la fois, une couleur chacun, plus « ∑ Tous les clients »), sur un intervalle de **7 jours au plus** choisi avec deux listes déroulantes qui ne proposent que les dates présentes dans les fichiers (E pour l'énergie, T pour la tension) (les boutons « ‹ 7 j » et « 7 j › » décalent la fenêtre). Deux modes : **conso. par heure** (par défaut : cumul − cumul de l'heure précédente) ou **cumul depuis minuit** (valeurs brutes, une courbe par jour). Une heure absente laisse un trou dans la courbe. Résumé par client : total, heure de pointe, moyenne par jour. Le filtre de période global ne s'applique pas à cette vue. |
| Tension horaire | Courbe heure par heure de la tension du NR (fichier T, en V), même style et même choix d'intervalle (7 jours au plus) que la vue Énergie horaire, sans mode cumul. Résumé : tension max et min avec leur heure, tension moyenne. Une heure absente laisse un trou dans la courbe. |

### Détails

| Vue | Colonnes | Onglets / filtres |
|---|---|---|
| Énergie | Date · Heure · Val (Wh) | ∑ Clients (par défaut) + Client 01…06 |
| Tension | Date · Heure · Val (V) | — |
| Évènements NR | Date · Heure · État NR · T.Batt | État (NORMAL, Délestage Partiel, Délestage Total) |
| Évènements clients | Date · Heure · Client · État Client · Courant | État, client |
| Recharges | Date · Heure · Type · ID.R · Détails · Infos | Client |

- Filtres de période : **7 j** (par défaut, comme l'application), 14 j, 30 j, 60 j, 90 j, Tout. Restent
  actifs les filtres plus courts que la relève et le premier qui la couvre en entier ; les suivants
  sont grisés (relève de 7 jours : 14, 30, 60 et 90 j grisés ; relève de 32 jours : 90 j grisé). Tout
  reste toujours disponible.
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
    horaire.py                calculs des vues Énergie et Tension horaires (sans interface)
    evenements.py             évènements clients et NR : épisodes, valeurs, frise (sans interface)
  v1/
    releve.py                 chargement d'un dossier NR<n> (nom, sous-dossiers, lecture à la demande)
    conversion.py             conversion d'une relève V1 en relève V2 (sans interface)
  ui/
    theme.py                  thème clair blanc et vert, police
    main_window.py            fenêtre principale (PySide6)
    tech_view.py              vue Technique
    comm_view.py              vue Commerciale
    hourly_view.py            vues Énergie horaire et Tension horaire
    welcome.py                page d'accueil (import au centre)
    icon.py                   logo dessiné par le code : widget, icône de fenêtre, .ico de l'exécutable
    charts.py                 graphiques (QPainter : QtCharts n'est pas dans PySide6-Essentials)
    widgets.py                cartes, tuiles de statistiques
    events.py                 tableau compact des évènements (Commerciale et Technique)
    table_model.py            modèle Qt des tableaux
tests/
  test_v2.py                  décodage et tableaux de détails (données synthétiques)
  test_analyses.py            vues Technique et Commerciale (données synthétiques)
  test_horaire.py             vues Énergie et Tension horaires (données synthétiques)
  test_v1.py                  relèves V1 : nom, conversion, analyses V2 (données synthétiques)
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
| `T_…` | Tension du NR (mV) : valeur instantanée relevée à chaque heure (pas une moyenne) |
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
- **Évènements clients** : la mémoire `EC_` est circulaire. Une fois pleine, les nouveaux évènements
  écrasent les plus anciens : une longue rafale d'alertes peut effacer tout l'historique antérieur.
  L'état `0x51` (bit `0x40`) vu sur une relève réelle n'est pas décodé, et le sens de la valeur VV pour
  « Puissance dépassée » reste à confirmer (0,24 A relevé).

### Différences volontaires avec l'application

- Les fichiers d'évènements (`EvNR_`, `EC_`) ne produisent plus de fausses lignes d'énergie. Dans
  l'application, tout fichier dont le nom commence par « E » est aussi lu comme un fichier d'énergie.
- Dans le filtre d'état des évènements clients, **ACTIF** ne retient plus aussi les lignes
  **INACTIF**.
- Une valeur illisible fait seulement ignorer son bloc. Dans l'application, elle arrête la lecture du
  fichier.
- L'ancien en-tête sans accent (`=== DONNEES BRUTES ===`) est accepté.
- Fichier `EC_` : chaque marqueur `E3` ouvre une page de **7 enregistrements** de 9 octets.
  L'application ne lit que le premier et perd les 6 autres (189 évènements lus sur 3 638 dans une
  relève réelle) ; ici, toute la page est lue. Une date d'évènement est gardée si elle tombe dans la
  période de la relève (± 2 jours), au lieu de « moins de 2 jours d'écart avec l'évènement
  précédent », qui rejetait l'évènement le plus récent d'une mémoire circulaire.
- Vue Commerciale, évènements du client : les **4 types d'alerte** sont toujours affichés (grisés à
  zéro), avec le nombre d'**épisodes** (évènements du même type à moins de 15 min d'écart regroupés,
  car le boîtier répète l'alerte toutes les quelques secondes), l'épisode le plus long et le dernier
  évènement, plus une **frise jour par jour**. L'application n'affiche que les types présents, avec
  leurs jours. Sans crédit ni énergie, les parts sont calculées sur la période de la relève.
  Les info-bulles donnent la valeur relevée avec l'alerte : courant (A) pour Surcharge et Puissance
  dépassée, énergie (Wh) pour Énergie épuisée (moyenne, minimum et maximum s'il y en a plusieurs).
- **Forfait inconnu** (code absent de la table, ou aucun forfait pour le client) : affiché
  « **INCONNU** » en gras et rouge (tuile Forfait, historique des recharges, colonnes Détails et Infos
  des recharges). L'application affiche « F.#<code> » ou « -- ». L'énergie de base reste 250 Wh.
- Vue Technique, **évènements NR** : même affichage (délestage partiel et total, épisodes, frise, tension
  batterie dans les info-bulles) à la place des deux panneaux de l'application. Les statistiques de
  l'application (jour / nuit, fréquence, record) restent affichées sous le tableau.
- Vues **Énergie horaire** et **Tension horaire** : propres à l'analyseur, elles n'existent pas dans l'application. La conso. d'une
  heure vaut le cumul moins celui de l'heure précédente (à 00:00, le cumul lui-même) ; si l'heure
  précédente manque ou si le cumul baisse, l'heure reste vide. « ∑ Tous les clients » n'a de valeur
  que si tous les clients qui ont des données sur l'intervalle en ont une à cette heure.
- Vue Technique : graphique **tension haute par jour** en plus (absent de l'application). Le montage
  est détecté sur toute la relève (l'application le fait sur les jours affichés, pour ses lignes de
  limites) ; une mesure égale au seuil compte.
- Filtres de période : **60 j** en plus, et les filtres plus longs que nécessaire pour couvrir la
  relève sont désactivés (Tout reste disponible). L'application les propose tous et prévient seulement que la
  relève est plus courte.
- Pas de tableau **Crédit** dans les Détails : le crédit de chaque client est dans la vue Commerciale
  (le tableau existe toujours dans `v2/details.py`, il n'est simplement plus dans la barre latérale).
- Vue Commerciale : les **jours analysés** sont les dates distinctes du fichier crédit. L'application
  prend une entrée par valeur de crédit : avec des valeurs horaires, un jour compte jusqu'à 24 fois
  dans le nombre de jours, la répartition normal / tolérance / hors tolérance et les pourcentages
  d'évènements.

- V1 : affichée avec les vues V2 de l'analyseur (voulu par l'utilisateur), pas avec l'écran V1 de
  l'application. Choix du type de relève (V1 / V2)
  sur la page d'accueil ; le contenu du dossier est vérifié avant l'import.
- Graphiques à plus de 120 jours (V1 et V2) : les points ne sont plus dessinés (seulement au survol),
  pour que les courbes restent lisibles.

- Couleurs des évènements : une couleur distincte par type, partout (liste, frise, tableaux de
  détails) : Crédit nul violet, Énergie épuisée bleu, Surcharge rouge, Puissance dépassée orange,
  Délestage partiel ambre, Délestage total rouge foncé (`v2/evenements.py`, `EVENT_COLORS`).

### Comportements repris tels quels (à garder en tête)

- Vue Technique : les jours ne sont pas bornés aux dates du dossier (seul le filtre de période
  s'applique), contrairement aux tableaux de détails.
- Vue Commerciale : le crédit est filtré sur « fin de la relève − N × 24 h », alors que l'énergie, les
  évènements et les recharges le sont sur les N derniers jours avant la donnée la plus récente du
  client.

## Feuille de route

1. Génération des rapports **RS** et **RDH** (TXT et JSON), comme l'application.
2. Relèves **CPF** (`CPF_NR<n>.txt`).
3. Export Excel.

Fait : installeur Windows et gestion de version (1.0) ; vues Technique et Commerciale V2 (0.2) ;
relèves V1.

# Historique des versions

Numérotation `MAJEUR.MINEUR.CORRECTIF` : MINEUR pour de nouvelles analyses ou vues, CORRECTIF pour
des corrections sans nouveauté. La version en tête doit être celle de `analyzeur_nr/__init__.py`.

## 1.0.0 (07/12/2026)

Première version distribuée à l'équipe (installeur Windows). Les versions 0.x étaient des
versions de développement.

- Installeur Windows (`TraitementRelevesNR-Setup-<version>.exe`) : installation sans droits
  administrateur, raccourcis menu Démarrer et bureau, désinstallation, mise à jour par-dessus
  l'ancienne version.
- Numéro de version affiché dans la fenêtre et sur la page d'accueil, inscrit dans les propriétés de
  l'exécutable.
- Relèves **V1** (dossier `NR<n>`) affichées avec les mêmes vues que les V2 : tension instantanée,
  min et max, forfait des clients, lignes datées d'avant 2017 ignorées, filtres de 7 jours à 1 an,
  lecture en arrière-plan.
- Évènements clients et NR : épisodes, frise jour par jour, une couleur par type d'évènement.
- Vue Commerciale : habitudes de recharge de chaque client.
- Forfait inconnu affiché « INCONNU » en gras et rouge.
- Page d'accueil avec choix du type de relève (V1 / V2).

## 0.2.0 (04/12/2026)

- Vues Technique et Commerciale, Énergie horaire et Tension horaire.
- Thème clair blanc et vert.
- Exécutable Windows (PyInstaller).

## 0.1.0 (04/12/2026)

- Import des relèves V2 et tableaux de détails (Énergie, Crédit, Tension, Évènements, Recharges).

# Maquettes du produit

Copie exacte des fichiers de la maquette publiée dans Claude Design :
https://claude.ai/artifact/5jApxw7BpHmr1KPgQrCgef (version du 28/11/2026, `1795823439-ddf7`).

**La référence est la page « Version 2 · documentation »** (fichiers `V2*.dc.html`). Les autres fichiers forment la page « Version 1 (archive) » : ils ne sont plus suivis et restent ici pour l'historique.

## Les huit écrans de référence

| Ordre | Fichier | Écran | Menu |
|---|---|---|---|
| 1 | `V2Accueil.dc.html` | Accueil filtrable (environnement, workspace, projet) | Accueil |
| 2 | `V2Donnees.dc.html` | Catalogue des tables et colonnes (saisie des descriptions), glossaire, données personnelles | Données |
| 3 | `V2FicheTable.dc.html` | Fiche table : Aperçu, Colonnes, Utilisation | Données |
| 4 | `V2Jobs.dc.html` | Liste des jobs | Jobs |
| 5 | `V2FicheJob.dc.html` | Fiche job : analyse du code Java (le cœur du produit) | Jobs |
| 6 | `V2Orchestration.dc.html` | Ce qui est planifié | Orchestration |
| 7 | `V2Lineage.dc.html` | Lineage des données, colonne par colonne | Lineage |
| 8 | `V2LineageJobs.dc.html` | Lineage des jobs et plan d'exécution | Lineage |

`canvas.json` décrit la disposition des planches (pages `v1` et `v2`, titres, ordre).

## Format des fichiers

Ce sont des fichiers au format Claude Design (`.dc.html`) : du HTML avec des styles en ligne, des boucles `sc-for`, des conditions `sc-if` et une classe `Component extends DCLogic` dont `renderVals()` calcule les valeurs affichées. Ils s'appuient sur un moteur fourni par Claude Design (`support.js`), qui n'est pas inclus : **ouverts seuls dans un navigateur, ils ne s'affichent pas correctement.**

- Pour **les voir et cliquer** : ouvrir le lien ci-dessus (mode Play pour naviguer d'un écran à l'autre).
- Pour **les modifier** : dans une conversation claude.ai, en demandant de republier l'artefact.
- Pour **le produit** : ce sont des spécifications visuelles. Les couleurs, polices, textes, données d'exemple et comportements sont décrits dans `DESIGN.md`. On les reproduit dans les gabarits de l'application (Django + HTMX) ; on n'embarque pas ces fichiers dans le produit.

Toutes les données des maquettes sont fictives (« Groupe Distrib », projet VENTES_DWH…).

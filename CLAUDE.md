# CLAUDE.md : contexte du projet Talend Data Catalogue

## Le projet
- Produit vendable à une vingtaine de clients Talend (on-prem avec TAC, Cloud avec TMC).
- Il produit un catalogue de données et un lineage de bout en bout :
  plan → task → artefact → job (et son code Java) → tables → colonnes.
- Atout différenciant : la compréhension fine de Talend (tMap, code Java des tJava, tJavaRow et routines, contextes, TMC et TAC), que les catalogues généralistes (OpenMetadata, DataHub…) n'ont pas. Le produit sert de solution autonome ou alimente ces catalogues (export OpenLineage / OpenMetadata).
- Les décisions complètes sont dans `DECISIONS.md` : le lire avant tout changement d'architecture.

## Les règles
- **Aucune IA dans la chaîne de génération.** Les collecteurs et l'analyseur sont du Python déterministe. Une IA ne peut être qu'une option (explication du code en langage clair).
- **Lecture seule partout** : on n'exécute aucun job, on n'écrit ni dans TMC, ni dans TAC, ni dans les bases.
- **Aucun secret dans le code ni dans Git.** Les jetons et mots de passe passent par des variables d'environnement.
- **Aucune donnée client dans Git** (voir `.gitignore`). Les tests utilisent des jobs d'exemple ou anonymisés.
- **Interface et documentation en français.**
- Python 3.11+. Bibliothèques prévues : lxml, sqlglot, httpx, tree-sitter ; SQLite par défaut ; Django + HTMX + Cytoscape.js pour l'application (pas de build JavaScript).
- **Modèle commun pour l'orchestration** : un connecteur, deux implémentations (TMC par l'API REST, TAC par la MetaServlet). Le reste du code ne doit jamais dépendre de la source.

## L'organisation du produit
- **Niveau global** : accueil, recherche, bases et tables (catalogue partagé entre projets), administration.
- **Niveau projet** (`/projets/<nom>`) : vue d'ensemble, orchestration, jobs et code Java, tables utilisées, lineage, impact, santé.
- Un workspace TMC n'est pas un projet Talend. Les tables n'appartiennent pas à un projet.
- Utilisateurs visés : développeurs Talend, exploitation, métier et data, managers.

## Les commandes
```
pip install -r requirements.txt
python analyzer.py "<dossier process>" catalog.json
python build_site.py catalog.json catalogue.html
python collecte_tmc.py            # jeton dans TMC_TOKEN, région dans TMC_REGION
python -m unittest discover -s tests
```

## L'objectif, à rappeler à chaque séance
Documenter et expliquer l'existant Talend d'un client (pas de monitoring) : ce qui tourne, quand, avec quel code Java, sur quelles tables, avec quel sens métier. Version 1 vendable vite (« audit flash »), version 2 complète. Challenger Mehdi, lui poser des questions, signaler toute meilleure approche.

## L'état actuel (28/11/2026)
- Prototype fonctionnel sur 14 jobs d'exercice (KEYRUS/process/Data_Processing) : lineage colonne, graphes interactifs, contrôles qualité.
- Maquette de référence : page « Version 2 · documentation » de https://claude.ai/artifact/5jApxw7BpHmr1KPgQrCgef (Accueil · Données · Jobs · Orchestration · Lineage).
- Phase A (design, maquettes) close le 28/11/2026. **Phase B en cours** : collecteur TMC `collecte_tmc.py` (lecture seule, bibliothèque standard), à valider sur un vrai TMC.
- **Reprise** : Mehdi lance `collecte_tmc.py` sur son PC (Claude ne peut pas joindre TMC), puis on relit `exports/tmc/<date>/resume.md` ensemble et on branche `orchestration.json` dans l'outil.

## La méthode
- Avancer par petites étapes validées par l'expert Talend (Mehdi).
- Vérifier chaque lineage sur des jobs connus. Ajouter des tests avec le lineage attendu.
- Un commit par étape validée, avec un message clair en français.

# CLAUDE.md : contexte du projet Talend Data Catalogue

## Au début de chaque séance
- Lire `HANDOVER.md`, puis `PROGRESS.md` et `ROADMAP.md`. Lire `DECISIONS.md` (section 0 d'abord) avant tout changement d'architecture ou d'interface.
- **Rappeler l'objectif** : documenter et expliquer l'existant Talend d'un client (pas de monitoring) : ce qui tourne, quand, avec quel code Java, sur quelles tables, avec quel sens métier. Version 1 vendable vite (« audit flash »), version 2 complète.
- **Challenger Mehdi, lui poser des questions**, travailler en expert Talend et data governance, signaler toute meilleure approche, correction, skill ou ajout utile.

## Le projet
- Produit vendable à une vingtaine de clients Talend (on-prem avec TAC, Cloud avec TMC). Un client a l'un ou l'autre, jamais les deux : un seul produit, connecteur choisi par la configuration.
- Il produit un catalogue de données et un lineage de bout en bout :
  plan → task → artefact → job (et son code Java) → tables → colonnes.
- Atout différenciant : la compréhension fine de Talend (tMap, code Java des tJava, tJavaRow et routines, contextes, TMC et TAC), que les catalogues généralistes (OpenMetadata, DataHub…) n'ont pas. **La fiche job est le cœur du produit.** Le produit sert de solution autonome ou alimente ces catalogues (export OpenMetadata / OpenLineage).

## Les règles
- **Aucune IA dans la chaîne de génération.** Les collecteurs et l'analyseur sont du Python déterministe. Une IA ne peut être qu'une option (explication du code en langage clair).
- **Lecture seule partout** : on n'exécute aucun job, on n'écrit ni dans TMC, ni dans TAC, ni dans les bases. Seule exception : la base du catalogue (descriptions saisies).
- **Aucun secret dans le code ni dans Git, ni dans la conversation.** Les jetons et mots de passe passent par des variables d'environnement définies par Mehdi lui-même (`TMC_TOKEN`, `TMC_REGION`). Ne jamais lui demander de coller un jeton.
- **Aucune donnée client dans Git** (voir `.gitignore`). Les tests utilisent des données fictives ou anonymisées.
- **Interface et documentation en français.**
- Python 3.11+. Bibliothèques : lxml (jobs), sqlglot (SQL), tree-sitter (Java) ; bibliothèque standard pour l'API TMC ; SQLite par défaut ; Django + HTMX pour l'application, graphes du lineage en SVG fait main (pas de build JavaScript, aucune bibliothèque JavaScript).
- **Modèle commun pour l'orchestration** : un connecteur, deux implémentations (TMC par l'API REST, TAC par la MetaServlet). Le reste du code ne doit jamais dépendre de la source.
- **Design** : `DESIGN.md` décrit le design réel de l'application ; il peut évoluer (Mehdi attend un design moderne proposé en expert, puis `DESIGN.md` mis à jour). Les maquettes `maquettes/project/V2*.dc.html` sont une référence fonctionnelle, pas visuelle. Ne pas changer une décision fonctionnelle validée sans son accord, ne pas ajouter de fonctionnalité non demandée.

## L'organisation du produit
- Menu : **Accueil · Données · Jobs · Orchestration · Lineage**.
- Filtres environnement, workspace TMC et projet Talend sur presque tous les écrans.
- Un workspace TMC n'est pas un projet Talend. Les tables n'appartiennent pas à un projet (catalogue partagé).
- Utilisateurs visés : développeurs Talend, exploitation, métier et data, managers.

## Les commandes
```
pip install -r requirements.txt
python analyzer.py "<dossier process>" catalog.json
python build_site.py catalog.json catalogue.html      # ouvrir catalogue.html, pas template.html
python collecte_tmc.py [--environnement PROD]        # TMC_TOKEN et TMC_REGION définis par Mehdi
python -m unittest discover -s tests
python manage.py migrate                              # crée la base catalogue.sqlite3 (hors Git)
python manage.py importer_tmc exports/tmc/<date>      # charge une collecte dans l'application
python manage.py importer_base <metadata.json> --base-logique <NOM>   # métadonnées de la base (extracteurs/)
python manage.py runserver                            # ouvrir http://127.0.0.1:8000
```

## L'état actuel (30/11/2026)
- Prototype fonctionnel sur 14 jobs d'exercice (KEYRUS/process/Data_Processing) : lineage colonne, graphes interactifs, contrôles qualité.
- Phase A (design, maquettes) close le 28/11/2026. Maquette de référence : page « Version 2 · documentation » de https://claude.ai/artifact/5jApxw7BpHmr1KPgQrCgef.
- **Phase B en cours** : collecteur TMC écrit et testé sur un faux TMC, **jamais lancé sur un vrai TMC**. Prochaine action : le lancer sur le PC de Mehdi, relire `exports/tmc/<date>/resume.md` avec lui, corriger, puis afficher l'orchestration dans l'outil.
- Dossier de travail et dépôt Git : `D:\IA\Talend_Data_Catalogue`. Incohérences relevées et avis sur les maquettes : `PROGRESS.md`, « Séance de reprise (30/11/2026) ».
- Une discussion Claude Code par étape ; en fin de discussion, mettre à jour `PROGRESS.md` puis commiter.

## La méthode
- Mehdi est expert Talend et débutant avec Claude Code : expliquer chaque commande, pas à pas.
- Avancer par petites étapes validées par Mehdi.
- Vérifier chaque lineage sur des jobs connus. Ajouter des tests avec le résultat attendu.
- Un commit par étape validée, avec un message clair en français.
- Tenir à jour `PROGRESS.md`, `ROADMAP.md` et `DECISIONS.md` à chaque étape.

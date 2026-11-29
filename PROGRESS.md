# PROGRESS.md : l'avancement

État au 30/11/2026.

## Terminé

### Prototype (12/11/2026)
- `analyzer.py` : lecture des `.item` et `.properties`, lineage colonne (tMap, tJavaRow, tJoin avec `lineStyle`), constats qualité et performance.
- `build_site.py` et `template.html` : site statique avec graphes interactifs (glisser, zoom, réorganiser).
- Testé sur 14 jobs d'exercice (KEYRUS/process/Data_Processing) : 77 composants, 270 liens entre colonnes.
- Publié en artefact : « Catalogue Talend KEYRUS », https://claude.ai/artifact/DC1TYdcbDsmgZv3KhHffJa.

### Phase A : design du produit (close le 28/11/2026)
- Modèle de données commun TMC / TAC, identifiants stables, historique : `docs/design/01-modele-de-donnees.md`.
- Arborescence et écrans : `docs/design/02-ecrans.md`.
- Catalogue des règles d'analyse et notation de A à E : `docs/design/03-regles-analyse.md`.
- Maquettes cliquables de la version 2 (huit écrans) : `maquettes/`, décrites dans `DESIGN.md`.
- Décisions : `DECISIONS.md`.

### Phase B : collecteur TMC, code écrit
- `collecte_tmc.py` et `collecteurs/tmc.py` : lecture seule, bibliothèque standard, masquage des secrets, modèle commun, résumé lisible.
- 11 tests avec un faux TMC (`python -m unittest discover -s tests`), tous verts.
- Documentation de l'API Orchestration vérifiée : lien artefact → projet Studio, branche et commit, par `repositorySources`.

### Outillage
- Dépôt GitHub : https://github.com/Mehdi993/Talend_Data_Catalogue (copie locale `D:\claude\talend_catalogue`).
- Plugin code-review installé dans claude.ai ; skill ponytail enregistrée dans le compte.

## En cours

- **Validation du collecteur TMC sur un vrai TMC.** Il n'a encore jamais tourné contre un vrai TMC. Mehdi doit le lancer sur son PC, puis relire `exports/tmc/<date>/resume.md`. Points à confirmer :
  - le lien artefact → projet Studio (`repositorySources`) est-il rempli ?
  - les champs réels des plans (`chart`, `nextStep`, `flows`) correspondent-ils à la documentation ?
  - la forme des prochaines exécutions renvoyées par `run-config/events` ;
  - le volume d'appels et les limites de débit.

## Restant

Par ordre de priorité, voir `ROADMAP.md`.

- Brancher `orchestration.json` dans l'outil (écran Orchestration).
- Phase C : rapprochement artefact ↔ job dans Git, fiche job avec l'analyse Java experte.
- Phase D : collecteur des métadonnées de la base (fichier SQL), lineage des tables, contextes de PROD.
- Base SQLite du catalogue, descriptions saisies, historique.
- Export OpenMetadata.
- Phase F : configuration YAML par client, installation, nuit planifiée.
- Version 2 : lineage colonne, glossaire, données personnelles, utilisateurs et rôles, connecteur TAC.
- Maquettes restantes : page de recherche, administration.

## Écarts connus entre le prototype et la cible

- Le prototype est un site statique généré à partir d'un dossier de jobs, sans base SQLite ni saisie.
- Il ne connaît pas encore l'orchestration TMC ni les métadonnées de base.
- Son interface est celle du prototype, pas encore celle des maquettes V2.

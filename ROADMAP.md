# ROADMAP.md : les prochaines étapes, par ordre de priorité

Rappel de l'objectif : documenter et expliquer l'existant Talend d'un client, sans faire de monitoring. Vendre d'abord la **version 1** sous forme d'**audit flash**.

## Priorité 1 : valider le collecteur TMC sur un vrai TMC (phase B)
1. Mehdi définit `TMC_TOKEN` et `TMC_REGION` dans sa session PowerShell, puis lance `python collecte_tmc.py`. Ajouter `--environnement PROD` pour un premier essai plus rapide.
2. Relire ensemble `exports/tmc/<date>/resume.md` :
   - artefacts par projet ;
   - tasks en retard sur la dernière version publiée ;
   - tasks orphelines ;
   - plans étape par étape.
3. Corriger le collecteur selon les vraies réponses. Ajouter un test pour chaque écart, avec des données anonymisées.
4. Supprimer le jeton temporaire dans TMC.

**Fini quand** : Mehdi reconnaît ses plans, tasks et artefacts dans le résumé.

Fait le 30/11/2026 : première collecte réelle, corrections du collecteur, et **audit de l'orchestration** (`audit_tmc.py`, règles ORCH-01 à ORCH-11, rapport `audit.md`). Reste : relire l'audit avec Mehdi, supprimer le jeton. Horaires des planifications `MULTIPLE` trouvés le 02/12/2026 (`/orchestration/schedules`).

## Priorité 2 : afficher l'orchestration dans l'outil
- Lire `orchestration.json` et produire l'écran « Ce qui est planifié », fidèle à `V2Orchestration.dc.html` : plans triés par prochaine exécution, étapes, tasks, artefact, version, moteur, tasks hors plan.
- Les filtres environnement, workspace et projet viennent des champs du modèle commun.
- Décidé le 30/11/2026 : l'écran est construit directement dans l'**application Django** (pas dans le site statique du prototype).

Fait le 30/11/2026 : socle Django, import d'une collecte, onglets « Ce qui est planifié » et « Audit ». Reste : validation par Mehdi sur ses données ; tri par prochaine exécution quand les horaires `MULTIPLE` seront trouvés ; filtre workspace dans Orchestration si besoin.

Fait le 02/12/2026 : **schéma de chaque plan** dans « Ce qui est planifié » (étapes de haut en bas, tasks en parallèle entre deux barres, branche d'échec), le tableau détaillé restant disponible dessous.

Fait le 02/12/2026 : onglet **Horaires** (journée type de 0 h à 23 h, nom des plans à chaque heure), à partir du détail des planifications TMC.

**À faire plus tard (demandé par Mehdi le 02/12/2026, pas maintenant)** : **comparer les environnements** dans Orchestration. Pour chaque artefact, montrer sa version dans chaque environnement (par exemple DEV, REC, PROD) et signaler les écarts : version différente, artefact absent d'un environnement, task ou plan présent dans l'un et pas dans l'autre. Les données existent déjà dans la collecte (artefacts, tasks et plans par environnement).

## Priorité 3 : relier les artefacts aux jobs de Git (phase C)
- Utiliser `repositorySources` (projet, branche, commit), sinon le nom et la version.
- Signaler l'écart entre la version déployée et Git.

Fait le 30/11/2026 : `collecte_git.py`, rapprochement (93 % sur le projet réel), colonne « Job dans Git » dans Orchestration. Reste : les autres projets du TMC (deux autres projets) si des artefacts en viennent ; règles d'audit sur la branche de publication, si Mehdi les veut.

## Priorité 4 : la fiche job et l'analyse Java experte (phase C, cœur du produit)
Découpage validé le 30/11/2026 : C2 liste des jobs et onglet Résumé (fait), C3 analyse du Java saisi (fait, sans onglet propre depuis le 30/11/2026) et description générée dans le Résumé (fait), C4 onglet « Analyse » et note (fait, 22 règles), C5 onglet « Lineage » (SQL avec sqlglot). Onglet « Flux » fait le 30/11/2026 avec les images du Studio (`.screenshot`) ; un graphe Cytoscape.js cliquable reste possible plus tard.
- Isoler les blocs Java : tJavaRow, tJava, expressions et filtres des tMap, routines.
- Extraire les règles métier, les données personnelles, les valeurs en dur, les variables partagées et les exclusions de lignes.
- Appliquer les règles de `docs/design/03-regles-analyse.md` et calculer la note de A à E.
- Vérifier sur des jobs connus, validés par Mehdi, avec des tests du résultat attendu.

## Priorité 5 : données et lineage des tables (phase D)
- Collecteur de l'export des métadonnées fourni par le DBA, avec une requête prête par SGBD.
- Correspondance schéma → couche, résolution des contextes de PROD, usages job ↔ table.
- Écran Données : catalogue complet, saisie des descriptions, stockage SQLite, historique.

Fait le 01/12/2026 : standard de métadonnées 1.0 et extracteur SQL Server (D1), schéma des tables citées résolu par les contextes et rapprochement avec la base (D2), page Données et fiche table (D4). D3 (tables des requêtes SQL, sqlglot) et D5 (vues, procédures et fonctions) faits le même jour. Lineage des tables par le flux des jobs (graphe d'une table, toute la chaîne) et dépendances de données dans la fiche job, faits le même jour. Idées à décider : signaux « flux à rebours » et « tables alimentées sans table source » ; filtre par schéma avec la limite signalée (avec la correspondance schéma → couche) ; règle d'audit « dépendance de données dans le mauvais ordre ». Reste : lineage colonne (V2), saisie des descriptions, correspondance schéma → couche, export de la base de PROD.

À améliorer dans le lineage (noté le 01/12/2026 avec Mehdi) :
- **Procédures stockées** : analyser leur code (dans l'export de la base) avec sqlglot, comme les requêtes des jobs, pour relier les tables qu'elles lisent à celles qu'elles écrivent. Indispensable chez un client qui fait son ETL en procédures.
- ~~**Fichiers et API**~~ : fait le 01/12/2026 (blocs fichier et API du lineage, détectés par `collecte_git.py`). Option A choisie par Mehdi : détail dans la fiche job (onglet « Fichiers et API »), Lineage centré sur les tables, copies vers l'archive retirées du graphe.
- Hors de portée de la lecture actuelle : SQL calculé à l'exécution (globalMap, Java), autres outils (SSIS, Power BI, scripts).

## Priorité 6 : export OpenMetadata et industrialisation (phase F)
- Export : descriptions validées, glossaire, tags, lineage.
- Fichier YAML de configuration par client, collecte nocturne, installation Windows, Linux ou Docker, en moins d'une journée.
- Une skill « collecte-client » quand la procédure sera stable.

### Liste de contrôle « prêt pour un 2e client » (audit du code du 01/12/2026)
Règle convenue avec Mehdi dès le départ : tout doit fonctionner chez un autre client, sans rien de propre à un client dans le code.
1. **Plusieurs bases de données par client** (ODS dans une base, DWH dans une autre) : aujourd'hui l'application ne prend que la dernière base importée (`LectureBase.derniere()`). Priorité n° 1.
2. **Autres moteurs que SQL Server** : extracteur Oracle et PostgreSQL au standard 1.0 ; schéma par défaut (`dbo`) et dialecte SQL par défaut (T-SQL) selon le moteur de la base, pas en dur.
3. ~~Nom du contexte de référence~~ : fait le 01/12/2026 (`collecte_git.py --contexte PRD,PROD`, PROD par défaut).
4. **Connecteur TAC** (MetaServlet), même modèle commun que TMC.
5. **Plusieurs dépôts Git** par client.
6. **Configuration par client** dans un seul fichier (plateforme, clone et branche, contexte de référence, bases logiques, schémas exclus et techniques), au lieu d'options dispersées.
7. **Une seule commande** qui enchaîne TMC ou TAC, Git, base et imports, lancée chaque nuit.
8. **Serveur de production** : serveur WSGI (waitress sous Windows) et fichiers statiques servis sans DEBUG ; `CATALOGUE_DEBUG` à 0 chez le client (aujourd'hui 1 par défaut pour le serveur de développement).
9. **Règles réglées sur ce premier client, à rendre configurables** : schéma technique proposé automatiquement (table écrite par beaucoup de jobs et jamais lue dans un flux), motifs des appels d'authentification des API.

## Version 2
- Lineage colonne par colonne (mode focus).
- Glossaire confronté au code.
- Inventaire des données personnelles.
- Utilisateurs et rôles (contributeur, data steward).
- Connecteur TAC (MetaServlet), dans le même modèle commun.
- Restaurer une ancienne collecte depuis l'écran (décision de Mehdi, 05/12/2026) : réservé à un administrateur (après « Utilisateurs et rôles »), restaure un état complet (Git et TMC de la même date), en arrière-plan avec avancement, confirmation, bandeau visible de tous tant qu'un ancien état est affiché, avertissement si la collecte vient d'une version antérieure de l'outil. Aujourd'hui : réimport par la commande `importer_git`.
- Règle de conservation des collectes sur le disque (`exports/git`, ~140 Mo par collecte chez VGRF), réglable par client.

## À maquetter plus tard
- La page de résultats de la recherche.
- L'administration (connexions, collectes, utilisateurs et rôles), à faire en même temps que la gestion des utilisateurs.

## Côté business (questions ouvertes)
1. Premier client pilote : lequel, TMC ou TAC, combien de projets et d'environnements ?
2. Compte de service TMC en lecture seule, ou jeton personnel ?
3. Où sont les dépôts Git des clients (GitHub, GitLab, serveur interne), et quelle branche correspond à la PROD ?
4. Qui fournit l'export des métadonnées, et pour quels SGBD ?
5. Prix et durée d'un audit flash.
6. Juridique : un nom de produit sans la marque Talend, le contrat de partenaire Qlik, une clause sur l'usage de jobs clients anonymisés pour les tests.

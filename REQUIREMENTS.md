# REQUIREMENTS.md : les besoins fonctionnels et techniques

Légende : **[V1]** version 1 du produit (vendable vite, l'« audit flash »), **[V2]** version 2, **[Plus tard]** prévu mais non planifié.

## 1. Le besoin

Les clients Talend (environ 20, on-prem avec TAC ou Cloud avec TMC) ne savent pas précisément ce qui tourne chez eux, ni ce que fait le code. L'outil **documente et explique l'existant** : ce qui tourne, quand, avec quel code Java, sur quelles tables, avec quel sens métier.

- Le client n'a pas de catalogue de données : l'outil est la solution.
- Il en a un (OpenMetadata ou équivalent) : l'outil l'alimente par export.
- **Ce n'est pas un outil de monitoring.** Le suivi des exécutions reste dans TMC ou TAC.
- Utilisateurs : développeurs Talend, exploitation, métier et data, managers.

## 2. Les besoins fonctionnels

### Périmètre et navigation
- **[V1]** Menu : Accueil · Données · Jobs · Orchestration · Lineage.
- **[V1]** Filtres **environnement, workspace TMC et projet Talend** en haut de l'accueil. Ils suivent l'utilisateur sur presque tous les écrans. Un TMC contient plusieurs projets.
- **[V1]** Chez un client TAC, il n'y a pas de workspace : le filtre se limite à l'environnement et au projet.
- **[Plus tard]** Une page de résultats de recherche (tables, colonnes, jobs, plans).

### Accueil
- **[V1]**
  - chaîne de données Sources → ODS → DWH → Datamarts, avec le nombre de tables et de jobs ;
  - ligne d'orchestration : plans, tasks, prochain plan, versions en retard ;
  - « Ce que le code Java révèle » ;
  - qualité des jobs ;
  - changements depuis la dernière lecture ;
  - cartes projet.

### Données
- **[V1]** Catalogue de **toutes** les tables et colonnes du fichier SQL du client, qu'un job les utilise ou non, groupées par couche. Couches paramétrables par client (schéma → couche).
- **[V1]** Saisie des **descriptions métier** des tables et des colonnes, directement dans l'application.
- **[V2]** Le circuit de validation, avec les rôles contributeur et data steward. Le détail sera défini avec la gestion des utilisateurs.
- **[V1]** Règles de saisie :
  - les descriptions sont stockées dans le catalogue, jamais dans la base du client ;
  - une collecte ne les écrase jamais ;
  - chaque modification est historisée (auteur, date).
- **[V1]** Signaux : sans description, données personnelles, table écrite mais jamais relue, table sans aucun job.
- **[V1]** Export du catalogue (Excel, OpenMetadata). **Pas d'import** dans cette page. La reprise d'un dictionnaire existant pourra devenir un outil d'administration.
- **[V2]** Une colonne copiée à l'identique hérite de la description de sa source, marquée « héritée » jusqu'à validation.
- **[V2]** Glossaire métier confronté aux règles extraites du code. Un écart est signalé comme un constat, jamais corrigé automatiquement.
- **[V2]** Inventaire des données personnelles :
  - chemin de la donnée, de la source à l'export ;
  - traitement dans le code ;
  - purge trouvée ou absente ;
  - sortie du SI ;
  - statut DPO.

  Ce sont des indices, pas une certification RGPD.

### Fiche table
- **[V1]** Aperçu : description, responsables, mise à jour prévue (job ← task ← plan, heure), règles à connaître, origine et destination, utilisation par les jobs, impact d'un changement.
- **[V2]** Colonnes : origine, transformation, confiance (Certain, Résolu par le contexte, Déduit du Java, Manuel) ; colonnes jamais lues.

### Jobs
- **[V1]** Liste des jobs : couche, quand il tourne (plan et heure, sous-job tRunJob, jamais planifié), version déployée comparée à Git, contenu du code (blocs Java, règles métier, données personnelles), note de A à E. Filtres, tri, alertes.
- **[V1]** **Fiche job (le cœur du produit)** :
  - onglets Résumé, Flux, Analyse, Lineage (l'onglet Code Java : analyse est retiré le 30/11/2026, `DECISIONS.md` § 0) ;
  - description du job générée sans IA dans le Résumé ;
  - isolement des blocs Java : tJavaRow, tJava, expressions et filtres des tMap, routines appelées ;
  - annotation ligne par ligne : règles métier, données personnelles, valeurs en dur, variables partagées (`globalMap`, `context`), contrôles cachés et exclusions de lignes, risques.
- **[V1]** Analyse statique du job :
  - fiabilité, performance, bonnes pratiques Talend, sécurité, documentation ;
  - note de A à E ;
  - règles paramétrables par client (`docs/design/03-regles-analyse.md`).

### Orchestration
- **[V1]** « Ce qui est planifié » :
  - tous les plans et tasks planifiés, triés par prochaine exécution ;
  - plans dépliables en étapes : mode parallèle ou seul, condition, gestion des échecs ;
  - puis en tasks : artefact cliquable vers la fiche job, version, moteur ;
  - tasks hors plan.
- **[V1]** Audit de l'orchestration (demandé par Mehdi le 30/11/2026), pour que le client nettoie son TMC ou son TAC :
  - artefacts utilisés par aucune task, versions accumulées, artefacts sans lien avec Git ;
  - tasks non planifiées et hors plan, tasks planifiées seules, risque de double lancement, éléments en pause ;
  - une gravité et une recommandation par constat ; les éléments sont des **candidats**, à confirmer avec l'exploitation.
  - Règles ORCH-01 à ORCH-11 : `docs/design/03-regles-analyse.md`. Code : `audit_tmc.py`.
- Pas de frise de 24 heures, pas de statut d'exécution.

### Lineage
- **[V1]** Lineage au niveau des tables, Source → ODS → DWH → DTM, avec Amont, Aval et Les deux.
- **[V2]** Lineage colonne par colonne :
  - mode focus pour les grandes tables (200 colonnes et plus), avec « + N autres colonnes » ;
  - jobs affichés sur le chemin ;
  - panneau de détail avec le code Java.
- **[V1]** Vue « Jobs » : plan d'exécution (plan → étapes → tasks → artefacts) et graphe des jobs déplaçable comme dbt, avec les dépendances entre plans.

### Export
- **[V1]** OpenMetadata :
  - descriptions validées ;
  - règles vers le glossaire ;
  - données personnelles vers les tags de classification ;
  - lineage.
- **[Plus tard]** OpenLineage.

## 3. Les besoins techniques

- **Python 3.11 ou plus**, déterministe, **sans IA** dans la chaîne de génération.
- **Lecture seule** chez le client : TMC, TAC, Git et bases.
- **Installation rapide** : un fichier de configuration, trois accès en lecture seule (TMC ou TAC, Git, export des métadonnées par le DBA), aucun code spécifique au client. Objectif : un premier catalogue en moins d'une journée.
- **Fonctionne hors ligne**, chez le client, sous Windows ou Linux, avec Docker en option.
- **Aucun secret** dans le code ni dans Git : variables d'environnement.
- **Aucune donnée client** dans Git. Les tests utilisent des données fictives ou anonymisées.
- **Interface et documentation en français.**
- Collecte rejouable chaque nuit et horodatée.
- Clés stables pour rattacher les saisies manuelles aux objets collectés.
- Tenue en charge : tables de 200 colonnes et plus, plusieurs centaines de jobs, plusieurs projets.

## 4. Les entrées à demander à chaque client

- **Talend** : dépôt Git du projet, branche de PROD, version de Talend (7.3, 8.0…).
- **Orchestration** : TMC (région et compte de service en lecture seule) ou TAC (URL et compte en lecture seule), environnement de référence.
- **Base** : export des métadonnées par le DBA (tables, colonnes, vues, code des procédures), SGBD, rôle de chaque schéma.
- **Application** : rôles voulus, type de connexion (comptes simples, AD ou SSO), hébergement.

## 5. Hors périmètre

- Concurrencer les grands catalogues : workflows complets, connecteurs vers tous les outils.
- Profiler les données. On n'a pas accès aux bases, et c'est voulu.
- Promettre un lineage colonne complet. On affiche la confiance.
- Certifier la conformité RGPD.
- Le monitoring des exécutions.

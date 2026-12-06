# PROGRESS.md : l'avancement

État au 30/11/2026.

## Terminé

### Prototype (12/11/2026)
- `analyzer.py` : lecture des `.item` et `.properties`, lineage colonne (tMap, tJoin avec `lineStyle`, tAggregate, tSplitRow, tReplace, composants passe-plat), constats qualité et performance. **Le tJavaRow n'est pas traité** (corrigé le 30/11/2026 : l'ancienne mention était fausse).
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
- Dépôt GitHub : https://github.com/Mehdi993/Talend_Data_Catalogue.
- **Depuis le 30/11/2026, le dossier de travail est `D:\IA\Talend_Data_Catalogue`**, relié à GitHub (branche `main`). L'ancien dossier `D:\claude\talend_catalogue` n'est plus utilisé.
- `hors_git/` (sorties du prototype issues du transfert) est exclu de Git.
- Plugin code-review installé dans claude.ai ; skill ponytail enregistrée dans le compte.
- Méthode : une discussion Claude Code par étape. À la fin de chacune, mettre à jour ce fichier (et `DECISIONS.md` si besoin), puis commiter.

## Séance de reprise dans Claude Code Desktop (30/11/2026)

### Incohérences relevées dans l'existant
1. **tJavaRow non traité** : `analyzer.py` ne contient aucune analyse de tJavaRow, tJava ni `globalMap`. Les 14 jobs d'exercice n'en contiennent pas. L'analyse Java, cœur du produit, n'a aucune ligne de code. Il faut des jobs réels anonymisés avec du Java (tJavaRow, tJava, routines) pour les tests.
2. **V1 « site statique » contre saisie des descriptions** : la V1 exige la saisie historisée des descriptions (SQLite). Un site statique ne le permet pas : il faut une application (Django) dès la V1. À trancher avec Mehdi (priorité 2).
3. **« En retard »** : le champ `en_retard` du collecteur compare la version de la task à la dernière version publiée dans TMC, pas à Git. Les maquettes parlent de « retard sur Git » (phase C). Nommer différemment les deux notions à l'écran.
4. **« Durée habituelle »** (fiche job, modèle 01) : elle suppose de lire les exécutions, ce que le collecteur ne fait pas et qui frôle le monitoring. À décider.
5. **Prochaines exécutions** : `DECISIONS.md` cite `POST …/events/search`, le collecteur appelle `GET …/run-config/events` (il refuse tout POST). À vérifier sur le vrai TMC.
6. `analyzer.py` fixe en dur `"project": "KEYRUS"` et le `scope`. Pas de résolution des contextes ni d'analyse SQL (sqlglot et tree-sitter pas encore installés).
7. `docs/design/02-ecrans.md` contient encore la frise de 24 heures et les statuts d'exécution (signalé par le bandeau, corps non nettoyé).

### Avis sur les maquettes V2 (Mehdi ne les aime pas trop : trop chargées, aspect visuel, navigation)
Recommandations proposées, **non encore validées** (aucune maquette modifiée) :
- Faire une **maquette V1 resserrée** (5 écrans) au lieu de construire la V2 ; garder la V2 comme cible.
- Ajouter le **livrable de l'audit flash** : un rapport de synthèse imprimable (constats, risques, recommandations).
- **Accueil** : une seule question (« que dois-je regarder ? ») : chaîne de données, 3 ou 4 chiffres, 5 constats. Une seule recherche, un seul sélecteur de périmètre (aujourd'hui en double).
- **Filtres** : Environnement · Projet dans l'en-tête (PROD par défaut) ; le workspace seulement dans Orchestration.
- **Fiche job** : onglet Résumé par défaut (environ 60 % des jobs n'ont pas de Java) ; onglet Java seulement s'il y a du Java ; retirer l'encadré commercial « Un catalogue classique voit… ».
- **Fiche table** : documenter la version déployée en PROD et signaler l'écart avec Git (la maquette décrit la version Git).
- **Lineage** : déplacer le « Plan d'exécution » dans Orchestration ; garder le Lineage pour les données.
- **Orchestration** : ajouter les tables alimentées par chaque plan et les dépendances entre plans.
- **Données** : prévoir le cas sans export DBA (table connue seulement par les jobs).
- Prévoir les états vides, « non résolu » et les gros volumes.
- La maquette ne bloque pas la collecte TMC (le collecteur n'a pas d'interface).

Les fichiers `.dc.html` ne s'affichent que dans claude.ai (Claude Design). Le navigateur intégré de Claude Code n'était pas connecté à claude.ai : la revue visuelle se fera sur des captures d'écran fournies par Mehdi. Une maquette V1 en HTML autonome (lisible partout) a été proposée.

### Première collecte sur un vrai TMC (30/11/2026)
- Lancée depuis le PC de Mehdi, jeton dans une variable utilisateur Windows : 540 appels GET, aucune écriture. 3 environnements (default, REC, DEV), 16 workspaces, 3 projets, 135 artefacts, 167 tasks, 28 plans.
- Écarts avec la documentation, corrigés avec des tests (16 tests verts) :
  - lien vers Git dans `repository` (pas `repositorySources`) : 111 artefacts sur 135 reliés à un projet, une branche et un commit ;
  - artefact d'une task et d'une étape de plan dans `artifact` (pas `artifactBase`) ;
  - déclencheurs `MANUAL` et `MULTIPLE` traduits ;
  - « en retard » seulement si la version de la task est plus ancienne que la dernière publiée (cas réel : task en 0.1.6, artefact listé en 0.1.5).
- Questions ouvertes : 47 planifications `MULTIPLE` sans horaires dans `run-config` (où TMC range-t-il le détail ?) ; 24 artefacts sans projet Studio ; la liste des plans contient déjà le `chart` (28 appels évitables).
- Les données lues sont celles d'un vrai client : elles restent dans `exports/` (hors Git).

### Audit de l'orchestration (30/11/2026)
- Demandé par Mehdi : aider le client à nettoyer son TMC (artefacts inutilisés, tasks non planifiées ou hors plan, recommandations).
- `audit_tmc.py` lit `orchestration.json` (modèle commun, donc valable aussi pour TAC) et écrit `audit.json` et `audit.md`. Lancé automatiquement par `collecte_tmc.py`, ou seul : `python audit_tmc.py exports/tmc/<date>`.
- 11 règles ORCH-01 à ORCH-11 (`docs/design/03-regles-analyse.md`), 7 tests, 23 tests verts au total. Le modèle commun reçoit le champ `en_pause` (tasks et plans).
- Sur la collecte réelle : 218 constats, dont 3 erreurs (risque de double lancement), 111 alertes et 104 infos.

### Application Django et écran Orchestration (30/11/2026)
- Socle Django 5.2 (`manage.py`, `catalogue_web/`, `noyau/`, `orchestration/`), SQLite `catalogue.sqlite3` hors Git. Menu Accueil · Données · Jobs · Orchestration · Lineage ; filtres Environnement et Projet dans l'en-tête.
- Modèle commun corrigé : clé stable des artefacts (`orch:tmc:<env>:artefact:<id>`), task → plans par clé stable, champ `job` (phase C) vide. L'audit affiche toujours le nom des plans.
- `python manage.py importer_tmc exports/tmc/<date>` : collecte réelle importée (135 artefacts, 167 tasks, 28 plans, 218 constats).
- Orchestration, onglet « Ce qui est planifié » : plans en accordéon, un tableau par plan avec une ligne par étape (parallèle, échec), task, artefact, version (pastille si plus récente publiée dans TMC), projet · branche · commit, moteur ; tasks planifiées hors plan ; lien vers ORCH-03 pour les tasks ni planifiées ni dans un plan.
- Onglet « Audit » : constats regroupés par règle, recommandation, filtres gravité et règle (plus les filtres de l'en-tête).
- 34 tests verts (dont 9 pour l'application, base en mémoire).
- Choix faits avec Mehdi : environnement « Tous » par défaut (son TMC n'a pas de « PROD »), liste déroulante pour en choisir un ; Audit en onglet d'Orchestration ; chaque import = une photo datée ; HTMX, Cytoscape.js et IBM Plex ajoutés seulement quand une fonction en aura besoin.
- Limites connues : plans triés par nom (aucune prochaine exécution collectée) ; 27 plans sur 28 en « Planification multiple » sans horaire ; Accueil provisoire.

### Phase C, partie 1 : artefacts reliés aux jobs de Git (30/11/2026)
- Mehdi a cloné lui-même le dépôt du projet principal de son TMC dans `D:\IA\code_source\` (hors du produit), branche de PROD `main`.
- `collecte_git.py` + `collecteurs/git.py` : lecture seule (5 commandes Git de lecture, aucun checkout), 476 jobs dans `main`, 42 commits cités par TMC tous présents dans le clone, en moins de 2 minutes. Mode réduit possible sans `.git` (zip).
- `collecteurs/rapprochement.py` : **125 artefacts sur 135 reliés (93 %)** : 87 par commit, 36 par nom et version (dont les 24 sans lien Git dans TMC), 2 par nom.
- Écarts avec Git : 43 jobs modifiés dans `main` depuis la publication, 7 publiés depuis une autre branche et différents de `main`, 36 absents de `main` (publiés depuis une branche de travail).
- 10 artefacts non reliés, à juste titre : 7 jobs absents du commit cité par TMC (publiés depuis le Studio avant d'être commités ?) (dont un job présent dans 3 dossiers) ; 3 jobs jamais présents dans Git, toutes branches confondues (code seulement sur un poste ?).
- Application `jobs` (tables `LectureGit`, `Job`), commande `importer_git`, colonne « Job dans Git » et taux dans « Ce qui est planifié ». lxml n'est pas utilisé par le collecteur Git (bibliothèque standard).
- 43 tests verts (7 pour le collecteur Git sur un faux dépôt créé par le test, 2 pour l'application).
- Pistes proposées à Mehdi, non faites : règles d'audit « publié depuis une autre branche que la PROD » et « publié sans être commité ».

### Phase C, étape C2 : liste des jobs et fiche job, onglet Résumé (30/11/2026)
- Choix par défaut (questions laissées ouvertes à Mehdi) : analyse de la branche de PROD ; joblets listées par leur nom ; tLogRow et composants désactivés en simple information ; tests sur des `.item` fictifs.
- `collecteurs/contenu_job.py` : contenu de chaque job (composants, désactivés, Java, tMap, joblets, sous-jobs tRunJob reliés par identifiant Talend, procédures stockées, tables du paramètre `TABLE`, nombre de requêtes). Branché dans `collecte_git.py`.
- Page Jobs : « quand il tourne » d'après l'orchestration (plan, task planifiée, sous-job, task manuelle, jamais planifié), recherche, filtres, écart avec Git. Fiche job, onglet Résumé ; les autres onglets sont affichés grisés. L'artefact de l'écran Orchestration mène à la fiche.
- Sur le projet réel (476 jobs) : lecture sans erreur ; 103 sous-jobs reliés sur 104 (le dernier est dans un projet de référence absent du dépôt) ; 719 procédures stockées, 1 176 tables ; joblets reconnues, y compris celles d'un projet de référence (version « 0.1 » du nœud), sans confondre les composants Salesforce du nouveau framework (version « 1 »).
- Quand ils tournent : 46 lancés par un plan, 18 par une task planifiée, 61 sous-jobs d'un job lancé, 4 tasks manuelles, **347 jamais planifiés** (dont 24 sous-jobs appelés seulement par des jobs jamais planifiés).
- 47 tests verts.

### Phase C, étape C3 : analyse du Java, puis description générée (30/11/2026)
- **Revu le jour même avec Mehdi** : l'onglet « Code Java : analyse » est retiré (peu utile, voir `DECISIONS.md` § 0). Le moteur d'annotation est gardé pour Analyse et Lineage. À la place, `jobs/description.py` génère sans IA la description de chaque job dans le Résumé (ce qu'il lit, écrit, appelle, quand il tourne, points d'attention) ; 5 tests avec résultat attendu. Utile surtout pour les 297 jobs sans description dans le Studio.
- Historique de l'onglet retiré :
- Demande de Mehdi : Talend génère le Java ; on n'affiche que le code saisi dans les tJava, tJavaRow et tJavaFlex, enrichi d'explications, pas tout le Java généré.
- `collecteurs/java_talend.py` : annotation déterministe ligne par ligne (contexte, globalMap, affectations, routines, valeurs en dur, SQL, données personnelles, risques, console), commentaires ignorés. 5 tests avec résultat attendu, 53 tests verts au total.
- Sur le projet réel : 1 450 blocs (1 333 tJava, 103 tJavaRow, 14 tJavaFlex) ; 240 affectations (lineage déduit du code) ; 66 valeurs en dur (49 dates, 17 chemins) ; **14 risques dont 13 secrets affichés dans la console** ; 3 064 accès globalMap, 1 960 affichages console. `jobs.json` pèse 10 Mo.
- Pas encore fait : expressions et filtres des tMap, code des routines du projet, explication en langage clair (option IA, hors chaîne).

### Phase C : onglet « Flux » avec les images du Studio (30/11/2026)
- Idée de Mehdi : montrer le job tel qu'il apparaît dans le Studio. Pas d'API nécessaire : le Studio enregistre à chaque sauvegarde un fichier `.screenshot` dans Git, avec l'image du job et de chaque tMap.
- `collecteurs/images_job.py` + collecteur Git : extraction des images de la version retenue (job et tMap actifs) dans `exports/git/<date>/images/`. Application : onglet Flux de la fiche (image du job cliquable en taille réelle, mappings des tMap dépliables).
- Projet réel : 469 jobs sur 476 ont leur image, 854 images en tout (74 Mo par lecture, hors Git). 59 tests verts.
- Limites : image de la dernière sauvegarde dans le Studio (en principe identique au `.item` du même commit) ; image fixe, pas de graphe cliquable (Cytoscape.js reste possible plus tard). Chaque lecture Git recopie les images : penser à supprimer les anciens dossiers `exports/git/<date>/`.

### Phase C, étape C4 : onglet « Analyse » et note de A à E (30/11/2026)
- Gravités de `03-regles-analyse.md` reprises telles quelles (choix de Mehdi) ; méthode d'expert : un constat par règle et par job, 22 règles construites (`collecteurs/regles_job.py`, `jobs/analyse.py`), 4 tests de règles et 1 test d'écran.
- Corrections faites en vérifiant sur le projet réel : B04 « plus de 5 sous-jobs » abandonné (394 jobs touchés à tort) ; S01 ne prend plus l'option « masquer les mots de passe » du tContextDump pour un mot de passe.
- Projet réel : note moyenne **90/100**, 281 A et 195 B. Constats les plus fréquents : B08 contexte inutilisé (315 jobs), D01 non documenté (297), R03 composants désactivés (250), R04 erreur base ignorée (198), B03 composants non renommés (194), R05 pas de gestion d'erreur (166), **S01 mot de passe enregistré dans le job (120)**, B02 valeurs en dur (111).
- À discuter avec Mehdi : le barème est indulgent (un job qui contient un mot de passe garde B).
- Demande de Mehdi (même jour) : comprendre les catégories et les lettres, statistiques générales, performance plus riche et lisible. Fait : note par catégorie selon le défaut le plus grave, légende A à E, page « Analyse du projet », 6 règles de performance de plus (P07 à P12, lues dans les tMap et les sorties base) avec l'impact de chaque défaut. 67 tests verts.
- Projet réel, jobs qui tournent (129) : moyenne 89/100 ; Fiabilité E (85 % des jobs avec une alerte ou une erreur), Sécurité C (26 %), Performance B (12 %), Bonnes pratiques B (12 %), Documentation A. Performance, tous jobs : 56 jobs en « insert ou update » ligne à ligne, 67 en mise à jour ligne à ligne, 47 avec des connexions répétées, 3 requêtes dans une boucle, 1 lookup relu à chaque ligne, 1 produit cartésien.

### Design global (30/11/2026)
- Demande de Mehdi : améliorer le design (couleurs, filtres), en expert design et data governance, et vérifier la recherche.
- Constats : couleurs des notes différentes de `DESIGN.md`, trois rangées de filtres empilées, pas de recherche globale (seulement dans la liste des jobs), Accueil presque vide, périmètre peu lisible.
- Fait : feuille de style réécrite avec des variables (couleurs de `DESIGN.md`) ; en-tête avec recherche globale et périmètre en une pastille ; barre de filtres unique (Jobs, Audit) ; filtre « Qui tournent » ; Accueil « Vue d'ensemble » (5 chiffres, 6 signaux : mots de passe, version différente de Git, insert ou update ligne à ligne, jobs jamais planifiés, jobs non documentés, tasks oubliées) ; recherche globale avec résultats groupés et terme surligné ; tableaux qui défilent sur écran étroit. 69 tests verts.

### Design moderne (30/11/2026)
- Mehdi : `DESIGN.md` et les maquettes ne sont pas une règle ; il attend un design moderne proposé en expert.
- Fait : barre latérale sombre (menu avec icônes SVG dessinées dans la page, sources lues en bas), barre haute collante avec recherche globale (Ctrl K ou /) et périmètre, nouveaux jetons (accent indigo, surfaces claires, ombres légères, notes A à E), chiffres clés et signaux avec pictogrammes, tableaux et puces modernisés, affichage téléphone. `DESIGN.md` réécrit (§ 1 à 5). 69 tests verts.

### Phase D, étape D1 : standard de métadonnées et import de la base (01/12/2026)
- Mehdi a écrit un extracteur SQL Server (requête `FOR JSON` sur les catalogues système, lecture seule) et l'a lancé sur la base de REC : `D:\IA\TDC\metadata.json` (30 Mo, hors Git). Objectif à long terme : un extracteur universel, quatre moteurs, un seul format.
- Son format devient le **standard 1.0** (`docs/design/04-metadonnees-base.md`) ; la requête entre dans le dépôt (`extracteurs/sqlserver.sql`, en-tête corrigé : pas d'IA).
- `collecteurs/base.py` (lecture, vérification, clé stable) ; application `donnees` (`LectureBase`, `ObjetBase`) ; commande `importer_base`. 6 tests sur un export fictif, 75 tests verts.
- Export réel importé (base logique choisie par Mehdi) en 2 secondes : 4 schémas (ODS, DWH, DTM vide, AUDIT), 589 tables, 55 vues, 7 procédures, 2 fonctions, 26 750 colonnes ; 113 tables vides, 64 de plus d'un million de lignes ; **aucune description dans la base**, aucune clé étrangère, 84 tables avec clé primaire.
- Premier rapprochement par le nom seul (pour mesurer) : sur 346 tables citées par les jobs, 224 trouvées dans un seul schéma, 38 dans plusieurs (il faut le schéma du composant), 75 absentes (surtout SAS et ADM, que ce projet n'analyse pas), 9 noms dynamiques.
- Constats pour la suite : le schéma vient presque toujours d'une variable de contexte (`DB_SCHEMA = context.AzureSqlDatabase_Schema_ODS`…), dont les groupes de contexte de Git donnent la valeur ; la plupart des tables lues sont dans les requêtes SQL (2 947 requêtes, le paramètre `TABLE` d'un `tMSSqlInput` n'est pas fiable) ; les 719 appels de procédures ne visent que 9 procédures du framework de logs.

### Phase D, étape D2 : schéma des tables citées et rapprochement avec la base (01/12/2026)
- `collecteurs/contenu_job.py` : schéma de chaque table (nom, sinon connexion utilisée, sinon composant), contextes du job calculés (PROD, sinon le contexte par défaut), confiance certain, résolu ou non résolu. `collecteurs/rapprochement_tables.py` et `donnees/usages.py` : reliée, absente de la base, ambiguë, non résolue, ignorée.
- Choix de Mehdi pour ce projet : schémas SAS et ADM exclus (option `--ignorer-schemas` de l'import, pas l'extracteur) ; un job n'est masqué que s'il ne touche que ces schémas.
- Fiche job : colonne « Dans la base » dans le tableau des tables. 6 tests de plus, 81 tests verts.
- Projet réel (876 couples job ↔ table distincts) : **694 reliés (79 %)**, presque tous par le contexte (confiance « résolu ») ; aucun nom ambigu ; 48 ignorés (SAS, ADM) ; 15 jobs masqués ; 109 absents de la base de REC (tables de DWH, ODS et AUDIT absentes de l'export, schéma FINANCE_STG non exporté) ; 25 non résolus (connexions venant d'une joblet ou d'un autre job, noms calculés par globalMap).

### Phase D, étape D4 : page Données et fiche table (01/12/2026)
- Mehdi : FINANCE_STG exclu aussi (réimport avec `--ignorer-schemas SAS,ADM,FINANCE_STG`) : 17 jobs masqués, 87 tables citées absentes de la base.
- Page Données : 589 tables et 55 vues, **278 lues ou écrites par au moins un job**, 366 sans job, 113 vides ; filtres schéma et signal ; vue des tables citées mais absentes (avec la raison et les jobs). Fiche table : volume, clé primaire, jobs qui l'écrivent ou la lisent et quand ils tournent, colonnes avec leur type, index, dépendances et code des vues. Tables cliquables depuis la fiche job et la recherche (qui trouve aussi les tables sans job). 2 tests d'écran de plus, 83 tests verts.
- Constat qui confirme D3 : des `tMSSqlInput` gardent dans le paramètre Table un nom périmé (par exemple une table cherchée dans AUDIT alors qu'elle est dans DWH) ; « Lue par » ne sera fiable qu'avec l'analyse des requêtes SQL.

### Phase D, étape D3 : tables des requêtes SQL avec sqlglot (01/12/2026)
- Accord de Mehdi : sqlglot installé (30.35, ajouté à `requirements.txt`). `collecteurs/sql_job.py` recompose le SQL de l'expression Java (contexte résolu, reste remplacé par un marqueur) et en tire les tables écrites et lues ; branché dans `contenu_job.py`. Un composant d'entrée qui a une requête n'utilise plus son paramètre Table (souvent périmé). 8 tests avec résultat attendu, 91 tests verts.
- Projet réel : **824 requêtes sur 849 analysées (97 %)**, 25 listées dans la fiche job (syntaxe non reconnue). Liens job ↔ table : **1 228 reliés sur 1 435 (86 %, contre 79 % avant)** ; page Données : **342 tables lues ou écrites par au moins un job** (278 avant), 83 citées mais absentes de la base.
- Demandes de Mehdi sur la fiche table : section **Index et clés** toujours affichée (signal « aucun index » ou « sans index cluster ») et **requête de lecture** `SELECT` de toutes les colonnes, une par ligne, noms protégés selon le moteur (`[ ]` pour SQL Server), bouton Copier. Page Données : colonne Index, signaux « Sans index » et « Plus d'un million de lignes sans index cluster », chiffre clé. Base réelle : **462 tables sans aucun index sur 589, 53 tables de plus d'un million de lignes sans index cluster** (constat d'audit à présenter au client).
- Vues (demande de Mehdi) : 55 vues importées avec leur code et leurs dépendances. Fiche d'une vue : code SQL affiché en entier, tables et objets lus par la vue et objets qui l'utilisent cliquables ; filtre « Vues » et chiffre clé cliquable dans la page Données. Fiche table : carte « Qui l'utilise » avec, en tête, les vues et objets de la base qui l'utilisent (cliquables), puis les jobs Talend.
- Le gabarit de la page Données s'appelait `catalogue.html`, nom exclu par `.gitignore` (fichier du prototype) : il manquait au commit D4. Renommé `donnees/templates/donnees/liste.html`.
- Chaque lecture Git recopie les images (74 Mo) : supprimer les anciens dossiers `exports/git/<date>/` (à faire par Mehdi).

### Phase D, étape D5 : procédures stockées et fonctions (01/12/2026)
- `donnees/usages.py` relie les procédures appelées par les jobs (composants tXxxSP et EXEC des requêtes SQL) aux procédures et fonctions de l'export (schéma s'il est écrit, sinon nom unique, confiance « déduit »).
- Fiche procédure ou fonction (`/donnees/procedure:<base>.<schéma>.<nom>/`) : jobs qui l'appellent et quand ils tournent, objets de la base qu'elle utilise, paramètres (type, entrée ou sortie, valeur par défaut), code SQL. Page Données : signal « Procédures et fonctions », avec les procédures appelées mais absentes de la base. Fiche job et recherche globale : procédures cliquables. 1 test d'écran de plus, 94 tests verts.
- Base réelle : 7 procédures (AUDIT, framework de logs) et 2 fonctions (DWH). 6 procédures appelées par 2 à 100 jobs ; `usp_Evolution_Flux` et les 2 fonctions ne sont appelées par aucun job. **3 procédures appelées sont absentes de la base de REC** (`INITIALISE_JOB_LOGS`, `LOG_FIN_JOB`, `LOG_FIN_JOB_KO`), appelées par 3 jobs dont un lancé par une task manuelle : il échouerait en REC (ancienne version du framework de logs ?).

### Lineage, étapes L1 et L2 : vision Tables (01/12/2026)
- Choix de Mehdi : SVG fait main (pas Cytoscape.js), trois entrées (page Lineage, fiche table, fiche job), profondeur 2 par défaut, schéma AUDIT masqué par défaut.
- L1 : `donnees/lineage.py` (graphe et parcours), 6 tests avec résultat attendu. L2 : écran `/lineage/` (recherche, Amont / Aval / Les deux, profondeur, blocs déplaçables avec colonnes et « + N colonnes », nom du job sur les liens, job jamais planifié en pointillé, panneau de détail, « Centrer le lineage ici ») ; bouton sur la fiche table ; option `importer_base --schemas-techniques`. 1 test d'écran, 100 tests verts.
- Projet réel : 380 tables et vues reliées, 704 liens (jobs et vues). Constat : une table de faits du DWH est aussi écrite par une copie de job jamais planifiée (`Copy_of_…`), code mort à signaler au client.
- L3 vision Jobs : `/lineage/jobs/` (job qui écrit une table → job qui la lit, la table sur le lien, vue transparente, couleur selon quand le job tourne, tables écrites et lues dans le bloc) ; lien « Voir le lineage » sur la fiche job. Filtre **« Seulement les jobs qui tournent »**, par défaut, dans les deux visions (demande de Mehdi). 5 tests de plus, 105 tests verts.
- Projet réel : avec tous les jobs, 240 jobs reliés par 869 liens ; avec seulement ceux qui tournent, **76 jobs et 105 liens** (tables : 290 et 494 liens, contre 380 et 704). Les copies et anciennes versions jamais planifiées (`Copy_of_…`, `backup_…`, dossier `zOLD_JOB`) faisaient les deux tiers du graphe des jobs : constat d'audit à présenter au client.

### Lineage par le flux du job, vue d'ensemble, dépendances de données (01/12/2026)
- Constat de Mehdi : deux tables alimentées par le même job mais par deux traitements séparés étaient reliées entre elles (job qui lit A, C et écrit B, D → quatre liens). Correction validée par Mehdi : **lineage par le flux du job** (liens de données du `.item`, tHashOutput → tHashInput, tables lues par la même instruction SQL), confiance « certain ». Lecture Git relancée (`exports/git/20261201-1644`, 476 jobs) et importée.
- Projet réel, jobs qui tournent : **279 liens au lieu de 494** (−44 %) ; ODS → DWH 127 liens et 45 jobs ; DWH → ODS (flux à rebours) **1 lien au lieu de 10** : les autres étaient de faux liens.
- Vue d'ensemble par schéma (`/lineage/ensemble/`) essayée puis **retirée** (avis de Mehdi : deux blocs, rien d'utile sur ce projet). **Choix de profondeur retiré** : toute la chaîne est montrée (4 tables en médiane, 29 au plus). Le Lineage est un seul écran : une table, Amont / Aval / Les deux.
- **Onglet Jobs retiré** (doublon avec l'Orchestration, avis de Mehdi) ; à la place, section **« Dépendances de données »** dans la fiche job (alimenté par, alimente, par quelle table, quand tournent ces jobs).
- Filtre par schéma dans le graphe : écarté pour l'instant (cacher les autres schémas couperait les chaînes sans le dire), à reprendre avec la correspondance schéma → couche.

### Lineage : fichiers et API (01/12/2026)
- Demande de Mehdi : enrichir le lineage avec les fichiers et les API, détectés automatiquement. Fait dans `collecteurs/ressources_job.py` (chemin ou URL résolu avec le contexte de PROD, « * » pour ce qui n'est connu qu'à l'exécution), blocs fichier et API dans le même graphe que les tables, jobs sur les liens. 5 tests de plus, 114 tests verts. Lecture Git relancée (`exports/git/20261201-1956`, seule gardée).
- Projet réel, jobs qui tournent : 108 fichiers et 10 API vus, dont 57 fichiers et 6 API reliés à des tables ; 92 liens avec un fichier ou une API (45 source → table, 7 table → fichier, 40 copies vers l'archive) ; **tables écrites sans source connue : 19 au lieu de 55**. Un seul fichier relais entre deux jobs. Chemins surtout « déduits » (93 sur 115, dates dans les noms).
- Retours de Mehdi : le détail des fichiers est mieux dans la fiche job ; « colonnes inconnues » alors que le schéma existe. **Option A** : onglet « Fichiers et API » dans la fiche job ; Lineage centré sur les tables (recherche : tables et vues), fichiers et API seulement en origine ou destination, copies vers l'archive retirées ; bug corrigé (la structure était parfois prise d'un tFileCopy). Projet réel : 16 fichiers et 6 API dans le lineage, 53 liens, 1 seul lien fichier → fichier (40 avant). 115 tests verts.
- Audit du code « prêt pour un 2e client » demandé par Mehdi : aucun nom du client ni chemin du PC dans le code ; points bloquants listés dans `ROADMAP.md` (phase F), le premier étant le support de plusieurs bases par client. Fait tout de suite : nom du contexte de référence réglable (`collecte_git.py --contexte`). 116 tests verts.
- Limite vue sur un job réel : un tFileList parcourt tout un dossier (masque « * ») et plusieurs tFileInput lisent des fichiers différents ; ils forment un seul bloc « dossier/* ».
- 111 tests verts. Reste : proposer le niveau colonne (sqlglot.lineage pour les requêtes, expressions des tMap) ; règle d'audit « dépendance de données dans le mauvais ordre », à décider ; supprimer les anciennes lectures Git (`exports/git/`, 801 Mo, à faire par Mehdi).

### Orchestration : schéma des plans (02/12/2026)
- Demandé par Mehdi : une vue graphique des plans pour distinguer séquence et parallèle.
- Dans « Ce qui est planifié », chaque plan déplié montre son schéma : démarrage (déclencheur), étapes de haut en bas reliées par des flèches, tasks d'une même étape côte à côte entre deux barres de synchronisation quand elles partent en même temps, branche d'échec en rouge, fin du plan. Chaque task mène à la fiche job quand elle est reliée à Git ; pastilles « en pause », « plus récente publiée », « aussi planifiée seule » (ORCH-05).
- HTML et CSS seuls (`orchestration/templates/orchestration/_schema_plan.html`), sans bibliothèque. Le tableau détaillé reste disponible sous le schéma.
- Vérifié sur les plans réels avec étape en parallèle (2 sur 28). Test ajouté, 117 tests verts.
- Noté pour plus tard dans `ROADMAP.md` : comparaison des artefacts entre environnements.
- Design revu le même jour à la demande de Mehdi : frise verticale avec étapes numérotées, cartes de task (nom, artefact, version), cadre bleu « Lancées en même temps » pour le parallèle.

### Orchestration : onglet Horaires, journée type des plans (02/12/2026)
- Demandé par Mehdi : voir dans un seul graphe de 24 heures quels plans démarrent à quelle heure, sans ouvrir les plans.
- Trouvé où TMC range les heures des planifications `MULTIPLE` : `GET /orchestration/schedules?environmentId=…` (3 appels pour tout le TMC). Le collecteur les lit et ajoute au modèle commun `planifications[]` et `horaires[]` (heure, jours, fréquence, fuseau) pour chaque task et chaque plan ; la phrase du déclencheur devient « Tous les jours à 09:15 (Europe/Paris) ».
- Corrigé : les prochaines exécutions (`run-config/events`) échouaient en 400, TMC refusant une période qui commence dans le passé ; le début est maintenant décalé d'une minute (387 exécutions lues).
- Nouvelle collecte réelle `exports/tmc/20261202-1608` : 27 plans sur 28 ont leurs heures (le dernier est manuel). Toutes les planifications sont dans l'environnement REC ; `default` n'en a aucune. La collecte `20261202-1604` est incomplète (sans heures), à ignorer.
- Onglet « Horaires » : histogramme du nombre de lancements par heure (cliquable), puis une ligne par heure avec le nom des plans, l'heure exacte, l'environnement, la fréquence si ce n'est pas tous les jours, la mention « en pause » ; heures vides regroupées ; plans sans heure en bas. Chaque plan mène à son schéma.
- 122 tests verts.
- Design revu le même jour à la demande de Mehdi : frise interactive de 24 heures (une ligne par plan triée par heure de départ, un jalon à chaque lancement, nuit teintée), courbe de charge cliquable qui filtre les plans de l'heure choisie, recherche par nom, bulles d'information au survol, chiffres clés (plans planifiés, heure la plus chargée, plage d'activité). Pas de « prochain lancement » ni de ligne « maintenant » : la collecte sera rafraîchie environ une fois par semaine, l'écran montre une journée type, indépendante de l'heure actuelle. HTML, CSS et quelques lignes de JavaScript, sans bibliothèque.
- Piège noté : en français, Django écrit les décimaux avec une virgule ; les positions CSS sont donc rendues dans un bloc `{% localize off %}`.
- **Tasks planifiées ajoutées** (demande de Mehdi) : une task peut avoir sa propre planification, hors plan ou en plus d'un plan. La frise montre plans et tasks (étiquette « Plan » ou « Task », jalon vert d'eau pour les tasks), avec un filtre Tout · Plans · Tasks. Sur la collecte réelle : 27 plans et 27 tasks planifiés, dont 13 tasks en DEV ; 3 tasks planifiées seules et aussi lancées par un plan (risque de double lancement, lien vers ORCH-05). Champ `Task.horaires` ajouté (migration 0004).
- Vérifié : le filtre Environnement s'applique à la frise ; la liste des environnements vient toujours de la collecte (aucun nom en dur), test avec un environnement au nom quelconque.

### Fiche job : déroulé du job et graphes interactifs (02/12/2026)
- Demandé par Mehdi : « en regardant la fiche je ne comprends pas ce que fait le job » ; voir sources, jointures, lookups, filtres dans un graphe par job, sélectionnable ; la capture du Studio dans le Résumé ; une table citée deux fois (TRUNCATE puis insertion) sans ordre visible. Job exemple : `J_PIAZBI_DWH_003_LOADV2`.
- Constat sur les jobs du client : l'essentiel des composants est de la plomberie (journalisation par `tFixedFlowInput → tDBSP`, chronomètre, connexions, commit, tDie) ; sur 118 composants, moins de 20 traitent les données. Le dépôt compte 2 346 lookups, 508 filtres de tMap et 274 tFilterRow.
- `collecteurs/deroule_job.py` (sans IA, lecture du `.item`) : étapes = sous-jobs du Studio (composants reliés par des liens de données) ; ordre par les déclencheurs (`lineStyle` du lien : OnSubjobOk, OnComponentOk, RunIf avec sa condition, Parallelize/Synchronize, OnSubjobError) ; pré-job et post-job regroupés ; étapes classées données, SQL, appel (sous-job, joblet, procédure) ou technique (repliée par défaut) ; composants désactivés ignorés et comptés. Graphe de chaque étape : sources, lookups (jointure interne ou externe, clés, mode de chargement), transformations, filtres des tMap (un bloc par sortie filtrée) et tFilterRow, cibles avec leurs opérations (« vidée puis insertion »), rejets ; mémoires tampons `tHashOutput → tHashInput` nommées d'après leur source (« mémoire DWH.PVO_DIM_CLIENT »).
- `jobs/deroule.py` : numérotation des étapes, placement des graphes en colonnes (profondeur dans le flux), SVG fait main ; vue d'ensemble du job (étapes numérotées et tables ou fichiers lus et écrits). `noyau/static/noyau/deroule.js` (sans bibliothèque) : clic sur une étape → son graphe ; clic ou survol d'un bloc → chemin amont et aval surligné et détail (requête, clés de jointure, condition du filtre, opérations, code) ; case « afficher les étapes techniques ».
- Fiche job, Résumé : capture du Studio, puis « Déroulé du job » ; tableau des tables : **une ligne par table**, opérations dans l'ordre avec le numéro d'étape (ex. `1 vidée (TRUNCATE)` → `2 insertion`).
- Description générée corrigée : table au nom calculé (`globalMap`) nommée comme telle, TRUNCATE traduit, message « tables à détailler » retiré quand la requête a été analysée.
- Corrigé au passage : le lien `tHashInput → tHashOutput` est dans le paramètre `LIST` (`LINK_WITH` vaut `true`) ; le lineage par le flux du job le lisait mal.
- Vérifié sur `J_PIAZBI_DWH_003_LOADV2` (pré-job, 1 vidage des 2 tables, 2 et 3 en parallèle, 4 chargement VNVO, 66 composants désactivés ignorés) et `J_PVO_009_DWH_ORDER` (4 mises en mémoire, puis 3 chargements avec 3 lookups sur mémoire, 2 filtres et un rejet chacun). 131 tests verts.
- À voir avec Mehdi : la joblet `jlt_gestion_des_erreurs`, posée seule dans le job, apparaît comme dernière étape ; la reconnaître comme gestion d'erreur (tLogCatcher) demande de lire le contenu de la joblet.
- Inspiré de l'outil d'un collègue (« ETL Intelligence », SSIS et Talend), avec son accord : **en-tête en chiffres** de la fiche (étapes, tables lues, tables écrites et jobs alimentés en aval, composants dont plomberie et désactivés, constats et note) et **matrice « Qui lit et qui écrit quoi »** (étapes numérotées × tables, fichiers et mémoires groupés par schéma ; rond lecture, carré écriture, losange les deux ; totaux ; tables écrites par plusieurs étapes signalées ; clic sur une ligne = flux de l'étape ; export CSV pour Excel). Sur `J_PIAZBI_DWH_003_LOADV2`, elle montre les deux tables vidées à l'étape 1 puis vidées à nouveau par les tDBOutput des étapes 2 et 3. Gardés de notre côté : l'ordre réel d'exécution, le détail des tMap, la capture du Studio. Prochaines idées tirées de son outil : vue d'ensemble groupée par schéma avec pastilles de constats, zoom et plein écran des graphes, connexions du job.
- **Matrice revue le 03/12/2026** (Mehdi : « elle n'apporte rien pour moi ») : elle quitte le Résumé et devient une vue de la section Tables, derrière une bascule **Liste | Matrice**, proposée seulement sur les gros jobs (6 étapes ou 10 tables au moins : 58 jobs) ; préfixe commun des noms retiré dans les colonnes, deux lignes de totaux nommées (« Lue par combien d'étapes », « Écrite par combien d'étapes »). Le bandeau « écrite par plusieurs étapes », trompeur (vidage puis chargement), est remplacé par deux constats précis dans l'onglet Analyse : **R10** (alerte, même table touchée par deux branches parallèles : 0 job) et **B09** (info, table vidée deux fois : 9 jobs, dont `J_PIAZBI_DWH_003_LOADV2`). 134 tests verts.

### Sources des jobs : plusieurs dépôts et branches (04/12/2026)
- Décision validée par Mehdi (voir `DECISIONS.md`, « Sources des jobs ») ; amendement accepté : pour un job publié, **ce qui tourne fait foi** (mesuré : 19 des 36 artefacts publiés depuis `SALES_FORCE` ont un job différent dans `main`).
- Fait : fichier de configuration par client (`clients/<CLIENT>.toml`, hors Git ; exemple fictif `docs/exemples/sources.toml`, lecture dans `collecteurs/sources.py`) ; `collecte_git.py --config` ; plusieurs dépôts fusionnés ; branches complémentaires limitées à des dossiers, qui n'apportent que les jobs absents de la référence ; **clé de job `job:<projet>:<nom>`** (247 jobs changent de dossier entre `main` et `SALES_FORCE`), homonymes signalés ; origine (dépôt, branche, commit, motif) et sous-projet sur chaque job (migration `jobs.0004`) ; fiche job : « dépôt …, branche … » et pastille « hors main ». Les branches sont lues en `origin/<branche>` d'abord (mises à jour par `git fetch`, contrairement aux branches locales).
- Client actuel : `main` + `SALES_FORCE` (dossiers `DIGITALL/OPENFLEX` et `GUEST_SUITE`) : **25 jobs ajoutés** (24 OpenFlex, 1 GuestSuite), 501 jobs lus, 126 artefacts sur 135 reliés, jobs qui tournent 124 → 148. Collecte en 2 min 10.
- Reste à faire (étapes suivantes) : job publié documenté au commit cité par l'artefact, constat d'écart sur le contenu utile, filtre « Sous-projet » dans l'interface.

### Lineage : le filtre ne cache plus rien en silence (04/12/2026)
- Question de Mehdi : « pourquoi `ODS.OPENFLEX_DIM_UTILISATEUR` ne montre pas que sa source est une API ? ». L'API était bien trouvée (`identity-api.openflex.eu`, par `J_OPENFLEX_ODS_USERS` et `J_OPENFLEX_ODS_CUSTOMERS`), mais ces deux jobs ne sont publiés dans aucun TMC, et le filtre « Seulement ceux qui tournent » les masquait sans le dire.
- Le lineage affiche désormais, quand le filtre est actif, les jobs jamais planifiés qui écrivent ou lisent la table, avec leurs sources (table, fichier, API) et leurs cibles, un lien « Afficher aussi les jobs jamais planifiés », et l'alerte « Aucun job qui tourne n'alimente cette table » quand c'est le cas. Calcul pur `masques_par_filtre` dans `donnees/lineage.py`, testé. Page en 1 s environ (graphe complet calculé une seconde fois).
- Choix de Mehdi : le lineage seulement ; la fiche table ne gagne pas de section « D'où viennent les données » pour l'instant.

### Ce qui tourne fait foi (04/12/2026)
- `collecteurs/publication.py` : pour chaque job relié à un artefact par commit, dans l'environnement de référence (`environnement_reference` du fichier client ; ici **REC**, pas de PROD dans ce TMC), la publication la plus récente fait foi ; le job est relu et analysé **à ce commit** (déroulé, tables, lineage, images comprises). Écarts utiles avec la branche de référence : composants ajoutés, retirés, (dés)activés, noms des paramètres modifiés (jamais leurs valeurs), liens ; la mise en page du Studio est ignorée.
- Fiche job : encart « Version qui tourne » (artefact, workspace, date, branche, commit), « main diffère » avec la liste des écarts, « Plusieurs versions tournent » (versions regroupées par commit, avec leurs workspaces). Constats : R08 enrichi (écarts), **R11** nouveau (plusieurs versions du job tournent). Champ `Job.publication` (migration `jobs.0005`).
- Client actuel : 62 jobs documentés à leur version qui tourne, dont **55 différents de `main`** (aucun par la seule mise en page) et 5 qui tournent en plusieurs versions. Exemple : `J_01_ODS_MIS_VN_VO_VU` tourne sans le `tDBRow_1` et le `tWarn_1` de `main`, avec un autre mot de passe de connexion et `REMOVE_FILE` différent.
- Validé par Mehdi (04/12/2026) : REC comme environnement de référence ; la version la plus récente quand plusieurs tournent.

### Fiche job : détail d'une étape au clic (04/12/2026)
- Le clic sur un bloc du graphe montre ce que fait le composant, **tel qu'écrit dans le Studio** (`collecteurs/deroule_job.py`, `details`) : requête SQL brute (guillemets, concaténations, `context.xxx`), table écrite et action pour une sortie, code Java et imports (tJava, tJavaRow), **tJavaFlex en trois parties** (début, chaque ligne, fin), filtres et jointures du tMap (déjà en place).
- Autres composants (tFileCopy, tFileList, tREST…) : **règle générique** `parametres_utiles`, les paramètres renseignés sans ceux d'affichage du Studio, ni valeurs vides ou « false », 30 au plus. Un mot de passe (champ PASSWORD, ou nom en PASS, PWD, SECRET, TOKEN, CREDENTIAL, API_KEY…) est toujours affiché « (masqué) ».
- Les étapes techniques (tJava seul, tFileCopy…) ont aussi leur graphe et sont cliquables dans la frise (`jobs/deroule.py`).
- Affichage (`deroule.js`, `deroule.css`) : code et requêtes en police fixe, retours à la ligne gardés, défilement au-delà de 360 px, `context.xxx` surligné. Aucune bibliothèque JavaScript.
- **Transformations du tMap** (`colonnes_tmap`) : au clic, les variables (zone Var) puis, par sortie, un bilan (« 42 colonnes : 4 calculées, 36 recopiées (dont 3 renommées), 2 vides ») et les listes : colonnes calculées avec leur expression (espaces repliés), renommées (`row1.CODE → CODE_PRODUIT`), constantes, vides (écrites à null), recopiées telles quelles. Sur le dépôt VGRF, 88 % des colonnes de sortie sont de simples recopies, 10 % des calculs ; 6 % des tMap ont des variables.
- **Mapping complet d'un tMap** (`mapping_sortie`, vue pleine largeur sous le déroulé) : au clic, le panneau garde un résumé (entrées, jointures, variables, bilan de chaque sortie) et un bouton « Ouvrir le mapping complet ». Le tableau montre, par sortie et dans l'ordre du Studio, une ligne par colonne : colonne cible, type (et « non nul »), origine (`flux.COLONNE`), règle (recopiée, renommée, constante, vide, calculée avec sa formule). Les colonnes qui ont le même calcul à leur colonne d'origine près (espaces sans importance retirés, hors chaînes) renvoient à un « calcul n°k » écrit une seule fois. Recherche (colonne, origine, formule), filtres par règle, export CSV. Une sortie qui ne fait que recopier le dit : « aucune transformation ». Exemple : `J_PIAZBI_DWH_003_LOADV2`, 61 colonnes calculées = 2 calculs répétés et 1 unique.
- Cache du navigateur : le CSS et le JavaScript sont appelés avec leur date (`{% statique %}`, `noyau/templatetags/catalogue.py`), pour qu'une mise à jour du produit soit vue sans vider le cache.
- Toutes les variables du tMap sont listées, même une simple recopie ou une variable vide (« (vide) »).
- **Risques lus dans le mapping des tMap** (`constats_tmap`, `lire_tmap`) : R12 (colonne non nulle alimentée par une jointure externe sans test de null), R13 (variable qui modifie un contexte), R14 (conversion de nombre sans protection), R15 (même colonne pour deux clés d'une jointure), B10 (colonne de sortie écrite en base sans expression, info). Bruit mesuré sur 1 011 jobs du client réel : R12 0, R13 1 job (et sa copie), R14 52, R15 1 (le vrai défaut de `JOB_DWH_T_VENTE_PIECE_ENCOURS_ATELIER`), B10 48. Une première version de R15 (noms de clés différents) signalait 74 jobs presque tous à tort : écartée.
- `collecte_git.py` affiche une barre d'avancement (« Analyse des jobs », « Versions publiées ») pour savoir si la collecte tourne encore.
- Tests : `TestDetailAuClic` dans `tests/test_deroule_job.py` (job fictif, une famille par test). Exemples réels : `J_SF_10_CUSTOMER_VPD_ID` (requête avec WHERE), `J_OPENFLEX_ODS_VEHICLES_PHOTO` (tJavaFlex), `j_DIGITALL_LOAD_ODS_CLIENT` (tFileCopy).

### Composants ELT : tables, mapping et requête reconstituée (05/12/2026)
- Choix validé par Mehdi : la famille ELT d'abord, le tXMLMap ensuite. Format appris sur des jobs réels d'autres projets du disque (lecture seule, rien copié) : même format pour toutes les bases (tELTMap, tELTOracleMap, tELTMSSqlMap…), proche du tMap, avec des expressions SQL au lieu du Java.
- **Trou corrigé** : les tables des composants ELT étaient perdues (le nom est dans `ELT_TABLE_NAME`, pas dans `TABLE`). Elles sont maintenant lues et écrites (`collecteurs/contenu_job.py`) : `ELT_TABLE_NAME` (ou `DIFFERENT_TABLE_NAME`), schéma par `ELT_SCHEMA_NAME`, sinon par la connexion de l'ELT Map relié. Elles alimentent la fiche, la matrice et le lineage.
- **ELT Map** (`lire_eltmap`, `requete_elt` dans `collecteurs/deroule_job.py`) : bloc « Mapping SQL (ELT) · exécuté par la base » ; jointures sur les flèches (interne, externe left, right, full, cross, avec leurs clés) ; WHERE de la sortie en bloc « Filtre » ; mapping complet (même écran que le tMap, type des colonnes lu dans le schéma : `VARCHAR2(10)`) ; au clic, **la requête que Talend envoie à la base, reconstituée** (`INSERT INTO … SELECT … FROM … JOIN … ON (…) WHERE …` puis GROUP BY et autres clauses libres). Pour UPDATE ou DELETE, la sélection est montrée précédée d'un commentaire, sans inventer la forme exacte.
- Une constante SQL (`'ERP'`, `NULL`) est reconnue comme constante dans tous les mappings.
- Tests : `tests/test_elt.py` (job fictif au format réel, 5 tests). 172 tests verts. Le dépôt VGRF n'a aucun composant ELT ni tXMLMap : rien ne change sur ses fiches.
- **Vérifié sur un vrai job ELT** (accord de Mehdi, analyse locale de `D:\PROJECTS`, rien copié) : un job Oracle à 2 ELT Map, 4 tables lues et 2 écrites, jointures internes, `sum(…)` et GROUP BY ; requêtes reconstituées conformes à ce que génère Talend. Corrigé au passage : un schéma vide n'est plus annoncé « dbo ? » hors SQL Server, mais « schéma de l'utilisateur de connexion » (Oracle, Postgres…).
- Reste : passer la requête reconstituée dans sqlglot pour le lineage colonne.

### tXMLMap : documents XML, lookups, mapping complet (05/12/2026)
- Format étudié sur 82 vrais jobs d'autres projets du disque (328 tXMLMap, lecture locale, rien copié) : surtout des documents XML aplatis en colonnes (15 920 colonnes de sortie plates, 46 sorties XML, 15 lookups), 96 % des colonnes recopiées ou renommées.
- `lire_xmlmap` (`collecteurs/deroule_job.py`) lit le tXMLMap dans la forme du tMap : flux principal avec son **élément de boucle** (« une ligne par élément payload:/Feed/Pnr »), lookups (jointure interne ou externe, clés, mode de chargement), variables, sorties plates ou **documents XML** (une ligne par élément ou attribut écrit, déclarations d'espace de noms ignorées), filtres et rejets. Bloc « Mapping XML » dans le graphe, détail au clic et mapping complet identiques au tMap.
- Origine d'une colonne lue dans le XML : chemin raccourci aux trois derniers niveaux (`row7.payload:…/Pnr/reservation/controlNumber`), le chemin complet restant dans l'expression. Le même calcul appliqué à deux éléments XML est reconnu (calcul numéroté).
- Pour tous les mappings (tMap, tXMLMap, ELT) : une colonne calculée sans colonne source dit maintenant d'où vient sa valeur (`context.date_charge`, `globalMap « num_card »`). Les règles n'en tiennent pas compte (pas de bruit nouveau).
- Règles R12 à R15 et B10 appliquées aussi aux tXMLMap. Sur les 82 jobs : aucune erreur de lecture, R12 1 (fondé : lookup externe sans clé vers une colonne non nulle), B10 1.
- Tests : `tests/test_xmlmap.py` (job fictif, 6 tests). 178 tests verts. Le dépôt VGRF n'a aucun tXMLMap.

### Note plafonnée et dossiers exclus (05/12/2026)
- Décisions de Mehdi : R14 reste une alerte, B10 reste visible ; **une erreur de sécurité (S01) plafonne la note à D** (`note`, `collecteurs/regles_job.py`), expliqué dans l'onglet Analyse. Chez VGRF : 132 jobs sur 501 passent en D. Calculé à l'affichage : aucune collecte à relancer.
- **Dossiers exclus de l'analyse**, option du produit pour chaque client (`dossiers_ignores` dans le fichier client, déjà lu depuis le 04/12) : jokers `*` et `?` (`zOLD*`, `*ARCHIVE*`, `*/TEST`), aussi en mode dossier sans Git ; les jobs exclus sont comptés par dossier dans `resume.md` et la console, et ceux qui portent le nom d'un artefact TMC sont signalés (exclusion à revoir). Exemple commenté : `docs/exemples/sources.toml`.
- 183 tests verts.

### Règle B05 : code Java dupliqué entre jobs (05/12/2026)
- Ordre validé par Mehdi pour les règles restantes : B05, puis R02 et D02, P02 et D03 (données de la base), B07 (format validé : règle du client, sinon remarque générale), R07.
- `constats_java_duplique` (`collecteurs/regles_job.py`), appelée par `collecte_git.py` une fois tous les jobs lus : empreinte de chaque partie de code Java (commentaires et espaces retirés par `code_normalise`, chaînes intactes), 5 lignes au moins ; constat B05 (alerte) avec le composant, la taille et les autres jobs. Visible après la prochaine collecte.
- VGRF : 67 blocs copiés, 241 jobs sur 501. Bloc d'initialisation (`sExecutionDate`, `idt_trait`) copié dans 90 jobs, et deux variantes dans 15 et 13 autres : une routine ou une joblet d'initialisation remplacerait ~120 copies. Limite : un bloc qui diffère d'une ligne compte comme un autre bloc.
- 186 tests verts.

### Règles R02 et D02 (05/12/2026)
- **R02 « Lignes en erreur ignorées sans trace »** (alerte) : composant qui sait rejeter des lignes (lecture de fichier, `tExtract…Fields`, `tDBRow`, SCD, contrôle de schéma, conversion) avec « Arrêter en cas d'erreur » décoché et sans lien REJECT ; ou sortie de rejet d'un tMap ou tXMLMap reliée à rien. Les sorties base restent R04. C'est le réglage par défaut de Talend : chez VGRF (dernière version de 536 jobs), **253 jobs** ; composants : tExtractJSONFields 231, tFileInputDelimited 144, tFileInputExcel 80, tDBRow 52 (requête en erreur ignorée), tDBSCD 13, sorties de rejet de tMap 4.
- **D02 « Code Java sans explication »** (info) : bloc Java d'au moins 5 lignes de code sans aucun commentaire (`a_un_commentaire`, même lecture que B05 ; un trait de tirets ne compte pas). VGRF : 187 jobs.
- 189 tests verts. Visibles après la prochaine collecte.

### Règles P02 et D03, avec les données de la base (05/12/2026)
- La collecte relève les lookups des tMap et tXMLMap (`lookups_des_mappings` : mapping, entrée, mode de chargement, composant de lecture, présence d'un WHERE).
- **P02 « Grosse table chargée entièrement en mémoire par un lookup »** (alerte), calculée à l'affichage (`jobs/analyse.py`, `constats_base`) : lookup en « Load once », sans WHERE, sur une table reliée à la base qui a au moins 1 million de lignes. VGRF : **9 jobs** (ex. `DWH.DIGITALL_DIM_CLIENT`, 1,5 million de lignes, chargée entièrement dans 3 lookups).
- **D03 « Tables écrites sans description »** (info) : tables (pas les vues) écrites par le job et sans description dans la base. VGRF : 251 jobs, puisque aucune des 589 tables n'a de description. Décision de Mehdi : quand la base n'a aucune description, D03 devient une seule remarque générale sur « Analyse du projet » (`remarques_projet`, hors note) ; il revient job par job dès que la base a des descriptions.
- Après la collecte et l'import du 05/12 (501 jobs) : B05 241 jobs, R02 250, D02 187. Notes : A 106, B 249, C 14, D 132 ; moyenne 79.
- 192 tests verts.

### Règle B07, convention de nommage (05/12/2026)
- Trois cas, comme validé : section `[conventions]` dans `clients/<CLIENT>.toml` (`jobs = [...]` par défaut, `[conventions.projets.<PROJET>]` par projet, jokers, majuscules comprises) → constat B07 (info) à la collecte sur chaque job hors motif ; pas de section → convention déduite et montrée en remarque générale sur « Analyse du projet » ; `jobs = []` → rien. La lecture Git garde la section (`LectureGit.conventions`, migration 0006).
- Déduction (`convention_deduite`) : premier mot du nom avant « _ », majuscules indifférentes ; un début compte s'il couvre 2 % des jobs (3 au moins) ; dominante si 30 % des jobs la suivent. Copies et essais repérés à part (`Copy_of_…`, `old`, `test…`, `tmp`, `backup`, `v2`… en premier ou dernier mot).
- VGRF (485 jobs affichés) : J_ (187 jobs, dont 63 écrits j_), JOB_ (111) et SEQ_ (14) coexistent ; 312 jobs (64 %) suivent l'un d'eux ; 105 copies ou essais ; 68 autres noms hors convention (API, FULL, TOOL_…, MAN_WS_…).
- 202 tests verts.

### Règle R07, lecture limitée en dur (05/12/2026)
- Les deux cas de la définition d'origine (`tAggregateSortedRow`, `tSampleRow`) n'existent ni chez VGRF ni dans les projets de `D:\PROJECTS` (analyse locale). Les vraies limites en dur sont la « Limite » des lectures de fichier et les `TOP n`, `ROWNUM <= n`, `FETCH FIRST n`, `LIMIT n` des requêtes : R07 les couvre toutes (`limites_en_dur`, `limite_sql`), commentaires SQL et variables de contexte exclus.
- Une limite à 1 ligne n'est pas signalée : `TOP 1 … ORDER BY`, `FETCH FIRST 1` ou « Limite 1 » sur un fichier servent à lire une valeur ou un en-tête.
- VGRF : 3 jobs (`TOP 100` dans `LIST_FACT_APV_WRITE` et `Copy_of_J_DIGITALL_2_ODS_CUSTOMERS`, `TOP 10` dans `MAN_WS_VEHICULE_CGHT_FILES`). `D:\PROJECTS` : 1 job (`rownum<10000`). Visible après la prochaine collecte.
- Toutes les règles du tableau des jobs sont désormais construites. 204 tests verts.

### R01 étendue aux expressions des tMap (05/12/2026)
- R01 ne lisait que le Java (tJavaRow, tJavaFlex). Elle lit maintenant aussi les colonnes de sortie et les variables des tMap et tXMLMap : `TalendDate.parseDate…` sur une colonne du flux, sans `isDate` ni test du null ou du vide, dans un mapping sans sortie ErrorReject (`isErrorRejectTable` pour le tMap, `errorReject` pour le tXMLMap : « Die on error » décoché, l'erreur ne tue pas le job). Une date lue dans un contexte n'est pas signalée (paramètre, pas donnée). Java et mappings donnent un seul constat R01 (« Java : … ; tMap_1 : out.D »).
- Mesure sur les fichiers (dernière version de chaque job) : chez VGRF, dans les tMap, 67 expressions sans aucune protection (28 jobs), 637 avec un simple test du null ou du vide (80 jobs), 24 dans des tMap à ErrorReject, aucune avec `isDate`. R01 gagne ~29 jobs chez VGRF, ~20 dans `D:\PROJECTS`. Après la collecte du 05/12 : 39 jobs VGRF ont R01 (Java et tMap).
- Validé par Mehdi : un test du null ou du vide suffit pour ne pas signaler (une date au mauvais format fait encore échouer le job, mais c'est le cas rare ; les signaler aussi ajouterait ~80 jobs en erreur chez VGRF).
- 207 tests verts.

### Joblet de gestion d'erreur reconnue (05/12/2026)
- La collecte lit le `.item` de chaque joblet du dépôt : celle qui contient un tLogCatcher actif est une joblet de gestion d'erreur (`ecoute_les_erreurs`, `contenu["joblets_erreur"]`). Chez VGRF, `jlt_gestion_des_erreurs` (tLogCatcher → tMap → tJavaRow → procédure stockée) : après la collecte du 05/12, 88 jobs l'utilisent et l'affichent à part ; 8 autres ont un tLogCatcher posé directement dans le job.
- Déroulé : le sous-job qui contient un tLogCatcher, directement ou par une telle joblet, devient « Gestion des erreurs » (type `erreurs`), affiché à part sous « À tout moment, en cas d'erreur », sans numéro ; il n'est plus une étape numérotée « Joblet … ».
- Description : « Ses erreurs sont prises en charge par la joblet jlt_gestion_des_erreurs (tLogCatcher). » R05 la compte comme gestion d'erreur (elle l'était déjà par son nom ; c'est maintenant par son contenu).
- Limite : une joblet d'un projet de référence absente du dépôt n'est pas lue.
- 209 tests verts.

### Import Git : une seule lecture dans la base (05/12/2026)
- Chaque import ajoutait une lecture complète : 30 lectures, 14 580 lignes de jobs, base de 471 Mo (les écrans ne lisaient que la dernière). L'import remplace maintenant la lecture précédente en entier, puis compacte la base (`compacter`, VACUUM). Réimport de la collecte du 05/12 : 1 lecture, 501 jobs, base de 55 Mo.
- L'historique reste sur le disque : `exports/git/<date>` (16 collectes). Réimporter un dossier revient à cet état. Bouton de retour arrière écarté pour l'instant (voir DECISIONS.md).
- 210 tests verts.

### Page « Historique des collectes » (05/12/2026)
- Choix de Mehdi après la critique du bouton de restauration : page en lecture seule (`/historique/`, lien sous « Sources lues » et sur l'accueil), restauration depuis l'écran en version 2.
- `HistoriqueGit` (migration 0007) : un résumé par collecte (`jobs/historique.py`, `resumer`), écrit à chaque import ; `python manage.py historiser_git` reprend les collectes déjà sur le disque (15 chez VGRF, sans changer la lecture affichée). Le dossier est normalisé (chemin absolu ou relatif : une seule entrée).
- Comparaison avec la collecte précédente (`comparer`) : jobs ajoutés, supprimés, modifiés (autre commit ou version), écart de note moyenne, constats apparus ou résolus par règle. `collecte_git.py` note la version de l'outil (`version_outil`) ; si elle diffère ou est inconnue, la page prévient. Exemple VGRF : entre les deux dernières collectes, 0 job modifié mais 24 R01 apparus (l'extension de R01 aux tMap), ce que l'avertissement explique.
- 211 tests verts.

### Fiche job plus rapide (06/12/2026)
- Mesure sur VGRF (486 jobs) : la fiche prenait environ 0,8 s, dont 75 % à décoder le JSON du contenu de **tous** les jobs (la fiche les lit pour l'amont et l'aval). Le déroulé pèse 82 % des 25 Mo de contenu.
- Le déroulé et le Java passent dans un champ à part, `Job.detail` (migration 0008, qui déplace aussi les jobs déjà importés) ; l'import les sépare (`jobs/importeur.py`, `separer`) et calcule une fois R10 et B09 (`constats_deroule`). Les listes lisent les jobs sans le détail (`defer("detail")`) ; seule la fiche lit le détail de son job.
- Après : fiche 0,16 à 0,36 s ; liste des jobs 0,78 → 0,34 s ; accueil 0,83 → 0,15 s ; analyse du projet 0,25 s. Chargement de tous les jobs : 0,54 → 0,10 s.
- Reste linéaire avec le nombre de jobs (la liste légère est relue à chaque page) ; à surveiller au-delà de quelques milliers de jobs (cache en mémoire possible).
- 213 tests verts.

### Tables au nom calculé et schéma Dynamic (06/12/2026)
- Demande de Mehdi sur J_CROSS_APV_ODS_001_LOAD : « table au nom calculé » au lieu du nom de la variable, et une vue d'ensemble trompeuse (l'étape 1 semblait tout faire : elle ne fait que vider les tables, l'étape 3 les charge).
- `collecteurs/nom_calcule.py` : expression en clair et valeurs possibles lues dans le Java qui fait `globalMap.put` (constantes des if / else if, variables du même bloc, contexte de référence, préfixe + « * ») ; motif complété par les tables du même job ; commentaires ignorés. `deplier` : une entrée par table possible, marquée `possible`.
- Fiche : la table vidée à l'étape 1 montre aussi « 3. insertion · si choisie à l'exécution » ; description (« Table choisie à l'exécution selon globalMap « tableName » : 5 valeurs possibles lues dans le code », « Schéma Dynamic ») ; vue d'ensemble : étape 3 reliée en violet pointillé à chaque table possible.
- VGRF : APV → 5 tables ; PIAZBI → 6 tables (motif CROSS_PIAZ_BI_*) ; SF → 11 tables ; EXPORT3270 → 4 tables. JOB_SAP_DIM_ORGANISATION (context.table sans valeur) reste « nom calculé ».
- 223 tests verts.

### Onglet « Fichiers et API » fusionné dans le Résumé (06/12/2026)
- Choix de Mehdi : l'onglet séparait des sources et cibles de même nature que les tables (une seule ligne sur un job comme J_CROSS_APV_ODS_001_LOAD). La section « Tables » devient « Ce qu'il lit et écrit » : tables, fichiers et API dans un même tableau, dans l'ordre des étapes (lu, écrit, appelée, copié, reçoit la copie), avec format, colonnes et lien « voir dans le lineage ». L'ancien lien `?onglet=fichiers` mène au Résumé.
- 223 tests verts.

### Onglet « Flux » retiré (06/12/2026)
- Choix de Mehdi : l'onglet doublait le Résumé (image du job) et le déroulé (mapping des tMap lu dans le code). Un clic sur un bloc tMap du déroulé propose « Voir la fenêtre de mapping dans le Studio ↗ » (image du `.screenshot`, `images_mapping` lu par `deroule.js`). Fiche job : Résumé et Analyse. `?onglet=flux` mène au Résumé.
- 223 tests verts.

### Plan « fiabilité de l'analyse » (06/12/2026)
- Plan validé par Mehdi, un commit par point, dans cet ordre : point 2, fiabilité du lineage par job ; point 1, contextes remplacés à l'exécution (paramètres des tasks TMC, tContextLoad, Implicit tContextLoad) ; point 3, règles « job non relançable » (~67 jobs VGRF sur 394 hors copies, info « à vérifier ») et « écriture non transactionnelle » (~69 jobs) ; point 4, code des routines appelées ; point 5, lineage colonne par étapes (dans un job, fiche table, entre jobs, cas difficiles).

### Point 2 du plan : fiabilité du lineage par job (06/12/2026)
- `jobs/fiabilite.py`, calculée à l'import (avant de ranger le Java dans le détail) : complet, partiel ou non fiable, avec raisons et composants. Fiche : pastille et raisons en tête de « Ce qu'il lit et écrit ». Liste des jobs : filtre « Lineage » et pastille dans la colonne Contenu.
- VGRF (394 jobs hors copies) : 347 complets, 46 partiels (SQL concaténé 33, requête non analysée 9, schéma inconnu 8, table choisie à l'exécution 6), 1 non fiable (JOB_SAP_DIM_ORGANISATION : table écrite `context.table + context.VPD_ID` sans valeur).
- 232 tests verts.

### Point 1 du plan : contexte à l'exécution (06/12/2026)
- Collecteur Git (`collecteurs/contexte_job.py`) : valeurs du contexte de référence (secrets masqués), variables qui nomment chaque table, tContextLoad actifs avec le composant qui lit les valeurs (flux remonté à travers les tMap), chargement implicite du job ou du projet (`.settings/project.settings`). Collecteur TMC : valeurs des paramètres de chaque task (`Task.parametres`, migration 0005, secrets masqués ; les anciennes collectes sont relues dans `brut.json`).
- Fiche job, Résumé : section « Contexte à l'exécution » (variable, valeur du Studio, valeur donnée par chaque task, tables qu'elle nomme ; chargements). Fiabilité du lineage : « partiel » si une task remplace une variable qui nomme une table, ou si le contexte est chargé à l'exécution. Valeurs comparées aux guillemets près.
- VGRF (501 jobs) : 46 jobs dont la task remplace des valeurs, toutes des chemins de fichiers ; les tasks redonnent les mêmes schémas (ODS, DWH, AUDIT) que le Studio, donc aucune table touchée. 1 tContextLoad (JOB_DWH_T_OBJECTIF, lu dans `vgrf_objectifs`), chargement implicite désactivé dans le projet. 1 job passe de complet à partiel.
- 239 tests verts.

### Point 3 du plan : règles R16 et R17, reprise après échec (06/12/2026)
- `collecteurs/regles_job.py: constats_reprise`, appelée par le collecteur. R16 « job non relançable » (alerte) : insertion dans une table que le job ne vide pas et dont il ne remplace pas les lignes. R17 « écriture non transactionnelle » : plusieurs sorties base sans connexion commune sans auto-commit ; alerte si le job est aussi non relançable, info sinon. Journaux, rejets, archives, historiques et catchers exclus.
- Correction pendant la mesure : une table écrite en UPDATE et en INSERT (modèle lookup sur la cible) est relançable ; sans cela, 40 jobs étaient signalés à tort.
- VGRF, dans l'application (394 jobs hors copies, avec SALES_FORCE et les versions qui tournent) : R16 63 jobs, R17 60 jobs (17 alertes, 43 infos). Sur la seule branche main (364 jobs) : R16 61 jobs, dont 12 avec une procédure stockée « à vérifier ».
- 245 tests verts.

### Point 4 du plan : code des routines appelées (06/12/2026, à vérifier sur VGRF)
- `collecteurs/routines.py` : dernière version de chaque routine du projet, méthodes découpées avec leur commentaire, appels cherchés dans tous les textes des composants actifs (surtout les expressions des tMap, que l'ancienne analyse du Java ne voyait pas). Code des méthodes appelées dans `Job.detail` (`routines_code`). Fiche job, « Ce qu'il appelle » : méthode, composants, code dépliable. Choix de Mehdi : fiche job seulement, routines système ignorées.
- Mesure VGRF avant collecte : 24 routines (86 méthodes), 112 jobs sur 501 en appellent, 51 méthodes différentes, `common.isNullOrEmpty` 1 656 appels.
- 250 tests verts. **Reste** : vérifier la fiche dans le navigateur après la collecte lancée le 06/12 au soir (par exemple un job qui appelle `PlanetVO` ou `VGRF_VEHICULES`), compléter ici le nombre de jobs, puis clore le point.

## En cours

- **Reprise (prévue le 07/12/2026)** :
  1. Point 4 : vérifier la fiche d'un job qui appelle des routines (la collecte du 06/12 au soir doit être importée ; sinon relancer `collecte_et_import.ps1` dans l'onglet « collecte VGRF »).
  2. Point 5 : lineage colonne, par étapes : 5a dans un job (tMap : colonne d'entrée → colonne de sortie), 5b sur la fiche table, 5c entre jobs, 5d cas difficiles (Java, SQL, schéma Dynamic). Commencer par 5a et 5b, faire valider l'affichage par Mehdi avant de coder.
  3. À décider plus tard : rendre configurables par client les motifs de noms exclus de R16 et R17 (`MOTIFS_JOURNAL`) ; une page par routine (écartée pour l'instant).

- **Validation du collecteur TMC sur un vrai TMC** : première collecte faite le 30/11/2026 (voir plus haut), relecture avec Mehdi en cours.
  - Procédure convenue : Mehdi crée lui-même les variables d'environnement **utilisateur** Windows `TMC_TOKEN` et `TMC_REGION` (« Modifier les variables d'environnement pour votre compte »). Claude lit le jeton depuis Windows au lancement, sans l'afficher : `$env:TMC_TOKEN = [Environment]::GetEnvironmentVariable('TMC_TOKEN','User')`, puis `python collecte_tmc.py --environnement PROD --sans-prochaines` pour un premier essai léger.
  - Ne pas utiliser `Read-Host -MaskInput` : indisponible dans Windows PowerShell 5.1.
  - Question ouverte : lire aussi la liste des moteurs (Remote Engines, clusters) ?
  - Après les tests : supprimer la variable Windows et le jeton dans TMC.
  - Puis relire `exports/tmc/<date>/resume.md` avec Mehdi. Points à confirmer :
  - le lien artefact → projet Studio (`repositorySources`) est-il rempli ?
  - les champs réels des plans (`chart`, `nextStep`, `flows`) correspondent-ils à la documentation ?
  - la forme des prochaines exécutions renvoyées par `run-config/events` ;
  - le volume d'appels et les limites de débit.

## Restant

Par ordre de priorité, voir `ROADMAP.md`.

- Faire valider l'écran Orchestration par Mehdi sur ses vraies données.
- Phase C : fiche job avec l'analyse Java experte (le rapprochement artefact ↔ job est fait).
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

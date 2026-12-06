# ARCHITECTURE.md : l'architecture technique

Détail du modèle de données : `docs/design/01-modele-de-donnees.md`. Justification des choix : `DECISIONS.md`.

## 1. Vue d'ensemble (cible)

```
Sources chez le client        Collecteurs Python (sans IA, lecture seule)    Catalogue            Restitution
TMC (API REST)  ─┐
TAC (MetaServlet)┘─►  connecteur d'orchestration ─┐
Jobs (Git, .item) ─►  analyseur Talend + Java    ─┼─►  modèle commun  ─►  SQLite  ─►  application Django (v1 et v2)
Métadonnées base  ─►  collecteur base            ─┘   (+ descriptions         └─►  export OpenMetadata / OpenLineage
                                                        saisies, historisées)
```

**Règles d'architecture**
- **Un modèle commun.** Aucun écran ni calcul de lineage ne sait si une donnée vient de TMC ou de TAC. Un client a l'un ou l'autre, jamais les deux : un seul produit, le connecteur est choisi par la configuration.
- **Lecture seule partout.** On ne lance aucun job, on n'écrit ni dans TMC, ni dans TAC, ni dans les bases du client. La seule écriture est dans la base du catalogue (descriptions saisies).
- **Aucune IA dans la chaîne de génération.** Python déterministe. Une IA ne peut être qu'une option (explication en langage clair).
- **Le produit tourne chez le client**, sur son réseau, avec ses accès. Seules des métadonnées sont lues.
- **Secrets** en variables d'environnement uniquement.

## 2. Ce qui existe aujourd'hui

```
talend_data_catalogue/
├── analyzer.py            prototype : lit les .item / .properties d'un dossier de jobs → catalog.json
├── build_site.py          injecte catalog.json dans template.html → catalogue.html (site statique)
├── template.html          site du prototype : lineage colonne, graphes interactifs (SVG, glisser, zoom), constats
├── collecte_tmc.py        ligne de commande de la collecte TMC (lance aussi l'audit)
├── audit_tmc.py           audit de l'orchestration : constats ORCH-01 à ORCH-11, audit.json et audit.md
├── collecteurs/
│   └── tmc.py             client TMC (GET seulement), collecte brute, modèle commun d'orchestration, résumé
├── manage.py             application web Django (migrate, importer_tmc, runserver)
├── catalogue_web/         réglages et adresses de l'application
├── noyau/                 mise en page commune : en-tête, menu, filtres Environnement · Projet, accueil
├── orchestration/         modèle commun en base, import d'une collecte, écrans « Ce qui est planifié » et Audit
├── tests/
│   ├── test_collecteur_tmc.py   faux TMC, sans réseau
│   ├── test_audit_tmc.py        règles ORCH-01 à ORCH-11
│   └── test_application.py      import et écrans, données fictives, base en mémoire
├── docs/design/           modèle de données, écrans, règles d'analyse (phase A)
├── maquettes/project/     maquettes Claude Design (référence : V2*.dc.html)
└── requirements.txt       lxml, Django
```

### 2.1 Le prototype d'analyse (`analyzer.py`)
- Lit le XML des jobs Talend avec lxml : composants, `elementParameter`, colonnes des schémas, connexions. Le type de lien est lu dans `lineStyle` : 0 pour le flux principal, 8 pour un lookup, 10 pour un merge.
- Lineage colonne :
  - **tMap** : expressions de `nodeData/mapperTableEntries` ;
  - **tJavaRow** : prévu (motifs `output_row.X = …input_row.Y…`), **pas encore codé** ;
  - **tJoin** : l'entrée principale et le lookup se distinguent par `lineStyle`.
- Constats qualité et performance (composants bloquants, rejets non reliés…).
- Sortie : `catalog.json`. Testé sur 14 jobs d'exercice : 77 composants, 270 liens entre colonnes.
- `template.html` contient le code des graphes interactifs. Ouvrir `catalogue.html`, jamais `template.html` (il contient le marqueur `__DATA__`).

### 2.2 Le collecteur TMC (`collecteurs/tmc.py`)
- **Bibliothèque standard uniquement** (`urllib`) : rien à installer chez le client, le proxy est pris en compte par `HTTPS_PROXY`.
- `ClientTMC.get()` n'envoie **que des GET**, avec un garde-fou. Il reprend après un code 429 ou 5xx (en-tête `Retry-After` ou attente croissante) et renvoie des messages d'erreur en français (401, 403, réseau).
- Pagination `items / offset / limit / total`, 100 éléments par page.
- Base : `https://api.<région>.cloud.talend.com` (eu, us, us-west, ap, au), ou `TMC_BASE_URL`.
- Points d'accès lus (API Orchestration, vérifiés dans la documentation) :
  - `/orchestration/environments`, `/orchestration/workspaces`, `/orchestration/projects` (toléré si le compte n'a pas le droit de les lire) ;
  - `/orchestration/artifacts?environmentId=…`, puis `/orchestration/artifacts/{id}/versions/{dernière}`. La version donne `repositorySources` : **projet Studio, branche, commit** ;
  - `/orchestration/executables/tasks?environmentId=…`, puis `/{id}` (artefact, version, paramètres) et `/{id}/run-config` (déclencheur, moteur) ;
  - `/orchestration/executables/plans?environmentId=…`, puis `/{id}` (`chart`) et `/{id}/run-config` ;
  - `/orchestration/schedules?environmentId=…` : **détail des planifications** (déclencheurs, heures, jours, fuseau), une liste paginée par environnement. C'est le seul endroit où TMC donne les heures d'un déclencheur `MULTIPLE` (son run-config dit seulement « à des heures précises »). Vérifié sur le vrai TMC le 02/12/2026 ;
  - `/orchestration/executables/{tasks|plans}/{id}/run-config/events?from&to` pour les prochaines exécutions (`from` doit être dans le futur, sinon TMC répond 400).
- **Plans** : le `chart` est une chaîne d'étapes imbriquées. Chaque étape (`PlanStep`) contient ses tasks en parallèle dans `flows`, l'étape suivante dans `nextStep` et la branche d'échec dans `stepOnException`. Les champs `condition` et `handlerOnFailure` de la définition sont aussi pris en compte.
- **Masquage** : les paramètres dont le nom évoque un secret (pass, pwd, secret, token, cle, key, credential) sont remplacés par `***` avant toute écriture.
- **Sortie** dans `exports/tmc/<AAAAMMJJ-HHMM>/` (exclu de Git) :
  - `brut.json` ;
  - `orchestration.json` (le modèle commun) ;
  - `resume.md`.

### 2.3 Le modèle commun d'orchestration (`orchestration.json`)

```
source        {plateforme: "TMC", region, lu_le, lecture_seule: true}
environnements[]  {id, nom, defaut}
workspaces[]      {id, nom, type, proprietaire, environnement}
projets[]         {id, nom, label_technique, type, depot}
artefacts[]       {cle, id, nom, type, environnement, workspace, versions[], derniere_version,
                   publie_le, publie_par, projet, branche, commit, commit_auteur, commit_date, parametres[],
                   job (clé job:<projet>:<dossier>/<nom> : rempli par le rapprochement, voir § 2.5)}
tasks[]           {cle, id, nom, environnement, workspace, artefact, artefact_id, artefact_cle, version, derniere_version,
                   en_retard, projet, moteur, declencheur (phrase en français), declencheur_brut,
                   tags[], parametres[] (noms seulement), en_pause, plans[] (clés des plans),
                   planifications[] (déclencheurs détaillés), horaires[]}
plans[]           {cle, id, nom, environnement, workspace, description, declencheur, declencheur_brut, en_pause,
                   planifications[], horaires[] {heure "HH:MM", jours [0 = lundi … 6], frequence, fuseau},
                   etapes[] {ordre, nom, mode: "parallèle"|"seule", condition,
                             tasks[] {id, nom, artefact, version}, en_cas_echec[]}}
prochaines_executions[] {type: task|plan, id, nom, date}
```

Clés stables : `orch:<plateforme>:<environnement>:task:<id>`, `…:plan:<id>` et `…:artefact:<id>` (depuis le 30/11/2026 ; une task cite ses plans par leur clé, plus par leur nom). Les autres clés prévues sont `job:<projet>:<dossier>/<nom>` et `table:<base>.<schéma>.<table>`. Elles permettent de rattacher les descriptions saisies, qui ne sont jamais écrasées par une collecte.

Le futur collecteur TAC (MetaServlet : `listTasks`, `listExecutionPlans`, `listTrigger`, `listServer`, `listProjects`…) produira **le même fichier**.

### 2.4 L'application web (Django)
- **Django n'est que la vitrine et le stockage.** Les collecteurs et l'audit restent des scripts Python indépendants, qui écrivent des fichiers ; l'application les importe.
- Base SQLite `catalogue.sqlite3` à la racine (hors Git : données du client), ou `CATALOGUE_BASE`. Autres variables : `CATALOGUE_CLIENT` (nom dans l'en-tête), `CATALOGUE_SECRET_KEY`, `CATALOGUE_DEBUG`, `CATALOGUE_HOTES`.
- `python manage.py importer_tmc exports/tmc/<date>` : charge `orchestration.json` et `audit.json`. Chaque collecte est une photo datée (`Collecte`) ; les écrans montrent la plus récente ; réimporter le même dossier le remplace. Les liens task → plan sont reconstruits depuis les étapes des plans (les anciennes collectes s'importent donc aussi).
- Tables : `Collecte` (avec `lecture_git`), `Environnement`, `Artefact` (avec le lien job : `job_cle`, `job_methode`, `job_version_git`, `job_modifie_dans_git`, `job_dans_branche`, `job_raison`), `Task`, `Plan`, `Etape`, `EtapeTask`, `Constat` ; application `jobs` : `LectureGit`, `Job`.
- `python manage.py importer_git exports/git/<date>` : charge `jobs.json` et relie les artefacts de la dernière collecte TMC. L'import d'une collecte TMC refait aussi le lien avec la dernière lecture Git : l'ordre des deux imports est indifférent.
- Écrans : Orchestration, onglets « Ce qui est planifié » et « Audit » ; **Jobs** (liste avec « quand il tourne » : plan, task planifiée, sous-job, task manuelle, jamais planifié ; recherche et filtre) et **fiche job** `/jobs/<clé>/`, onglet Résumé (objectif, version, dernier commit, écart avec Git, qui le lance, ce qu'il appelle, tables, composants), onglet **Analyse** (`?onglet=analyse` : note et constats par catégorie, avec la correction) ; la liste montre la note de chaque job, la note moyenne et des filtres par lettre et par règle ; onglet **Analyse du projet** (`/jobs/analyse/` : répartition des notes, catégories, performance détaillée, règles, jobs prioritaires) ; image du job dans le Studio en tête du Résumé, fenêtre de mapping d'un tMap ouverte depuis son bloc dans le déroulé (plus d'onglet Flux depuis le 06/12/2026 ; `?onglet=flux` mène au Résumé), avec une **description générée sans IA** (`jobs/description.py` : phrases types sur ce qu'il lit, écrit, appelle, quand il tourne et les points d'attention). **Accueil** en vue d'ensemble (chiffres clés et signaux prioritaires cliquables) ; **recherche globale** `/recherche/` (jobs, tables, procédures, plans, tasks, artefacts) ; **Données** et fiche table (§ 2.6) ; **Lineage** des tables (§ 2.6).
- Filtres de l'en-tête : Environnement (Tous par défaut) et Projet Talend, gardés d'un écran à l'autre dans l'adresse.
- Ni HTMX, ni police téléchargée pour l'instant : HTMX sera copié dans `static/` pour la saisie, sans build JavaScript et sans appel à Internet. Le lineage est dessiné en SVG par `donnees/static/donnees/lineage.js`, sans bibliothèque (Cytoscape.js abandonné le 01/12/2026).

### 2.5 Le collecteur Git et le rapprochement artefact → job (phase C)
- **Le client clone lui-même son dépôt**, avec son propre accès, en dehors du dossier du produit, puis lance `git fetch --all` pour avoir toutes les branches. On ne reçoit que le chemin du clone et le nom de la branche de PROD : aucun jeton.
- `python collecte_git.py <clone> --branche main --tmc exports/tmc/<date>` (`collecteurs/git.py`) : commande `git` limitée à `rev-parse`, `ls-tree`, `cat-file`, `log` et `diff` (liste fermée dans le code, testée). Aucun checkout : la branche est lue telle qu'elle est dans Git, la branche active du clone ne compte pas. `GIT_OPTIONAL_LOCKS=0` : Git n'écrit même pas son index.
- Jobs lus dans `<PROJET>/process/**/<nom>_<version>.properties` (bibliothèque standard, `xml.etree`) ; version la plus haute retenue ; jobs de la corbeille du Studio (`ItemState deleted="true"`) ignorés ; dernier commit de chaque job par un seul `git log`.
- Pour chaque commit cité par TMC : présent dans le clone ? quels jobs contenait-il ? le job a-t-il changé depuis dans la branche de PROD (`git diff`) ? existe-t-il dans la branche de PROD ?
- Sans dossier `.git` (zip décompressé) : mode réduit, rapprochement par nom seulement.
- Sortie dans `exports/git/<date>/` (hors Git) : `jobs.json`, `rapprochement.json`, `resume.md` (taux et artefacts non reliés, avec la raison).
- `collecteurs/rapprochement.py`, sans accès au dépôt : 1) **par commit** : le commit de l'artefact contenait un job de ce nom dans son projet ; 2) **par nom et version** : un seul job de ce nom dans la branche de PROD, version Studio présente (`0.1.0.20242504014250` → `0.1`) ; 3) **par nom** : un seul job de ce nom, autre version ; sinon non relié (absent, ou plusieurs jobs du même nom).
- **Contenu de chaque job** (`collecteurs/contenu_job.py`, version retenue dans la branche de PROD, un seul `cat-file --batch`) : composants (total, désactivés, par type), blocs Java, tMap, joblets (composants qui portent le nom d'une joblet de `<PROJET>/joblets/`, ou dont le nom ne commence pas par `t` + majuscule), sous-jobs tRunJob (identifiant `projet:id` relié au job par son `id` Talend, sinon par le nom ; projet de référence et appel dynamique signalés), procédures stockées (`SP_NAME`), tables lues et écrites d'après le paramètre `TABLE`, nombre de requêtes SQL. Les composants désactivés sont comptés mais n'appellent ni ne touchent rien.
- **Code Java saisi à la main** (`collecteurs/java_talend.py`, gardé pour les onglets Analyse et Lineage ; il n'a plus d'onglet propre) : Talend génère tout le Java du job ; on ne garde que le code écrit par le développeur dans les tJava (`CODE`), tJavaRow (`CODE`) et tJavaFlex (`CODE_START`, `CODE_MAIN`, `CODE_END`), avec ses imports, composants actifs seulement. Annotations par motifs, ligne par ligne, commentaires ignorés : contexte lu ou écrit, globalMap lu ou écrit, affectation `output_row.X ← input_row.Y` (lineage déduit), routine du projet (`code/routines`) ou système, valeur en dur (chemin, URL, e-mail, IP, date), SQL, indice de donnée personnelle, risque (secret affiché ou en dur, catch vide, System.exit), affichage console.
- **Images du Studio** (`collecteurs/images_job.py`) : le fichier `.screenshot` de la version retenue contient des PNG en base64 (clé `process` pour le job, `tMap_N` pour la fenêtre de mapping de chaque tMap). On garde le job et les tMap actifs, écrits dans `exports/git/<date>/images/` sous un nom d'empreinte (`<sha1>.png`, sans chemin du client) ; `jobs.json` n'en garde que la liste. L'application les sert depuis ce dossier (`/jobs/image/<fichier>`, nom contrôlé, jamais de chemin), sans les copier en base.
- **Règles d'analyse** (`collecteurs/regles_job.py`) : appliquées au `.item` par le collecteur (composants, liens `connection`, contextes déclarés, blocs Java), un constat par règle et par job ; `jobs/analyse.py` ajoute D01 et R08 et calcule la note (100 − 8 × erreurs − 4 × alertes − 1 × infos, A à E).
- Écarts affichés, distincts de « plus récente publiée dans TMC » (comparaison TMC ↔ TMC) : « modifié dans Git depuis la publication », « publié depuis <branche>, différent de main », « absent de main », « version dans Git : x.y ».

### 2.6 Les métadonnées de la base (phase D)
- **Extracteur** : une requête par moteur dans `extracteurs/` (aujourd'hui `sqlserver.sql`, écrite par Mehdi), lancée chez le client en lecture seule sur les catalogues système. Elle produit un fichier `metadata.json` au **standard 1.0** (`docs/design/04-metadonnees-base.md`), le même pour tous les moteurs.
- `collecteurs/base.py` (bibliothèque standard) lit et vérifie le fichier, puis le met à plat objet par objet avec sa clé stable `table:<base logique>.<schéma>.<nom>`.
- Application `donnees` : tables `LectureBase` (une photo datée par base logique) et `ObjetBase` (tables, vues, procédures, fonctions… ; colonnes, index, clés et dépendances dans `details`). Commande `python manage.py importer_base <metadata.json> --base-logique <NOM>`.
- **Schéma des tables citées** (`collecteurs/contenu_job.py`, phase D2) : nom lu dans `TABLE` ; schéma écrit dans le nom (`ODS.T`, `[ODS].[T]`), sinon celui de la connexion utilisée (`SCHEMA_DB` du `tXxxConnection` cité par `CONNECTION` quand `USE_EXISTING_CONNECTION` est coché), sinon `DB_SCHEMA` du composant. Les expressions simples (`"…"`, `context.x` joints par `+`) sont calculées avec le contexte de référence du job (`PROD` s'il existe, sinon le contexte par défaut). Confiance : certain (en dur), résolu (contexte), non résolu (globalMap, connexion d'un autre job…). Schéma vide : schéma par défaut de l'utilisateur (dbo).
- **Tables des requêtes SQL** (`collecteurs/sql_job.py`, phase D3, sqlglot) : l'expression Java du paramètre `QUERY` de chaque composant de base actif est recomposée (littéraux avec leurs échappements, `context.x` remplacés par leur valeur, le reste par le marqueur `TALEND_VARIABLE`), puis lue par sqlglot (T-SQL par défaut, dialecte déduit du composant sinon). Tables écrites : `INSERT`, `UPDATE` (alias résolu), `DELETE`, `MERGE`, `TRUNCATE`, `SELECT INTO`, `CREATE`, `DROP` ; tables lues : le reste, sans tables temporaires, CTE ni alias. Confiance « déduit » (« non résolu » si le nom dépend du marqueur). Un composant d'entrée qui a une requête n'utilise plus son paramètre `TABLE`. Les requêtes illisibles (erreur ou instruction gardée en texte brut par sqlglot) sont listées (`requetes_non_analysees`), jamais devinées ; les `EXEC` trouvés vont dans `procedures_sql`.
- **Rapprochement table citée ↔ base** (`collecteurs/rapprochement_tables.py`, `donnees/usages.py`, calculé à l'affichage) : reliée (clé stable ; schéma vide → dbo, puis nom unique, confiance « déduit »), absente de la base, ambiguë, non résolue, ou ignorée (schéma exclu du projet : `importer_base --ignorer-schemas SAS,ADM`, gardé dans `LectureBase.schemas_ignores`). Un job dont toutes les tables sont ignorées est masqué des écrans Jobs, Accueil et Recherche.
- **Écrans** (`donnees/views.py`) : page **Données** `/donnees/` (chiffres clés ; tables et vues avec schéma, colonnes, volume estimé, nombre de jobs qui les écrivent et les lisent ; filtres schéma et signal : utilisées par un job, aucun job, vides, citées par un job mais absentes de la base ; recherche) et **fiche table** `/donnees/<clé>/` (volume, clé primaire, dates, description de la base, jobs qui l'écrivent ou la lisent avec quand ils tournent, requête `SELECT` de toutes les colonnes à copier, colonnes, index et clés avec les signaux « aucun index » et « sans index cluster », dépendances et code SQL des vues ; `ObjetBase.nb_index` et `sans_index_cluster` calculés à l'import). Les tables de la fiche job et de la recherche globale mènent à la fiche table.
- **Procédures et fonctions** (phase D5) : `Usages.procedures_du_job` relie les appels (`procedures` des composants tXxxSP, `procedures_sql` des EXEC) aux procédures et fonctions de l'export. Fiche `donnees/fiche_code.html` (même adresse que la fiche table, clé `procedure:` ou `fonction:`) : jobs qui l'appellent, objets utilisés, paramètres, code ; signal « Procédures et fonctions » dans la page Données.
- **Lineage des tables** (`donnees/lineage.py`, calculé à l'affichage) : `construire` fait le graphe **par le flux du job** : le collecteur (`contenu_job.py: composants_en_amont`) note pour chaque table écrite les composants qui l'alimentent par les liens de données du `.item` (déclencheurs OnSubjobOk, RunIf, Iterate… ignorés ; tHashOutput → tHashInput suivi), et `sql_job.py` les tables lues par la même instruction (`lues_instruction`) ; `Usages.flux_du_job` en tire les paires (table lue, table écrite), confiance « certain ». Repli pour une lecture Git antérieure (`contenu.flux` absent) : le job lit A et écrit B, confiance « déduit ». Table → vue d'après les dépendances de la base ; paire (T, T) notée « mise à jour sur place » ; table écrite sans table lue dans son flux notée « sans table source » (sauf TRUNCATE, DELETE, DROP, CREATE). `parcourir` garde les tables en amont, en aval ou les deux (l'écran montre toute la chaîne), sans traverser les schémas techniques (`LectureBase.schemas_techniques`, option `--schemas-techniques`). Écran `/lineage/` (`donnees/views.py: lineage`) : liste des tables les plus reliées et recherche, puis graphe d'une table (`?table=<clé>&sens=amont|aval|les_deux&techniques=1&tous=1`), données passées à la page en JSON (`json_script`) et dessinées en SVG (blocs déplaçables avec leurs colonnes et « + N colonnes », nom du job sur les liens, confiance, panneau de détail). Bouton « Voir le lineage » sur la fiche table.
- **Dépendances de données de la fiche job** (`construire_jobs`, `donnees/views.py: dependances_de_donnees`) : un lien du job qui écrit une table au job qui la lit ; un job qui lit une vue lit les tables qu'elle lit (vues de vues comprises) ; les tables des schémas techniques ne relient pas les jobs. Pas d'onglet Jobs dans le Lineage (doublon avec l'Orchestration).
- **Filtre « Seulement les jobs qui tournent »** (par défaut, `?tous=1` pour tout voir) dans le lineage : les jobs jamais planifiés sont retirés des usages avant le calcul.
- **Déroulé du job** (`collecteurs/deroule_job.py`, appelé par `contenu_job.py`, clé `deroule` du contenu) : étapes = sous-jobs (union des composants actifs reliés par un lien de données), ordre par les déclencheurs lus dans le `lineStyle` des liens (1 OnSubjobOk, 3 OnComponentOk, 4/5 sur erreur, 6 RunIf, 12 Synchronize, 13 Parallelize ; 8 lookup, 7 itération), `sequence` imbriquée (étape, parallèle, si, renvoi, bloc pré-job ou post-job), type de chaque étape, graphe de données (`noeuds` avec rôle source, lookup, transfo, filtre, cible, sql, appel, technique et `details` ; `liens` principal, lookup, rejet, itération), tables et fichiers lus et écrits par étape. Affichage : `jobs/deroule.py` (numérotation, placement en colonnes, SVG, vue d'ensemble), `noyau/static/noyau/deroule.js` et `deroule.css` ; `jobs/views.py: tables_par_ordre` regroupe les tables de la fiche avec leurs opérations numérotées.
- **Fichiers et API** (`collecteurs/ressources_job.py`, appelé par `contenu_job.py`, liste `ressources` du contenu du job) : fichiers lus (tFileInput…, fichier courant d'un tFileList remplacé par son dossier et son masque), écrits (tFileOutput…), copiés (tFileCopy, source → destination), API (tRESTClient, tREST, tHttpRequest ; GET = lue, sinon écrite ; authentification ignorée). Motif du chemin ou de l'URL (`motif_chemin` : morceaux de l'expression Java, contexte de PROD, guillemets des valeurs retirés, « * » pour le reste), format, colonnes du schéma FLOW, composants en amont. `Usages.flux_du_job` les relie aux tables comme les autres entrées ; `usages_du_perimetre` les met dans les usages sous la clé `fichier:…` ou `api:…` ; l'écran Lineage les dessine en blocs (ambre pour un fichier, vert-bleu pour une API), on peut en partir depuis le panneau, mais la recherche ne propose que des tables et des vues. Les copies vers l'archive sont retirées du graphe ; la structure d'un fichier est celle du composant qui a un schéma. Fiche job, Résumé, tableau **« Ce qu'il lit et écrit »** (`tables_par_ordre`, avec les tables) : tout le détail, copies comprises ; l'ancien `?onglet=fichiers` mène au Résumé.
- **Routines du projet** (`collecteurs/routines.py`) : `derniere_version` retient le `.item` le plus récent de chaque routine de `code/routines/` (celle que Talend compile) ; `methodes` découpe ses méthodes statiques avec le commentaire qui les précède (lecteur qui ignore commentaires et chaînes ; surcharges mises bout à bout) ; `appels` cherche `Routine.methode(` dans tous les textes des composants actifs (paramètres, Java, expressions des tMap), hors commentaires et chaînes. Contenu du job : `routines` [{routine, methode, composants}] ; `routines_code` {« Routine.methode » : code}, rangé dans `Job.detail` à l'import. Routines système de Talend ignorées. Fiche job, « Ce qu'il appelle » : chaque méthode, les composants qui l'appellent et son code dépliable.
- **Contexte à l'exécution** (`collecteurs/contexte_job.py`, appelé par `contenu_job.py` ; `jobs/contexte.py` à l'affichage) : le collecteur garde les valeurs du contexte de référence (`contexte`, secrets masqués `***` : type Password ou nom en pass, pwd, secret, token, key, credential), les variables qui nomment chaque table (`tables[].variables`), les tContextLoad actifs et leur source (`chargements_contexte`), le chargement implicite du job (`chargement_implicite`, complété par `collecteurs/git.py` avec `<projet>/.settings/project.settings` quand le job suit le réglage du projet). Le collecteur TMC garde les valeurs des paramètres de chaque task (`Task.parametres`, secrets masqués). `contexte_a_l_execution` compare les deux ; `fiabilite_a_l_execution` ajoute les raisons `contexte_task` et `contexte_charge` à la fiabilité du lineage (liste et fiche).
- À venir : saisie des descriptions, correspondance schéma → couche, lineage colonne.

## 3. La cible technique (décidée, pas encore construite)

| Besoin | Choix |
|---|---|
| Langage | Python 3.11+ |
| Lecture des jobs | lxml |
| SQL (requêtes des composants, procédures) | sqlglot, multi-dialecte (installé le 01/12/2026 pour les requêtes des jobs) |
| Java (tJava, tJavaRow, routines) | motifs Talend, puis analyse syntaxique avec tree-sitter |
| API | bibliothèque standard pour TMC (choix de la phase B) ; httpx reste possible si besoin |
| Stockage | SQLite par défaut, PostgreSQL en option |
| Application | Django (comptes, rôles, administration, LDAP ou SSO) + HTMX + Cytoscape.js, sans build JavaScript, utilisable hors ligne |
| Configuration | un fichier YAML par client : plateforme (TMC ou TAC), région ou URL, dépôt Git et branche de PROD, correspondance schéma → couche, règles d'analyse activées |
| Mise à jour | collecte lancée chaque nuit (Planificateur de tâches Windows ou cron) |
| Installation | Docker Compose, ou service Windows ou Linux |
| Export | OpenMetadata (glossaire, tags de classification, lineage) et OpenLineage |

**Livraison** : une **application web Django dès la version 1** (décision du 30/11/2026), installée chez le client et utilisée dans le navigateur. Le site statique (`build_site.py`) reste celui du prototype.
- **Version 1 du produit** : jobs et analyse Java, orchestration TMC, lineage des tables, catalogue des tables et colonnes avec descriptions, export OpenMetadata.
- **Version 2** : lineage colonne, glossaire confronté au code, données personnelles, utilisateurs et rôles, connecteur TAC.

## 4. Les rapprochements entre les trois mondes

1. **Artefact TMC ↔ job dans Git** : par le projet, la branche et le commit de la version de l'artefact (champ `repository` de TMC). À défaut, par le nom du job et sa version. Construit en phase C (§ 2.5).
2. **Task → contexte de PROD** : les paramètres de la task donnent les vrais noms des schémas et des tables.
3. **Table citée dans un job ↔ table de l'export de la base** (`metadata.json`, standard 1.0) : par la clé stable, après résolution du schéma par les contextes.
4. **Colonnes** : SQL des composants d'entrée → tMap ou tJavaRow → schéma des sorties → SQL des tDBRow.
5. **Code opaque** : des annotations manuelles, conservées d'une collecte à l'autre.

## 5. La sécurité

- Jetons et mots de passe : variables d'environnement (`TMC_TOKEN`, `TMC_REGION`, `TMC_BASE_URL`). Jamais dans un fichier du dépôt, jamais dans une conversation.
- `.gitignore` exclut `exports/`, `clients/`, `samples_clients/`, `.env`, `*.token`, `secrets/`, `catalog.json` et `catalogue.html`.
- Compte de service TMC en lecture seule recommandé.
- Les tests utilisent des données fictives.

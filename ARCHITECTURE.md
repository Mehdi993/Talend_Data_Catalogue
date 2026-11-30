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
  - `/orchestration/executables/{tasks|plans}/{id}/run-config/events?from&to` pour les prochaines exécutions.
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
                   tags[], parametres[] (noms seulement), en_pause, plans[] (clés des plans)}
plans[]           {cle, id, nom, environnement, workspace, description, declencheur, declencheur_brut, en_pause,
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
- Écrans : Orchestration, onglets « Ce qui est planifié » et « Audit ». Accueil réduit à quelques chiffres ; Données, Jobs, Lineage à venir.
- Filtres de l'en-tête : Environnement (Tous par défaut) et Projet Talend, gardés d'un écran à l'autre dans l'adresse.
- Ni HTMX, ni Cytoscape.js, ni police téléchargée pour l'instant : on les copiera dans `static/` quand une fonction en aura besoin (saisie, lineage), sans build JavaScript et sans appel à Internet.

### 2.5 Le collecteur Git et le rapprochement artefact → job (phase C)
- **Le client clone lui-même son dépôt**, avec son propre accès, en dehors du dossier du produit, puis lance `git fetch --all` pour avoir toutes les branches. On ne reçoit que le chemin du clone et le nom de la branche de PROD : aucun jeton.
- `python collecte_git.py <clone> --branche main --tmc exports/tmc/<date>` (`collecteurs/git.py`) : commande `git` limitée à `rev-parse`, `ls-tree`, `cat-file`, `log` et `diff` (liste fermée dans le code, testée). Aucun checkout : la branche est lue telle qu'elle est dans Git, la branche active du clone ne compte pas. `GIT_OPTIONAL_LOCKS=0` : Git n'écrit même pas son index.
- Jobs lus dans `<PROJET>/process/**/<nom>_<version>.properties` (bibliothèque standard, `xml.etree`) ; version la plus haute retenue ; jobs de la corbeille du Studio (`ItemState deleted="true"`) ignorés ; dernier commit de chaque job par un seul `git log`.
- Pour chaque commit cité par TMC : présent dans le clone ? quels jobs contenait-il ? le job a-t-il changé depuis dans la branche de PROD (`git diff`) ? existe-t-il dans la branche de PROD ?
- Sans dossier `.git` (zip décompressé) : mode réduit, rapprochement par nom seulement.
- Sortie dans `exports/git/<date>/` (hors Git) : `jobs.json`, `rapprochement.json`, `resume.md` (taux et artefacts non reliés, avec la raison).
- `collecteurs/rapprochement.py`, sans accès au dépôt : 1) **par commit** : le commit de l'artefact contenait un job de ce nom dans son projet ; 2) **par nom et version** : un seul job de ce nom dans la branche de PROD, version Studio présente (`0.1.0.20242504014250` → `0.1`) ; 3) **par nom** : un seul job de ce nom, autre version ; sinon non relié (absent, ou plusieurs jobs du même nom).
- Écarts affichés, distincts de « plus récente publiée dans TMC » (comparaison TMC ↔ TMC) : « modifié dans Git depuis la publication », « publié depuis <branche>, différent de main », « absent de main », « version dans Git : x.y ».

## 3. La cible technique (décidée, pas encore construite)

| Besoin | Choix |
|---|---|
| Langage | Python 3.11+ |
| Lecture des jobs | lxml |
| SQL (requêtes des composants, procédures) | sqlglot, multi-dialecte |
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
3. **Table citée dans un job ↔ table de l'export SQL du client**.
4. **Colonnes** : SQL des composants d'entrée → tMap ou tJavaRow → schéma des sorties → SQL des tDBRow.
5. **Code opaque** : des annotations manuelles, conservées d'une collecte à l'autre.

## 5. La sécurité

- Jetons et mots de passe : variables d'environnement (`TMC_TOKEN`, `TMC_REGION`, `TMC_BASE_URL`). Jamais dans un fichier du dépôt, jamais dans une conversation.
- `.gitignore` exclut `exports/`, `clients/`, `samples_clients/`, `.env`, `*.token`, `secrets/`, `catalog.json` et `catalogue.html`.
- Compte de service TMC en lecture seule recommandé.
- Les tests utilisent des données fictives.
